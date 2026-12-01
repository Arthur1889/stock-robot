"""报表 1：A股/港股核心指数估值日报（蛋卷 10 年真实 PE/PB 分位 + 新浪实时行情）。"""

import re

import akshare as ak

from reports.common import (
    create_bar,
    fetch_danjuan_index_map,
    fetch_sina_realtime_quotes,
    get_session_tag,
    get_valuation_status,
)

# (展示名称, 新浪实时代码, 蛋卷估值代码)
CN_BROAD_SPECS = [
    ("沪深300 (白马蓝筹)", "sh000300", "SH000300"),
    ("创业板指 (科技成长)", "sz399006", "SZ399006"),
    ("中证500 (中小盘)", "sh000905", "SH000905"),
    ("中证1000 (微盘代表)", "sh000852", "SH000852"),
]

CN_INDUSTRY_SPECS = [
    ("中证白酒 (消费核心)", "sz399997", "SZ399997"),
    ("全指信息 (芯片硬科技)", "sh000993", "SH000993"),
    ("科创50 (半导体科创)", "sh000688", "SH000688"),
    ("恒生科技 (港股互联)", "rt_hkHSTECH", "HKHSTECH"),
]


def fetch_single_index(name, sina_code, dj_code, dj_map, rt_quotes):
    """结合蛋卷 10 年真实 PE/PB 分位与新浪实时行情组装单只指数估值信息。"""
    clean_name = re.sub(r"\s*\(.*?\)", "", name).strip()
    rt = rt_quotes.get(sina_code) or {}
    price = rt.get("price")
    chg = rt.get("chg")
    price_date = rt.get("date", "")

    dj = dj_map.get(dj_code) if dj_code else None
    if dj and dj.get("pe_percentile") is not None:
        pos = round(float(dj["pe_percentile"]) * 100, 1)
        pe = float(dj["pe"]) if dj.get("pe") else None
        pb = float(dj["pb"]) if dj.get("pb") else None
        pb_pct = (
            round(float(dj["pb_percentile"]) * 100, 1)
            if dj.get("pb_percentile") is not None
            else None
        )
        div_yield = (
            round(float(dj["yeild"]) * 100, 2)
            if dj.get("yeild") is not None
            else None
        )
        val_date = str(dj.get("date", ""))
        return {
            "name": name,
            "clean_name": clean_name,
            "code": sina_code,
            "pos": pos,
            "pos_label": "PE分位",
            "pe": pe,
            "pb": pb,
            "pb_pct": pb_pct,
            "div_yield": div_yield,
            "val_date": val_date,
            "price": price,
            "chg": chg,
            "price_date": price_date,
            "bar": create_bar(pos),
            "status": get_valuation_status(pos),
        }

    # 兜底：若蛋卷接口临时异常，回退为近 3 年历史收盘价排序分位
    try:
        if sina_code == "rt_hkHSTECH":
            fetch_hk = getattr(ak, "index_hk_daily_sina", None) or getattr(
                ak, "stock_hk_index_daily_sina"
            )
            df = fetch_hk(symbol="HSTECH")
        else:
            fetch_zh = getattr(ak, "index_zh_daily_sina", None) or getattr(
                ak, "stock_zh_index_daily"
            )
            df = fetch_zh(symbol=sina_code)

        cur_p = price if price else float(df["close"].iloc[-1])
        if chg is None and len(df) >= 2:
            prev_p = float(df["close"].iloc[-2])
            chg = (cur_p - prev_p) / prev_p * 100
        df_3y = df.tail(750)
        pos = round(float((df_3y["close"] <= cur_p).mean() * 100), 1)
        return {
            "name": name,
            "clean_name": clean_name,
            "code": sina_code,
            "pos": pos,
            "pos_label": "3年点位分位",
            "pe": None,
            "pb": None,
            "pb_pct": None,
            "div_yield": None,
            "val_date": str(df["date"].iloc[-1])[5:],
            "price": cur_p,
            "chg": chg,
            "price_date": price_date or str(df["date"].iloc[-1]),
            "bar": create_bar(pos),
            "status": get_valuation_status(pos),
        }
    except Exception as e:
        print(f"抓取指数 {name} ({sina_code}) 失败: {e}")
        return None


