"""报表 2：纳斯达克 100 QDII 场外指数基金限购与费率监控日报（排除 C 类份额）。"""

import concurrent.futures
import html
import io
import json
import os
import re
import time
from datetime import timedelta

import akshare as ak
import bs4
import pypdf
import requests

from reports.common import (
    HEADERS,
    QDII_CACHE_FILE,
    get_beijing_time,
    get_session_tag,
    pad_to,
)

FIRM_MAP = {
    "大成": "大成", "华夏": "华夏", "博时": "博时", "南方": "南方",
    "嘉实": "嘉实", "天弘": "天弘", "汇添富": "汇添富", "摩根": "摩根",
    "万家": "万家", "华泰柏瑞": "华泰", "招商": "招商", "宝盈": "宝盈",
    "华安": "华安", "国泰": "国泰", "易方达": "易方达", "广发": "广发",
    "建信": "建信", "富国": "富国", "景顺": "景顺",
}


def is_c_class(name):
    """判断是否为 C 类基金份额 (需排除)。"""
    n = name.strip()
    return bool(re.search(r"[Cc](?:类|人民币|\(人民币\)|\(美元\)|份额|$)", n))


def clean_fund_name(raw_name):
    """规范化纳指基金简称：统一为 {公司}纳指100{份额类别}。"""
    firm = None
    for k in sorted(FIRM_MAP.keys(), key=lambda x: -len(x)):
        if k in raw_name:
            firm = FIRM_MAP[k]
            break
    if not firm:
        firm = raw_name[:2]

    m = re.search(r"([A-Za-z])(?:类|人民币|\(人民币\)|\(美元\)|份额|$)", raw_name)
    share_class = m.group(1).upper() if m else "A"
    return f"{firm}纳指100{share_class}"


def format_limit_cell(desc):
    """
    将限购描述转换为固定宽度单元格，右对齐数值/状态。
    例如: '100元' -> '  100元', '10元' -> '   10元', '5元' -> '    5元', '暂停' -> '   暂停'
    在等宽显示下严格占据 7 个半角字符宽度，保证列绝对垂直对齐。
    """
    if not desc or "暂停" in desc:
        return "   暂停"
    if "开放" in desc:
        return "   开放"
    if "大额" in desc:
        return "   大额"
    m = re.search(r"(\d+)", desc)
    if m:
        val = int(m.group(1))
        if val >= 10000:
            s_val = f"{val // 10000}万"
            return f"   {s_val:>2}元"
        num_str = str(val)
        spaces = " " * (5 - len(num_str))
        return f"{spaces}{num_str}元"
    return "   限购"


def is_purchase_notice(title):
    """过滤筛选申购限制、暂停与恢复相关的有效业务公告。"""
    t = re.sub(r"\s+", "", title)
    if re.search(r"节假日|境外主要(?:市场|交易市场|投资场所).*(?:暂停|休市)", t):
        return False
    if re.search(r"费率优惠|优惠活动|终止.*销售|分红|定期报告|季度报告|半年度报告|年度报告", t):
        return False
    if re.search(
        r"恢复申购|暂停.*?申购|大额申购|暂停大额|恢复大额|限制金额|业务限额|申购.*(?:金额|限制|上限)",
        t,
    ):
        return True
    return False


def parse_notice_pdf(ann_id):
    """解析东方财富公告 PDF 文本。"""
    try:
        url = f"https://pdf.dfcfw.com/pdf/H2_{ann_id}_1.pdf"
        res = requests.get(url, headers=HEADERS, timeout=6)
        reader = pypdf.PdfReader(io.BytesIO(res.content))
        return "\n".join([p.extract_text() for p in reader.pages])
    except Exception:
        return ""


def get_direct_limit(code, agency_st, agency_lim, notices):
    """结合官方公告判断直销渠道（基金公司 APP/官网）限购情况。"""
    if not notices:
        if agency_st == "暂停申购":
            return "暂停申购", 0
        if agency_lim and 0 < agency_lim < 1000000:
            lim_val = int(agency_lim) if agency_lim == int(agency_lim) else agency_lim
            return f"限额{lim_val}元/天", agency_lim
        return "开放申购", None

    latest = notices[0]
    title = latest["TITLE"]

    if re.search(r"暂停.*?申购", title) and "大额" not in title:
        if "直销" in title and "代销" not in title:
            return "直销暂停申购", 0
        return "暂停申购", 0

    if "恢复申购" in title and "大额" not in title:
        return "开放申购", None

    pdf_text = parse_notice_pdf(latest["ID"])
    clean = re.sub(r"\s+", "", pdf_text)

    direct_match = re.search(
        r"直销(?:机构|渠道|平台|柜台).*?(?:不超过|限制(?:调整)?为|限额(?:为)?|高于|上限(?:为)?)([\d,.]+)(?:万|元)?",
        clean,
    )
    general_match = re.search(r"限制申购.*?金额.*?([\d,.]+)", clean) or re.search(
        r"(?:不超过|限制(?:调整)?为|限额(?:为)?|高于)([\d,.]+)(?:万|元)", clean
    )

    amt = None
    if direct_match:
        try:
            amt = float(direct_match.group(1).replace(",", ""))
        except Exception:
            pass
    if amt is None and general_match:
        try:
            amt = float(general_match.group(1).replace(",", ""))
        except Exception:
            pass

    if amt is not None:
        amt_str = f"{int(amt)}元/天" if amt == int(amt) else f"{amt}元/天"
        return f"限额{amt_str}", amt

    if agency_st == "暂停申购":
        return "暂停申购", 0
    return "限额申购", None


