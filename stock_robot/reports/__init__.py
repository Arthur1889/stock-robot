"""四大独立财经日报模块导出。"""

from stock_robot.reports.cn_valuation import generate_valuation_report
from stock_robot.reports.global_valuation import generate_global_valuation_report
from stock_robot.reports.macro_news import generate_macro_news_report
from stock_robot.reports.qdii_nasdaq import generate_qdii_report

__all__ = [
    "generate_valuation_report",
    "generate_qdii_report",
    "generate_global_valuation_report",
    "generate_macro_news_report",
]
