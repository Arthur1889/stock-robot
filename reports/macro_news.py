"""报表 4：国内外偏股市政策与宏观风向日报（附带 [详情] 原文超链接）。"""

import html
import re
from datetime import timedelta

import akshare as ak
import bs4
import requests

from reports.common import HEADERS, get_session_tag

WSCN_API_HOSTS = ["api-one-wscn.awtmt.com", "api-one.wallstcn.com"]

NEWS_NOISE_RE = re.compile(
    r"见闻历|神历|会员|课程|优惠|点击|风险提示|快评|专题片|今晚播出|致信祝贺|复信|贺电|友谊|文艺|联欢|天气预报|"
    r"文化情缘|的来信|结束出访|回到北京|抵达.*出席|宣讲团|防长|国防部长|召回|爱泼斯坦|甲醛|烹饪协会|"
    r"13F|段永平|捐股|AI央行|知乎|声网|短剧|整点回顾|盘中涨超|临停"
)

INTL_MARKET_POLICY_RE = re.compile(
    r"美联储|鲍威尔|哈马克|威廉姆斯|沃勒|古尔斯比|卡什卡利|FOMC|利率决议|点阵图|缩表|加息|降息|"
    r"欧央行|拉加德|日本央行|日央行|植田和男|英国央行|贝利|瑞士央行|强美元|弱美元|美元流动性|美债收益率|美债|"
    r"关税|出口管制|芯片限制|贸易战|贸易协议|制裁|财政刺激|债务上限|白宫|特朗普.*(?:关税|贸易|美联储|加息|降息)|"
    r"通胀|PCE|非农|(?:美国|日本|欧元区|欧洲)(?:CPI|PPI|GDP|失业率|经济)"
)

DOMESTIC_MARKET_POLICY_RE = re.compile(
    r"人民银行|中国央行|央行.*(?:降|利率|货币|流动性|再贷款)|降准|LPR|MLF|逆回购|再贷款|互换便利|人民币.*(?:中间价|汇率)|"
    r"证监会|金监总局|中长期资金|长线资金|资本市场|稳市场|并购重组|市值管理|退市|分红新规|IPO节奏|"
    r"财政部|国家发改委|发改委|工信部|商务部|国常会|政治局.*经济|中央经济工作会议|特别国债|化债|赤字|稳增长|促消费|以旧换新|房地产.*(?:政策|金融)|专项债|"
    r"中加经济财金|本币使用|出口管制.*(?:中方|商务部|外交部)"
)

MARKET_FLOW_RE = re.compile(
    r"宽基ETF|ETF|成交额|放量|沪深300|创业板指|科创50|恒指|恒科指|纳指|标普|芯片|半导体|台积电|英伟达|AI|国债|原油|黄金|瑞银|高盛|大摩|摩根大通|德银|中金|中国股票"
)


def clean_news_text(text, max_len=90):
    """清理新闻文本中的冗余前缀与空白，并安全裁剪长度。"""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    t = re.sub(r"^【.*?】\s*", "", t)
    t = re.sub(
        r"^(?:财联社|新华网|央视新闻|中新网)\d{1,2}月\d{1,2}日电[，,]\s*", "", t
    )
    if len(t) > max_len:
        t = t[: max_len - 1] + "…"
    return t


def is_similar_news(clean, seen_texts):
    """检查核心 6 字短语或数字实体重合，避免同一新闻跨源重复。"""
    norm = re.sub(r"[^\w\u4e00-\u9fff]", "", clean)
    if not norm:
        return False
    ngrams = [norm[i : i + 6] for i in range(0, max(1, len(norm) - 5))]
    tokens = re.findall(r"[A-Za-z0-9]{4,}", clean)
    for prev in seen_texts:
        if any(g in prev for g in ngrams):
            return True
        if any(tok in prev for tok in tokens):
            return True
    return False


def dedup_append(bucket, item, seen_texts, limit):
    """去重与降噪添加条目，保留 (文本, 详情超链接)。"""
    if len(bucket) >= limit:
        return
    text, url = item if isinstance(item, tuple) else (item, "")
    clean = clean_news_text(text)
    if not clean or len(clean) < 10 or NEWS_NOISE_RE.search(clean):
        return
    norm = re.sub(r"[^\w\u4e00-\u9fff]", "", clean)
    if not norm or is_similar_news(clean, seen_texts):
        return
    seen_texts.append(norm)
    clean_url = str(url or "").strip()
    if not clean_url.startswith(("http://", "https://")):
        clean_url = ""
    bucket.append((clean, clean_url))