def fetch_fund_fees(code, cached_fees=None):
    """获取基金管理费率、托管费率、销售服务费率，计算综合运营年费率。"""
    for url in [
        f"http://fundf10.eastmoney.com/jbgk_{code}.html",
        f"http://fundf10.eastmoney.com/jjfl_{code}.html",
    ]:
        try:
            res = requests.get(url, headers=HEADERS, timeout=6)
            soup = bs4.BeautifulSoup(
                res.content.decode("utf-8", errors="ignore"), "html.parser"
            )
            data = {}
            for tr in soup.find_all("tr"):
                ths = [th.get_text(strip=True) for th in tr.find_all("th")]
                tds = [td.get_text(strip=True) for td in tr.find_all("td")]
                for th, td in zip(ths, tds):
                    data[th] = td
            m = data.get("管理费率", "0.00%").replace("（每年）", "").strip()
            c = data.get("托管费率", "0.00%").replace("（每年）", "").strip()
            s = data.get("销售服务费率", "0.00%").replace("（每年）", "").strip()

            m_val = float(m.replace("%", "")) if "%" in m else 0.0
            c_val = float(c.replace("%", "")) if "%" in c else 0.0
            s_val = float(s.replace("%", "")) if "%" in s else 0.0
            total_op = m_val + c_val + s_val
            if total_op > 0:
                return f"{total_op:.2f}%", m, c, s
        except Exception:
            time.sleep(0.2)
            continue

    if cached_fees and cached_fees[0] not in ["-", "0.00%"]:
        return cached_fees
    return "-", "-", "-", "-"


