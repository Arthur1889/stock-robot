"""核心工具与格式化逻辑的离线单元测试 (不依赖外网)。"""

from datetime import date
import unittest

from stock_robot.notifier import split_telegram_html
from stock_robot.reports.macro_news import (
    clean_news_text,
    dedup_append,
    format_news_bullet,
)
from stock_robot.reports.qdii_nasdaq import (
    clean_fund_name,
    format_limit_cell,
    is_c_class,
)
from stock_robot.utils import (
    create_bar,
    display_width,
    get_valuation_status,
    is_trading_day,
    pad_to,
)


class TestStockRobotCore(unittest.TestCase):
    def test_is_trading_day(self):
        self.assertTrue(is_trading_day(date(2026, 11, 30)))   # 正常周一
        self.assertFalse(is_trading_day(date(2026, 11, 28)))  # 正常周六
        self.assertFalse(is_trading_day(date(2026, 10, 1)))   # 国庆法定假日
        self.assertFalse(is_trading_day(date(2026, 10, 10)))  # 调休补班周六（股市不开市）

    def test_valuation_helpers(self):
        self.assertEqual(create_bar(30), "🟩🟩🟩⬜⬜⬜⬜⬜⬜⬜")
        self.assertIn("低估", get_valuation_status(25.0))
        self.assertIn("适中", get_valuation_status(50.0))
        self.assertIn("高估", get_valuation_status(75.0))

    def test_width_and_padding(self):
        self.assertEqual(display_width("大成纳指100A"), 12)
        self.assertEqual(display_width(pad_to("大成纳指100A", 14)), 14)
        self.assertEqual(display_width(format_limit_cell("限额10元/天")), 7)
        self.assertEqual(display_width(format_limit_cell("限额100元/天")), 7)
        self.assertEqual(display_width(format_limit_cell("暂停申购")), 7)

    def test_qdii_name_and_filter(self):
        self.assertTrue(is_c_class("广发纳斯达克100ETF联接(QDII)C"))
        self.assertFalse(is_c_class("大成纳斯达克100ETF联接(QDII)A"))
        self.assertEqual(
            clean_fund_name("华泰柏瑞纳斯达克100ETF发起式联接(QDII)I"),
            "华泰纳指100I",
        )
        self.assertEqual(clean_fund_name("国泰纳斯达克100指数"), "国泰纳指100A")

    def test_split_telegram_html_preserves_pre_tags(self):
        body = "<b>Title</b>\n<pre>\n" + ("000834 大成纳指100A    10元   100元  1.00%\n" * 100) + "</pre>\n<i>end</i>"
        chunks = split_telegram_html(body, max_len=1500)
        self.assertGreaterEqual(len(chunks), 3)
        for chunk in chunks:
            self.assertEqual(chunk.count("<pre>"), chunk.count("</pre>"))
            self.assertEqual(chunk.count("<i>"), chunk.count("</i>"))

    def test_news_dedup_and_link_formatting(self):
        self.assertEqual(clean_news_text("【快讯】财联社11月30日电，测试标题内容"), "测试标题内容")
        bucket, seen = [], []
        dedup_append(bucket, ("第二次中加经济财金战略对话联合成果发布", "https://example.com/1"), seen, 5)
        dedup_append(bucket, ("财政部公布第二次中加经济财金战略对话联合成果文件", "https://example.com/2"), seen, 5)
        self.assertEqual(len(bucket), 1)
        rendered = format_news_bullet(("美联储议息会议 & 利率展望", "https://example.com/a?x=1&y=2"))
        self.assertIn("&amp;", rendered)
        self.assertIn("[详情]</a>", rendered)


if __name__ == "__main__":
    unittest.main()
