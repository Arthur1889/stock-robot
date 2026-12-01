"""公共基础模块：路径与环境配置、交易日与排版工具、共享行情接口及 Telegram 推送。"""

from datetime import datetime, timedelta, timezone
import os
import re
import time

import akshare as ak
from chinese_calendar import is_workday
import pandas as pd
import requests

# ==================== 路径与全局配置 ====================
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QDII_CACHE_FILE = os.path.join(BASE_DIR, "qdii_cache.json")
BEIJING_TZ = timezone(timedelta(hours=8))

TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://fundf10.eastmoney.com/",
}


# ==================== 时间、交易日与格式化工具 ====================
def get_beijing_time():
    """获取当前北京时间 (UTC+8)。"""
    return datetime.now(BEIJING_TZ)


def get_session_tag(dt):
    """根据北京时间小时数返回时段标签（早报 / 收盘）。"""
    return "早报" if dt.hour < 12 else "收盘"


def is_trading_day(dt):
    """精确判断是否为 A 股与国内公募基金交易日（剔除周末、调休周末及法定节假日）。"""
    d = dt.date() if isinstance(dt, datetime) else dt
    if d.weekday() >= 5:
        return False
    return is_workday(d)


def create_bar(pct):
    """创建 10 格绿色/白色估值进度条。"""
    length = 10
    filled = int(max(0, min(pct, 100)) / 10)
    return "🟩" * filled + "⬜" * (length - filled)


def get_valuation_status(pos):
    """统一红绿灯估值区间判定（<30% 低估 / 30%~70% 适中 / >70% 高估）。"""
    if pos < 30:
        return "🟢 处于低估 (适合布局)"
    if pos > 70:
        return "🔴 处于高估 (注意风险)"
    return "🟡 估值适中 (正常持有)"


def get_status_emoji(pe_pct=None, pos_5y=None):
    """根据估值分位(优先)或5年点位分位返回红绿灯图标。"""
    metric = pe_pct if pe_pct is not None else pos_5y
    if metric is None:
        return "⚪"
    if metric < 30:
        return "🟢"
    if metric > 70:
        return "🔴"
    return "🟡"


def display_width(s):
    """计算包含中英文字符的等宽显示宽度 (全角汉字算 2，半角字符算 1)。"""
    w = 0
    for ch in s:
        if "\u4e00" <= ch <= "\u9fff" or "\uff01" <= ch <= "\uffee":
            w += 2
        else:
            w += 1
    return w


def pad_to(s, target_w, align="left"):
    """按显示宽度填充半角空格，确保在手机端等宽表格下精准对齐。"""
    w = display_width(s)
    if w >= target_w:
        return s
    pad = " " * (target_w - w)
    return (s + pad) if align == "left" else (pad + s)


def calc_pos_5y(series):
    """计算最新点位在近 5 年(约 1250 个交易日)历史中的位置分位 (0~100)。"""
    s = series.dropna().tail(1250)
    if len(s) < 2:
        return None
    cur = float(s.iloc[-1])
    p_min, p_max = float(s.min()), float(s.max())
    if p_max == p_min:
        return 50.0
    return (cur - p_min) / (p_max - p_min) * 100


# ==================== 共享行情与估值数据源 ====================
def fetch_danjuan_index_map():
    """从蛋卷估值接口一次性获取全市场核心指数近 10 年官方 PE/PB/分位/ROE/股息率。"""
    dj_map = {}
    headers = {"User-Agent": HEADERS["User-Agent"]}
    try:
        res = requests.get(
            "https://danjuanfunds.com/djapi/index_eva/dj",
            headers=headers,
            timeout=10,
        ).json()
        for it in res.get("data", {}).get("items", []):
            dj_map[it.get("index_code")] = it
    except Exception as e:
        print(f"获取蛋卷全市场估值失败: {e}")
    return dj_map


