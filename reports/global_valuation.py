"""报表 3：全世界主要股指估值日报 + 纳斯达克 100 与标普 500 深度估值表。"""

import akshare as ak
import pandas as pd

from reports.common import (
    calc_pos_5y,
    fetch_danjuan_index_map,
    fetch_danjuan_pe_bands,
    fetch_sina_realtime_quotes,
    fetch_us_10y_yield,
    fetch_yahoo_etf_pes,
    fetch_yahoo_index_history,
    get_session_tag,
    get_status_emoji,
    pad_to,
)

# (显示简称, 行情源, 代码, 蛋卷估值代码, Yahoo参考ETF代码)
GLOBAL_INDICES_SPEC = [
    ("纳指100", "yahoo", "^NDX", "NDX", "QQQ"),
    ("标普500", "yahoo", "^GSPC", "SP500", "SPY"),
    ("道琼斯", "yahoo", "^DJI", None, "DIA"),
    ("德国DAX", "yahoo", "^GDAXI", "GDAXI", "EWG"),
    ("英国富时", "yahoo", "^FTSE", None, "EWU"),
    ("法国CAC", "yahoo", "^FCHI", None, "EWQ"),
    ("欧洲50", "yahoo", "^STOXX50E", None, "FEZ"),
    ("日经225", "yahoo", "^N225", None, "EWJ"),
    ("印度孟买", "yahoo", "^BSESN", "935600", "INDA"),
    ("韩国综合", "yahoo", "^KS11", None, "EWY"),
    ("恒生指数", "yahoo", "^HSI", "HKHSI", None),
    ("沪深300", "zh_sina", "sh000300", "SH000300", None),
]