def format_news_bullet(item):
    """渲染单条新闻，如有原文链接则附加可点击的 [详情] 超链接。"""
    text, url = item if isinstance(item, tuple) else (item, "")
    safe_text = html.escape(text, quote=False)
    if url:
        safe_url = html.escape(url, quote=True)
        return f"• {safe_text} <a href='{safe_url}'>[详情]</a>\n"
    return f"• {safe_text}\n"


def fetch_cctv_policy_headlines(today):
    """仅从《新闻联播》筛选直接涉及经济/金融/财政/资本市场政策的要闻。"""
    econ_kw = re.compile(
        r"经济|金融|货币|财政|央行|证监会|国务院常务|政治局|发改委|外资|关税|贸易|民营经济|国债|消费"
    )
    for delta in [0, 1, 2, 3]:
        d_str = (today - timedelta(days=delta)).strftime("%Y%m%d")
        try:
            df = ak.alternative_news_cctv(date=d_str)
            if df is not None and not df.empty:
                hits = [
                    (str(t), "")
                    for t in df["title"].tolist()
                    if t
                    and econ_kw.search(str(t))
                    and not NEWS_NOISE_RE.search(str(t))
                ]
                return d_str, hits
        except Exception:
            continue
    return None, []


def fetch_cjzc_sections():
    """拉取东方财富《财经早餐》每日精选与环球市场要闻 (附带原文链接)。"""
    sections = {"每日精选": [], "环球市场": []}
    try:
        df = ak.stock_news_cjzc_em()
        if df is None or df.empty:
            return sections
        url = str(df.iloc[0]["链接"] or "")
        res = requests.get(
            url, headers={"User-Agent": HEADERS["User-Agent"]}, timeout=8
        )
        soup = bs4.BeautifulSoup(
            res.content.decode("utf-8", errors="ignore"), "html.parser"
        )
        body = soup.find("div", id="ContentBody") or soup.find(
            "div", class_="txtinfos"
        )
        if not body:
            return sections

        cur_sec = ""
        buf_title = ""
        for el in body.find_all(["h3", "p"]):
            if el.name == "h3":
                cur_sec = el.get_text(strip=True)
                buf_title = ""
            elif el.name == "p" and cur_sec in sections:
                txt = re.sub(r"\s+", " ", el.get_text(strip=True))
                if not txt or "点击" in txt or "风险提示" in txt:
                    continue
                if txt.endswith(("：", ":")) and len(txt) < 35:
                    buf_title = txt.rstrip("：:")
                else:
                    merged = f"{buf_title}：{txt}" if buf_title else txt
                    sections[cur_sec].append((merged, url))
                    buf_title = ""
    except Exception as e:
        print(f"抓取东方财富财经早餐失败: {e}")
    return sections


def _wscn_get_json(path):
    """请求华尔街见闻 API，优先使用现用域名 api-one-wscn.awtmt.com 并支持域名回退。"""
    headers = {"User-Agent": HEADERS["User-Agent"]}
    last_err = None
    for host in WSCN_API_HOSTS:
        try:
            r = requests.get(f"https://{host}{path}", headers=headers, timeout=8)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            last_err = e
    raise last_err


def fetch_wscn_policy_feeds():
    """拉取华尔街见闻全球头条及美股/A股/全球频道快讯 (附带原文超链接)。"""
    articles, lives = [], []
    try:
        r1 = _wscn_get_json("/apiv1/content/fabricate-articles?channel=global&limit=35")
        for it in r1.get("data", {}).get("items", []):
            res_obj = it.get("resource") or {}
            title = it.get("title") or res_obj.get("title", "")
            uri = it.get("uri") or res_obj.get("uri", "")
            if title:
                articles.append((title, uri))
    except Exception as e:
        print(f"抓取华尔街见闻全球头条失败: {e}")

    for ch in ["global-channel", "us-stock-channel", "a-stock-channel"]:
        try:
            r2 = _wscn_get_json(f"/apiv1/content/lives?channel={ch}&limit=60")
            for it in r2.get("data", {}).get("items", []):
                score = it.get("score", 1)
                txt = (it.get("title") or it.get("content_text") or "").strip()
                uri = it.get("uri") or (
                    f"https://wallstreetcn.com/livenews/{it['id']}"
                    if it.get("id")
                    else ""
                )
                if txt and not txt.startswith("提醒："):
                    lives.append((score, txt, uri))
        except Exception as e:
            print(f"抓取华尔街见闻 {ch} 失败: {e}")
    return articles, lives


