"""公共行情与估值数据拉取模块：蛋卷估值、新浪实时行情、Yahoo Finance 日线/美债/ETF PE。"""

import re
from datetime import datetime

import akshare as ak
import pandas as pd
import requests

from stock_robot.config import BEIJING_TZ, HEADERS
from stock_robot.utils import calc_pos_5y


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