def generate_global_valuation_report(today, dj_map=None):
    """生成独立报表 3：全世界主要股指估值日报 + 纳斯达克 100 与标普 500 深度估值表。"""
    session_tag = get_session_tag(today)
    print("正在拉取全球主要股指行情与估值数据...")

    if dj_map is None:
        dj_map = fetch_danjuan_index_map()
    pe_bands = fetch_danjuan_pe_bands(("NDX", "SP500"))
    us_10y = fetch_us_10y_yield()

    need_etfs = [spec[4] for spec in GLOBAL_INDICES_SPEC if spec[3] is None and spec[4]]
    etf_pe_map = fetch_yahoo_etf_pes(need_etfs)

    def fetch_item(spec):
        label, source, code, dj_code, etf_sym = spec
        price, chg, pos_5y, trade_date = None, None, None, ""
        try:
            if source == "yahoo":
                price, chg, pos_5y, trade_date = fetch_yahoo_index_history(code)
            elif source == "zh_sina":
                fetch_zh = getattr(ak, "index_zh_daily_sina", None) or getattr(
                    ak, "stock_zh_index_daily"
                )
                df = fetch_zh(symbol=code)
                rt = fetch_sina_realtime_quotes([code]).get(code)
                if rt and rt.get("price"):
                    price = rt["price"]
                    chg = rt["chg"]
                    trade_date = rt.get("date") or str(df["date"].iloc[-1])
                    closes_for_pos = (
                        pd.concat([df["close"], pd.Series([price])], ignore_index=True)
                        if trade_date != str(df["date"].iloc[-1])
                        else df["close"]
                    )
                    pos_5y = calc_pos_5y(closes_for_pos)
                else:
                    price = float(df["close"].iloc[-1])
                    prev = float(df["close"].iloc[-2])
                    chg = (price - prev) / prev * 100
                    pos_5y = calc_pos_5y(df["close"])
                    trade_date = str(df["date"].iloc[-1])
            elif source == "us_sina":
                df = ak.index_us_daily_sina(symbol=code)
                price = float(df["close"].iloc[-1])
                prev = float(df["close"].iloc[-2])
                chg = (price - prev) / prev * 100
                pos_5y = calc_pos_5y(df["close"])
                trade_date = str(df["date"].iloc[-1])
        except Exception as e:
            print(f"抓取全球指数 {label} ({code}) 失败: {e}")

        dj = dj_map.get(dj_code) if dj_code else None
        pe = float(dj["pe"]) if dj and dj.get("pe") else etf_pe_map.get(etf_sym)
        pe_pct = (
            float(dj["pe_percentile"]) * 100
            if dj and dj.get("pe_percentile") is not None
            else None
        )
        pb = float(dj["pb"]) if dj and dj.get("pb") else None
        pb_pct = (
            float(dj["pb_percentile"]) * 100
            if dj and dj.get("pb_percentile") is not None
            else None
        )
        roe = float(dj["roe"]) * 100 if dj and dj.get("roe") is not None else None
        div_yield = (
            float(dj["yeild"]) * 100 if dj and dj.get("yeild") is not None else None
        )
        peg = float(dj["peg"]) if dj and dj.get("peg") is not None else None

        return {
            "label": label,
            "dj_code": dj_code,
            "price": price,
            "chg": chg,
            "pos_5y": pos_5y,
            "trade_date": trade_date,
            "pe": pe,
            "pe_pct": pe_pct,
            "pb": pb,
            "pb_pct": pb_pct,
            "roe": roe,
            "div_yield": div_yield,
            "peg": peg,
            "has_index_pe": bool(dj and dj.get("pe")),
        }

    items = [fetch_item(spec) for spec in GLOBAL_INDICES_SPEC]

    valid_chg = [x for x in items if x["chg"] is not None]
    up_cnt = sum(1 for x in valid_chg if x["chg"] > 0)
    down_cnt = sum(1 for x in valid_chg if x["chg"] < 0)

    ndx = next((x for x in items if x["dj_code"] == "NDX"), None)
    spx = next((x for x in items if x["dj_code"] == "SP500"), None)

    msg = f"<b>🌍 全球主要股指 &amp; 美股核心估值日报 ({today.strftime('%m/%d')} {session_tag})</b>\n"
    msg += "━━━━━━━━━━━━━━━━━━━━━\n\n"
    msg += "<b>🌐 【全球市场总览】</b>\n"
    msg += f"• <b>涨跌分布</b>：监控 <b>{len(valid_chg)}</b> 个全球主要市场，<b>{up_cnt}</b> 涨 <b>{down_cnt}</b> 跌。\n"
    if us_10y is not None:
        msg += f"• <b>全球定价锚</b>：美国10年期国债收益率 <code>{us_10y:.2f}%</code>。\n"

    if ndx and spx:
        def fmt_num(v, fmt="{:.2f}"):
            return fmt.format(v) if v is not None else "-"

        def fmt_pct(v):
            return f"{v:.1f}%" if v is not None else "-"

        def fmt_pe_band(code):
            b = pe_bands.get(code, {})
            if b.get("p30") and b.get("p50") and b.get("p70"):
                return f"{round(b['p30'])}/{round(b['p50'])}/{round(b['p70'])}"
            return "-"

        def fmt_ey(pe):
            return f"{100 / pe:.2f}%" if pe and pe > 0 else "-"

        def fmt_erp(pe):
            if pe and pe > 0 and us_10y is not None:
                return f"{(100 / pe - us_10y):+.2f}%"
            return "-"

        us_rows = [
            ("最新点位", fmt_num(ndx["price"]), fmt_num(spx["price"])),
            (
                "日涨跌幅",
                f"{ndx['chg']:+.2f}%" if ndx["chg"] is not None else "-",
                f"{spx['chg']:+.2f}%" if spx["chg"] is not None else "-",
            ),
            ("五年点位", fmt_pct(ndx["pos_5y"]), fmt_pct(spx["pos_5y"])),
            ("市盈率PE", fmt_num(ndx["pe"]), fmt_num(spx["pe"])),
            ("PE历史分位", fmt_pct(ndx["pe_pct"]), fmt_pct(spx["pe_pct"])),
            ("PE30/50/70", fmt_pe_band("NDX"), fmt_pe_band("SP500")),
            ("市净率PB", fmt_num(ndx["pb"]), fmt_num(spx["pb"])),
            ("PB历史分位", fmt_pct(ndx["pb_pct"]), fmt_pct(spx["pb_pct"])),
            (
                "ROE回报率",
                f"{ndx['roe']:.1f}%" if ndx["roe"] is not None else "-",
                f"{spx['roe']:.1f}%" if spx["roe"] is not None else "-",
            ),
            (
                "股息率",
                f"{ndx['div_yield']:.2f}%" if ndx["div_yield"] is not None else "-",
                f"{spx['div_yield']:.2f}%" if spx["div_yield"] is not None else "-",
            ),
            ("PEG估值", fmt_num(ndx["peg"]), fmt_num(spx["peg"])),
            ("盈利收益率", fmt_ey(ndx["pe"]), fmt_ey(spx["pe"])),
            ("风险溢价ERP", fmt_erp(ndx["pe"]), fmt_erp(spx["pe"])),
        ]

        msg += "\n<b>🇺🇸 【纳指100 &amp; 标普500 估值对比表】</b>\n"
        msg += "<pre>\n"
        msg += (
            f"{pad_to('核心指标', 12)} "
            f"{pad_to('纳指100', 10, 'right')} "
            f"{pad_to('标普500', 10, 'right')}\n"
        )
        msg += "-" * 34 + "\n"
        for k, v1, v2 in us_rows:
            msg += (
                f"{pad_to(k, 12)} "
                f"{pad_to(v1, 10, 'right')} "
                f"{pad_to(v2, 10, 'right')}\n"
            )
        msg += "</pre>\n"

        def eva_label(pct):
            if pct is None:
                return "暂无"
            if pct < 30:
                return "🟢 偏低估"
            if pct > 70:
                return "🔴 偏高估"
            return "🟡 适中"

        msg += (
            f"• <b>纳指100</b>：PE <code>{fmt_num(ndx['pe'])}</code> "
            f"(10年分位 <code>{fmt_pct(ndx['pe_pct'])}</code>，{eva_label(ndx['pe_pct'])})\n"
            f"• <b>标普500</b>：PE <code>{fmt_num(spx['pe'])}</code> "
            f"(10年分位 <code>{fmt_pct(spx['pe_pct'])}</code>，{eva_label(spx['pe_pct'])})\n"
        )

    msg += "\n<b>📊 【全世界主要股指估值速览表】</b>\n"
    msg += "<pre>\n"
    msg += (
        f"{pad_to('全球指数', 9)} {pad_to('涨跌', 7, 'right')} "
        f"{pad_to('PE', 5, 'right')} 分位/状态\n"
    )
    msg += "-" * 35 + "\n"
    for x in items:
        chg_s = f"{x['chg']:+.2f}%" if x["chg"] is not None else "-"
        pe_s = f"{x['pe']:.1f}" if x["pe"] is not None else "-"
        emoji = get_status_emoji(x["pe_pct"], x["pos_5y"])
        if x["pe_pct"] is not None:
            stat_s = f"PE{x['pe_pct']:>2.0f}% {emoji}"
        elif x["pos_5y"] is not None:
            stat_s = f"位{x['pos_5y']:>2.0f}% {emoji}"
        else:
            stat_s = f" -   {emoji}"
        msg += (
            f"{pad_to(x['label'], 9)} {pad_to(chg_s, 7, 'right')} "
            f"{pad_to(pe_s, 5, 'right')} {stat_s}\n"
        )
    msg += "</pre>\n"

    msg += (
        "\n<i>注：1) 纳指100/标普500/德国DAX/印度/恒生/沪深300 的PE与分位采自蛋卷近10年指数估值口径；"
        "其余市场展示5年点位分位，PE参考其海外旗舰ETF口径。\n"
        "2) 🟢代表分位&lt;30%偏低，🟡为30%~70%适中，🔴为&gt;70%偏高；"
        "ERP = 盈利收益率(1/PE) - 10年期美债收益率。</i>"
    )
    return msg