def fetch_danjuan_pe_bands(codes=("NDX", "SP500")):
    """获取蛋卷指定指数的近 10 年 PE 30/50/70 分位参考线与极值。"""
    pe_bands = {}
    headers = {"User-Agent": HEADERS["User-Agent"]}
    for code in codes:
        try:
            res = requests.get(
                f"https://danjuanfunds.com/djapi/index_eva/pe_history/{code}?day=all",
                headers=headers,
                timeout=10,
            ).json()
            lines = {
                ln.get("line_name"): ln.get("line_value")
                for ln in res.get("data", {}).get("horizontal_lines", [])
            }
            hist = res.get("data", {}).get("index_eva_pe_growths", [])
            pe_vals = [h["pe"] for h in hist if h.get("pe")]
            pe_bands[code] = {
                "p30": lines.get("30分位值"),
                "p50": lines.get("中位值"),
                "p70": lines.get("70分位值"),
                "min_10y": min(pe_vals) if pe_vals else None,
                "max_10y": max(pe_vals) if pe_vals else None,
            }
        except Exception as e:
            print(f"获取蛋卷 {code} PE历史参考线失败: {e}")
    return pe_bands


def fetch_sina_realtime_quotes(codes):
    """通过新浪实时行情接口批量拉取指数最新点位、日涨跌幅与交易日期 (消除 15:15 日线延迟)。"""
    quotes = {}
    if not codes:
        return quotes
    try:
        url = f"https://hq.sinajs.cn/list={','.join(codes)}"
        res = requests.get(
            url,
            headers={
                "Referer": "https://finance.sina.com.cn",
                "User-Agent": HEADERS["User-Agent"],
            },
            timeout=8,
        )
        text = res.content.decode("gbk", errors="ignore")
        for line in text.strip().splitlines():
            m = re.match(r'var hq_str_([^=]+)="(.*)";?', line.strip())
            if not m:
                continue
            code, payload = m.group(1), m.group(2)
            if not payload:
                continue
            parts = payload.split(",")
            if code.startswith("rt_hk") and len(parts) >= 18:
                prev = float(parts[3]) if parts[3] else 0.0
                cur = float(parts[6]) if parts[6] and float(parts[6]) > 0 else prev
                chg = (
                    float(parts[8])
                    if parts[8]
                    else ((cur - prev) / prev * 100 if prev > 0 else 0.0)
                )
                dt_str = parts[17].replace("/", "-") if parts[17] else ""
                tm_str = parts[18][:5] if len(parts) > 18 and parts[18] else ""
                quotes[code] = {"price": cur, "chg": chg, "date": dt_str, "time": tm_str}
            elif len(parts) >= 31:
                prev = float(parts[2]) if parts[2] else 0.0
                cur = float(parts[3]) if parts[3] and float(parts[3]) > 0 else prev
                chg = (cur - prev) / prev * 100 if prev > 0 else 0.0
                dt_str = parts[30] if parts[30] else ""
                tm_str = parts[31][:5] if len(parts) > 31 and parts[31] else ""
                quotes[code] = {"price": cur, "chg": chg, "date": dt_str, "time": tm_str}
    except Exception as e:
        print(f"拉取新浪实时指数行情失败: {e}")
    return quotes


def fetch_yahoo_index_history(symbol):
    """通过 Yahoo Finance v8 5年日线接口获取全球指数点位、日涨跌及近 5 年点位分位。"""
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/"
        f"{requests.utils.quote(symbol, safe='')}?range=5y&interval=1d"
    )
    res = requests.get(
        url, headers={"User-Agent": HEADERS["User-Agent"]}, timeout=10
    ).json()
    chart = res["chart"]["result"][0]
    raw_closes = chart["indicators"]["quote"][0]["close"]
    closes = [float(c) for c in raw_closes if c is not None]
    if len(closes) < 2:
        raise ValueError(f"Yahoo 返回 {symbol} 有效收盘数据不足")
    price = closes[-1]
    prev = closes[-2]
    chg = (price - prev) / prev * 100
    pos_5y = calc_pos_5y(pd.Series(closes))
    ts_list = chart.get("timestamp") or []
    trade_date = (
        datetime.fromtimestamp(ts_list[-1], tz=BEIJING_TZ).strftime("%Y-%m-%d")
        if ts_list
        else ""
    )
    return price, chg, pos_5y, trade_date