def create_valuation_summary(items):
    """根据核心指数真实 PE 估值分位自动生成每日总结 (统一 30%/70% 阈值)。"""
    if not items:
        return ""

    low_items = [x for x in items if x["pos"] < 30]
    mid_items = [x for x in items if 30 <= x["pos"] <= 70]
    high_items = [x for x in items if x["pos"] > 70]

    avg_pos = sum(x["pos"] for x in items) / len(items)
    min_item = min(items, key=lambda x: x["pos"])
    max_item = max(items, key=lambda x: x["pos"])

    if avg_pos < 30:
        temp_status = "🟢 整体处于历史偏低估值区间，中长期配置性价比突出"
        advice = "多数核心资产位于价值洼地，建议保持积极心态，逢低分批定投布局。"
    elif avg_pos > 70:
        temp_status = "🔴 整体估值处于偏高水位，需警惕短期高位震荡风险"
        advice = "部分板块估值较为亢奋，建议以稳健持仓为主，注意控制仓位防守。"
    else:
        temp_status = "🟡 整体估值处于合理适中区间，结构性分化较为明显"
        advice = "宽基与行业分化并存，建议采取哑铃策略，侧重低估宽基与高景气龙头均衡配置。"

    summary = "<b>📝 【今日估值每日总结】</b>\n"
    summary += f"• <b>大盘温度</b>：{temp_status}（核心指数平均PE分位 <b>{avg_pos:.1f}%</b>）。\n"
    summary += (
        f"• <b>格局分布</b>：监控的 {len(items)} 个核心板块中，"
        f"<b>{len(low_items)}</b> 个低估(&lt;30%)、<b>{len(mid_items)}</b> 个适中、<b>{len(high_items)}</b> 个高估(&gt;70%)。\n"
    )
    summary += f"• <b>估值洼地</b>：<b>{min_item['clean_name']}</b> PE分位仅 <code>{min_item['pos']:.1f}%</code>，处低位布局舒适区。\n"
    summary += f"• <b>估值高位</b>：<b>{max_item['clean_name']}</b> PE分位达 <code>{max_item['pos']:.1f}%</code>，注意高位波动与回调风险。\n"
    summary += f"• <b>投资策略</b>：{advice}\n"
    return summary


def _format_valuation_card(item):
    """格式化单只指数估值卡片 (实时点位涨跌 + 10 年 PE/PB 分位 + 股息率)。"""
    price_part = ""
    if item.get("price") is not None:
        chg_str = f" ({item['chg']:+.2f}%)" if item.get("chg") is not None else ""
        price_part = f"  <code>{item['price']:.2f}</code><code>{chg_str}</code>"

    lines = [
        f"<b>{item['name']}</b>{price_part}",
        f"<code>{item['bar']}</code> {item['pos_label']} <b>{item['pos']}%</b>",
    ]
    if item.get("pe") is not None:
        pb_str = (
            f"{item['pb']:.2f}(分位{item['pb_pct']}%)"
            if item.get("pb") is not None and item.get("pb_pct") is not None
            else "-"
        )
        div_str = f"{item['div_yield']:.2f}%" if item.get("div_yield") is not None else "-"
        lines.append(
            f"PE <code>{item['pe']:.2f}</code> ｜ PB <code>{pb_str}</code> ｜ 股息 <code>{div_str}</code>"
        )
    lines.append(f"状态：{item['status']}\n")
    return "\n".join(lines)


def generate_valuation_report(today, dj_map=None):
    """生成 A股/港股核心指数估值日报。"""
    if dj_map is None:
        dj_map = fetch_danjuan_index_map()

    all_sina_codes = [s[1] for s in CN_BROAD_SPECS + CN_INDUSTRY_SPECS]
    rt_quotes = fetch_sina_realtime_quotes(all_sina_codes)

    broad_results, broad_items = [], []
    for name, s_code, d_code in CN_BROAD_SPECS:
        item = fetch_single_index(name, s_code, d_code, dj_map, rt_quotes)
        if item:
            broad_items.append(item)
            broad_results.append(_format_valuation_card(item))

    industry_results, industry_items = [], []
    for name, s_code, d_code in CN_INDUSTRY_SPECS:
        item = fetch_single_index(name, s_code, d_code, dj_map, rt_quotes)
        if item:
            industry_items.append(item)
            industry_results.append(_format_valuation_card(item))

    all_items = broad_items + industry_items
    daily_summary = create_valuation_summary(all_items)

    val_dates = sorted({x["val_date"] for x in all_items if x.get("val_date")})
    price_dates = sorted({x["price_date"] for x in all_items if x.get("price_date")})
    val_date_str = val_dates[-1] if val_dates else today.strftime("%m-%d")
    price_date_str = price_dates[-1] if price_dates else today.strftime("%Y-%m-%d")

    session_tag = get_session_tag(today)
    msg = f"<b>📅 A股/港股核心指数估值日报 ({today.strftime('%m/%d')} {session_tag})</b>\n"
    msg += "━━━━━━━━━━━━━━━━━━━━━\n\n"

    if daily_summary:
        msg += daily_summary + "\n━━━━━━━━━━━━━━━━━━━━━\n\n"

    msg += "<b>【宽基指数】</b>\n" + "\n".join(broad_results)
    msg += "\n<b>【重点行业】</b>\n" + "\n".join(industry_results)

    msg += "\n<b>🔗 数据详查</b>\n"
    msg += (
        "👉 <a href='https://danjuanfunds.com/djmodule/value-center'>点击进入【蛋卷】指数估值中心</a>"
        " ｜ <a href='https://mp.weixin.qq.com/s/p0eMEsEuUkl57A2ali-dNg'>【韭圈儿】日报</a>\n"
    )
    msg += (
        f"\n<i>注：点位/涨跌采自新浪实时行情（截至 {price_date_str}）；"
        f"PE/PB分位采自蛋卷近10年历史估值口径（截至 {val_date_str}），"
        f"与全球股指报表标准完全统一（&lt;30%低估 / 30%~70%适中 / &gt;70%高估）。</i>"
    )
    return msg