def generate_macro_news_report(today):
    """生成独立报表 4：国内外偏股市政策与宏观风向日报 (附带详情超链接)。"""
    session_tag = get_session_tag(today)
    print("正在汇聚国内外偏股市核心政策与宏观风向...")

    cctv_date, cctv_econ = fetch_cctv_policy_headlines(today)
    cjzc_sections = fetch_cjzc_sections()
    wscn_articles, wscn_lives = fetch_wscn_policy_feeds()

    em_items = []
    try:
        df_em = ak.stock_news_global_em()
        if df_em is not None and not df_em.empty:
            em_items = [
                (str(r["标题"]), str(r.get("链接", "") or ""))
                for _, r in df_em.head(150).iterrows()
            ]
    except Exception as e:
        print(f"获取东财全球财经快讯失败: {e}")

    cls_items = []
    try:
        df_cls = ak.stock_news_global_cls(symbol="重点")
        if df_cls is not None and not df_cls.empty:
            cls_items = [
                (str(r["标题"] or r["内容"]), "") for _, r in df_cls.iterrows()
            ]
    except Exception as e:
        print(f"获取财联社重点快讯失败: {e}")

    sorted_lives = [(txt, uri) for _, txt, uri in sorted(wscn_lives, key=lambda x: -x[0])]
    red_lives = [
        (txt, uri)
        for sc, txt, uri in sorted(wscn_lives, key=lambda x: -x[0])
        if sc >= 2
    ]
    all_pool = (
        wscn_articles
        + sorted_lives
        + em_items
        + cjzc_sections.get("每日精选", [])
        + cjzc_sections.get("环球市场", [])
    )

    overseas_policy, domestic_policy, market_focus = [], [], []
    seen = []

    for item in all_pool:
        if INTL_MARKET_POLICY_RE.search(item[0]):
            dedup_append(overseas_policy, item, seen, 6)

    for item in (
        cjzc_sections.get("每日精选", [])
        + wscn_articles
        + sorted_lives
        + em_items
        + cctv_econ
    ):
        if DOMESTIC_MARKET_POLICY_RE.search(item[0]):
            dedup_append(domestic_policy, item, seen, 6)

    for item in (
        cls_items + red_lives + wscn_articles + cjzc_sections.get("每日精选", [])
    ):
        if MARKET_FLOW_RE.search(item[0]) and not any(
            k in item[0] for k in ["习近平", "李强", "马斯克", "三星"]
        ):
            dedup_append(market_focus, item, seen, 5)

    msg = f"<b>📰 国内外股市政策与宏观风向日报 ({today.strftime('%m/%d')} {session_tag})</b>\n"
    msg += "━━━━━━━━━━━━━━━━━━━━━\n\n"

    msg += "<b>🇺🇸 【海外央行利率与宏观政策】</b>\n"
    if overseas_policy:
        for item in overseas_policy:
            msg += format_news_bullet(item)
    else:
        msg += "• 暂无最新美联储/海外央行重磅政策动态。\n"

    msg += "\n<b>🇨🇳 【国内金融监管与宏观政策】</b>\n"
    if domestic_policy:
        for item in domestic_policy:
            msg += format_news_bullet(item)
    else:
        msg += "• 暂无最新国内金融监管与宏观重磅政策。\n"

    msg += "\n<b>💹 【市场资金面与主线风向】</b>\n"
    if market_focus:
        for item in market_focus:
            msg += format_news_bullet(item)
    else:
        msg += "• 暂无最新资金面重大焦点。\n"

    cctv_tag = (
        f"新闻联播财经({cctv_date[4:6]}/{cctv_date[6:]})、"
        if (cctv_date and cctv_econ)
        else ""
    )
    msg += (
        f"\n<i>注：点击每条末尾 [详情] 可直达原文查看完整内容"
        f"（汇聚自华尔街见闻、东财全球快讯/财经早餐、财联社及{cctv_tag}已过滤非市场信息）。</i>"
    )
    return msg