def fetch_us_10y_yield():
    """获取美国 10 年期国债收益率 (%) 作为全球无风险利率锚。"""
    try:
        r = requests.get(
            "https://query1.finance.yahoo.com/v8/finance/chart/%5ETNX?range=5d&interval=1d",
            headers={"User-Agent": HEADERS["User-Agent"]},
            timeout=6,
        ).json()
        val = r["chart"]["result"][0]["meta"].get("regularMarketPrice")
        if val is not None:
            return float(val)
    except Exception:
        pass
    try:
        df_bond = ak.bond_zh_us_yield_em()
        s = df_bond["美国国债收益率10年"].dropna()
        if not s.empty:
            return float(s.iloc[-1])
    except Exception as e:
        print(f"获取10年期美债收益率失败: {e}")
    return None


def fetch_yahoo_etf_pes(symbols):
    """补充获取境外指数对应旗舰 ETF 的 TTM PE (仅作辅助参考)。"""
    etf_pe = {}
    syms = [s for s in symbols if s]
    if not syms:
        return etf_pe
    try:
        sess = requests.Session()
        sess.headers.update({"User-Agent": HEADERS["User-Agent"]})
        sess.get("https://fc.yahoo.com", timeout=6)
        crumb = sess.get(
            "https://query2.finance.yahoo.com/v1/test/getcrumb", timeout=6
        ).text.strip()
        if crumb and "<" not in crumb:
            url = (
                f"https://query2.finance.yahoo.com/v7/finance/quote"
                f"?symbols={','.join(syms)}&crumb={crumb}"
            )
            res = sess.get(url, timeout=8).json()
            for q in res.get("quoteResponse", {}).get("result", []):
                if q.get("trailingPE"):
                    etf_pe[q["symbol"]] = float(q["trailingPE"])
    except Exception as e:
        print(f"获取Yahoo ETF PE辅助数据失败(不影响主流程): {e}")
    return etf_pe


# ==================== Telegram 推送与安全分片 ====================
def split_telegram_html(text, max_len=3800):
    """HTML 标签感知的安全分片器：防止长消息切分截断 <pre>/<i>/<b> 导致 Telegram 报 400。"""
    if len(text) <= max_len:
        return [text]

    tag_re = re.compile(r"<(/?)(pre|i|b|code|blockquote)\b[^>]*>", re.IGNORECASE)
    chunks = []
    current_chunk = ""
    open_tags = []

    for line in text.splitlines(keepends=True):
        close_overhead = sum(len(t) + 3 for t in open_tags)
        is_closing_only = line.strip().startswith("</")
        if (
            current_chunk
            and not is_closing_only
            and (len(current_chunk) + len(line) + close_overhead > max_len)
        ):
            closing_str = "".join(f"</{t}>" for t in reversed(open_tags))
            chunks.append(current_chunk + closing_str)
            reopen_str = "".join(
                f"<{t}>\n" if t == "pre" else f"<{t}>" for t in open_tags
            )
            current_chunk = reopen_str + line
        else:
            current_chunk += line

        for m in tag_re.finditer(line):
            is_close, tag = bool(m.group(1)), m.group(2).lower()
            if not is_close:
                open_tags.append(tag)
            else:
                for idx in range(len(open_tags) - 1, -1, -1):
                    if open_tags[idx] == tag:
                        open_tags.pop(idx)
                        break

    if current_chunk.strip():
        closing_str = "".join(f"</{t}>" for t in reversed(open_tags))
        chunks.append(current_chunk + closing_str)
    return chunks


def send_telegram_message(text, bot_token=None, chat_id=None):
    """发送消息到 Telegram，超长消息自动做 HTML 安全切分避免 400 错误。"""
    token = bot_token if bot_token is not None else TG_BOT_TOKEN
    target = chat_id if chat_id is not None else TG_CHAT_ID
    if not token or not target or not text:
        print("未配置 TG_BOT_TOKEN 或 TG_CHAT_ID，跳过推送。")
        return

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    chunks = split_telegram_html(text, max_len=3800)

    for i, chunk in enumerate(chunks, 1):
        try:
            res = requests.post(
                url,
                json={
                    "chat_id": target,
                    "text": chunk,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
                timeout=15,
            )
            if res.ok:
                print(f"Telegram 消息发送成功 (分片 {i}/{len(chunks)})")
            else:
                print(f"Telegram 发送响应失败: {res.status_code} - {res.text}")
        except Exception as e:
            print(f"Telegram 请求异常: {e}")
        time.sleep(0.5)
