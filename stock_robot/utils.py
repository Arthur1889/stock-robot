"""通用时间、交易日判定、字符宽对齐与可视化辅助函数。"""

from datetime import datetime
from chinese_calendar import is_workday

from stock_robot.config import BEIJING_TZ


def get_beijing_time():
    """获取当前北京时间 (UTC+8)。"""
    return datetime.now(BEIJING_TZ)


def get_session_tag(dt):
    """根据北京时间小时数返回时段标签（早报 / 收盘）。"""
    return "早报" if dt.hour < 12 else "收盘"


def is_trading_day(dt):
    """
    精确判断是否为 A 股与国内公募基金交易日：
    1. 周末 (周六、周日) 股市一律不开市 (即使因法定节假日调休补班，股市也坚决休市)；
    2. 法定节假日 (春节、国庆、五一、中秋、端午、清明、元旦) 股市一律休市。
    """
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