def _load_cache(cache_file):
    if os.path.exists(cache_file):
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def fetch_qdii_nasdaq_funds(cache_file=QDII_CACHE_FILE):
    """抓取全市场纳斯达克 100 场外 QDII 基金信息（排除 C 类基金）。"""
    print("正在拉取纳斯达克100 QDII场外基金目录...")
    r = requests.get(
        "https://fund.eastmoney.com/js/fundcode_search.js", headers=HEADERS, timeout=10
    )
    match = re.search(r"\[.*\]", r.text)
    funds = json.loads(match.group(0))
    nasdaq = [
        f for f in funds if ("纳斯达克" in f[2] or "纳指" in f[2]) and "100" in f[2]
    ]
    otc = [
        f
        for f in nasdaq
        if not (f[0].startswith(("15", "51")) and "联接" not in f[2])
    ]
    cny_funds = [
        f for f in otc if not any(c in f[2] for c in ["美元", "美钞", "美汇"])
    ]
    target_funds = [f for f in cny_funds if not is_c_class(f[2])]
    print(f"筛选得到纳斯达克100场外基金共 {len(target_funds)} 只 (已排除所有C类份额)")

    old_cache = _load_cache(cache_file)

    print("正在获取天天基金实时代销申购状态与费率...")
    df_pur = ak.fund_purchase_em()
    pur_map = {}
    for _, row in df_pur[
        df_pur["基金代码"].isin([f[0] for f in target_funds])
    ].iterrows():
        pur_map[row["基金代码"]] = {
            "status": row["申购状态"],
            "limit": row["日累计限定金额"],
            "fee": row["手续费"],
        }

    print("正在并发解析直销限额公告及运营费率...")

    def process_fund(fund):
        code, _, name, _, _ = fund
        pur = pur_map.get(code, {})
        agency_st = pur.get("status", "未知")
        agency_lim = pur.get("limit", 0)
        buy_fee = pur.get("fee", 0.0)

        if agency_st == "暂停申购":
            agency_desc, agency_amt = "暂停申购", 0
        elif agency_st in ["限大额", "开放申购"]:
            if 0 < agency_lim < 1000000:
                lim_val = (
                    int(agency_lim) if agency_lim == int(agency_lim) else agency_lim
                )
                agency_desc, agency_amt = f"限额{lim_val}元/天", agency_lim
            elif agency_st == "开放申购":
                agency_desc, agency_amt = "开放(不限额)", 999999999
            else:
                agency_desc, agency_amt = "限大额", agency_lim
        else:
            agency_desc, agency_amt = agency_st, 0

        notices = []
        try:
            url = f"https://api.fund.eastmoney.com/f10/JJGG?fundcode={code}&pageIndex=1&pageSize=15&type=5"
            res = requests.get(url, headers=HEADERS, timeout=5).json()
            items = res.get("Data", [])
            notices = [n for n in items if is_purchase_notice(n["TITLE"])]
        except Exception:
            pass

        direct_desc, direct_amt = get_direct_limit(code, agency_st, agency_lim, notices)

        cached_fee_info = None
        if (
            code in old_cache
            and old_cache[code].get("op_fee")
            and old_cache[code]["op_fee"] != "-/年"
        ):
            cached_fee_info = (old_cache[code]["op_fee"].replace("/年", ""), "-", "-", "-")
        op_total, m_fee, c_fee, s_fee = fetch_fund_fees(code, cached_fee_info)

        recent_notices = []
        three_days_ago = (get_beijing_time() - timedelta(days=3)).strftime("%Y-%m-%d")
        for n in notices:
            p_date = n.get("PUBLISHDATEDesc", "")
            if p_date >= three_days_ago:
                ann_id = n.get("ID", "")
                pdf_url = f"https://pdf.dfcfw.com/pdf/H2_{ann_id}_1.pdf" if ann_id else ""
                recent_notices.append((f"{p_date} {n['TITLE']}", pdf_url))

        return {
            "code": code,
            "name": name,
            "clean_name": clean_fund_name(name),
            "agency": agency_desc,
            "agency_amt": agency_amt,
            "direct": direct_desc,
            "direct_amt": direct_amt or 0,
            "buy_fee": f"{buy_fee:.2f}%"
            if isinstance(buy_fee, (int, float))
            else str(buy_fee),
            "op_fee": f"{op_total}/年",
            "op_detail": f"管{m_fee}+托{c_fee}"
            + (f"+销{s_fee}" if s_fee != "0.00%" else ""),
            "recent_notices": recent_notices,
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        return list(ex.map(process_fund, target_funds))


def build_qdii_report(results, today=None, cache_file=QDII_CACHE_FILE, save_cache=True):
    """生成纳指 100 QDII 日报：先说整体 -> 今日变化 -> 手机端定宽速览表与明细。"""
    if today is None:
        today = get_beijing_time()
    today_str = f"{today.strftime('%m/%d')} {get_session_tag(today)}"
    total_count = len(results)

    purchasable, suspended = [], []
    for r in results:
        can_buy_agency = "限额" in r["agency"] or "开放" in r["agency"]
        can_buy_direct = "限额" in r["direct"] or "开放" in r["direct"]
        if can_buy_agency or can_buy_direct:
            purchasable.append(r)
        else:
            suspended.append(r)

    purchasable.sort(
        key=lambda item: max(item["direct_amt"], item["agency_amt"]), reverse=True
    )
    suspended.sort(key=lambda x: x["code"])

    old_cache = _load_cache(cache_file)
    changes = []
    for r in results:
        code = r["code"]
        if code in old_cache:
            old = old_cache[code]
            c_name = r["clean_name"]
            if old.get("agency") != r["agency"]:
                changes.append(
                    f"• <b>{c_name}({code})</b>: 代销由 <code>{old.get('agency')}</code> 变为 <code>{r['agency']}</code>"
                )
            if old.get("direct") != r["direct"]:
                changes.append(
                    f"• <b>{c_name}({code})</b>: 直销由 <code>{old.get('direct')}</code> 变为 <code>{r['direct']}</code>"
                )
            if old.get("op_fee") != r["op_fee"]:
                changes.append(
                    f"• <b>{c_name}({code})</b>: 运营费变更为 <code>{r['op_fee']}</code>"
                )

    ann_highlights = []
    seen_ann = set()
    for r in results:
        for ann_item in r.get("recent_notices", []):
            ann_text, ann_url = (
                ann_item if isinstance(ann_item, tuple) else (str(ann_item), "")
            )
            if ann_text not in seen_ann:
                seen_ann.add(ann_text)
                safe_text = html.escape(ann_text, quote=False)
                link_part = (
                    f" <a href='{html.escape(ann_url, quote=True)}'>[公告PDF]</a>"
                    if ann_url
                    else ""
                )
                ann_highlights.append(f"📢 <b>{r['clean_name']}</b>: {safe_text}{link_part}")

    if save_cache:
        new_cache = {
            r["code"]: {
                "name": r["name"],
                "agency": r["agency"],
                "direct": r["direct"],
                "buy_fee": r["buy_fee"],
                "op_fee": r["op_fee"],
            }
            for r in results
        }
        try:
            os.makedirs(os.path.dirname(os.path.abspath(cache_file)), exist_ok=True)
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(new_cache, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    msg = f"<b>🇺🇸 纳斯达克100 QDII 场外指数基金日报 ({today_str})</b>\n"
    msg += "━━━━━━━━━━━━━━━━━━━━━\n\n"

    msg += "<b>📊 【整体概况】</b>\n"
    msg += f"• <b>监控范围</b>：共 <b>{total_count}</b> 只场外基金（已剔除所有C类份额）\n"
    msg += f"• <b>申购状态</b>：<b>{len(purchasable)}</b> 只可申购(大多大额限购)，<b>{len(suspended)}</b> 只暂停申购\n"
    if purchasable:
        max_d = max(r["direct_amt"] for r in purchasable)
        max_a = max(r["agency_amt"] for r in purchasable)
        msg += f"• <b>额度极值</b>：代销单日最高 <b>{int(max_a)}元/天</b>，直销单日最高 <b>{int(max_d)}元/天</b>\n"
    msg += "• <b>额度现状</b>：QDII外汇额度整体依然极度紧俏，仅少数基金公司留有少量每日小额申购限额。\n\n"

    msg += "<b>⚡ 【今日变化情况】</b>\n"
    if changes:
        msg += "\n".join(changes[:8]) + "\n"
    elif not old_cache:
        msg += "• ℹ️ 首次建立非C类基准快照，明日起将实时对比并汇报额度变动。\n"
    else:
        msg += "• 今日申购状态及限额与昨日持平，暂无最新调整。\n"

    if ann_highlights:
        msg += "<b>最新公告动态：</b>\n" + "\n".join(ann_highlights[:3]) + "\n"
    msg += "\n"

    msg += "<b>📋 【基金限购与费率列表】</b>\n\n"
    msg += "<b>🟢 可申购 / 限额申购基金速览表：</b>\n"
    msg += "<pre>\n"
    msg += "代码   基金简称       代销    直销   运营费\n"
    msg += "----------------------------------------\n"
    for r in purchasable:
        p_name = pad_to(r["clean_name"], 14)
        a_cell = format_limit_cell(r["agency"])
        d_cell = format_limit_cell(r["direct"])
        op = r["op_fee"].replace("/年", "")
        msg += f"{r['code']} {p_name} {a_cell} {d_cell}  {op}\n"
    msg += "</pre>\n\n"

    msg += "<b>🔍 可申购基金明细（含申购费与运营明细）：</b>\n"
    for r in purchasable:
        msg += f"<b>• {r['clean_name']}</b> (<code>{r['code']}</code>)\n"
        msg += f"  ├ <b>限购</b>：代销 <code>{r['agency']}</code> ｜ 直销 <code>{r['direct']}</code>\n"
        msg += f"  └ <b>费用</b>：申购 <code>{r['buy_fee']}</code> ｜ 运营 <code>{r['op_fee']}</code> ({r['op_detail']})\n"

    msg += f"\n<b>🔴 暂停申购基金清单 (共 {len(suspended)} 只)：</b>\n"
    msg += "<pre>\n"
    msg += "代码   基金简称       状态     运营费\n"
    msg += "------------------------------------\n"
    for r in suspended:
        p_name = pad_to(r["clean_name"], 14)
        op = r["op_fee"].replace("/年", "")
        msg += f"{r['code']} {p_name} 暂停申购  {op}\n"
    msg += "</pre>\n"

    msg += (
        "\n<i>💡 份额说明：A类为常规前端收费(免销售服务费)；"
        "I类为机构/互联网专属低费率份额(0申购费+极低销售服务费)；"
        "D类为电子直销定制份额(0申购费+计提销售服务费)。\n"
        "注：申购费通常可享代销平台1折优惠(约0.10%-0.12%)。直销限额以基金官方APP为准，代销以天天基金/蚂蚁为准。</i>"
    )
    return msg


def generate_qdii_report(today, cache_file=QDII_CACHE_FILE, save_cache=True):
    """拉取并生成完整的纳指 100 QDII 场外基金监控日报。"""
    funds = fetch_qdii_nasdaq_funds(cache_file=cache_file)
    return build_qdii_report(funds, today, cache_file=cache_file, save_cache=save_cache)
