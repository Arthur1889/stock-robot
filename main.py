"""stock-robot 主入口：按交易日依次生成并独立推送 4 份股市与财经日报。"""

import argparse
import os

from reports.cn_valuation import generate_valuation_report
from reports.common import (
    QDII_CACHE_FILE,
    fetch_danjuan_index_map,
    get_beijing_time,
    is_trading_day,
    send_telegram_message,
)
from reports.global_valuation import generate_global_valuation_report
from reports.macro_news import generate_macro_news_report
from reports.qdii_nasdaq import generate_qdii_report


def parse_args():
    parser = argparse.ArgumentParser(description="Stock Robot 每日行情估值与要闻推送")
    parser.add_argument(
        "--only",
        choices=["cn", "qdii", "global", "news"],
        help="仅运行指定模块 (cn=A/港股估值, qdii=纳指QDII, global=全球股指, news=股市政策要闻)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="本地预览模式：仅打印输出，不发送 Telegram 且不覆盖缓存文件",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="忽略交易日检查，强制执行 (等效于环境变量 FORCE_RUN=true)",
    )
    return parser.parse_args()


def _deliver(title, message, dry_run=False):
    if dry_run:
        print(f"\n--- [DRY-RUN 预览] {title} (长度: {len(message)}) ---")
        print(message)
        return
    print(f"正在推送{title}至 Telegram...")
    send_telegram_message(message)


def main():
    args = parse_args()
    today = get_beijing_time()
    force_run = args.force or os.environ.get("FORCE_RUN", "").lower() in [
        "true",
        "1",
        "yes",
    ]
    if not force_run and not is_trading_day(today):
        print(f"今日 {today.strftime('%Y-%m-%d')} 为非交易日，脚本退出。")
        return

    targets = [args.only] if args.only else ["cn", "qdii", "global", "news"]

    # 共享一次蛋卷全市场 PE/PB 估值拉取，供报表 1 和报表 3 复用
    dj_map = None
    if "cn" in targets or "global" in targets:
        dj_map = fetch_danjuan_index_map()

    if "cn" in targets:
        print("=== 开始生成 A股/港股核心指数估值日报 ===")
        try:
            msg = generate_valuation_report(today, dj_map=dj_map)
            _deliver("A股/港股核心指数估值日报", msg, dry_run=args.dry_run)
        except Exception as e:
            print(f"生成或发送 A股/港股核心指数估值日报失败: {e}")

    if "qdii" in targets:
        print("\n=== 开始生成纳斯达克100 QDII 场外基金日报 ===")
        try:
            msg = generate_qdii_report(
                today,
                cache_file=QDII_CACHE_FILE,
                save_cache=not args.dry_run,
            )
            _deliver("纳斯达克100 QDII 日报", msg, dry_run=args.dry_run)
        except Exception as e:
            print(f"生成或发送纳斯达克100 QDII 日报失败: {e}")

    if "global" in targets:
        print("\n=== 开始生成全球主要股指 & 纳指100/标普500 估值日报 ===")
        try:
            msg = generate_global_valuation_report(today, dj_map=dj_map)
            _deliver("全球主要股指估值日报", msg, dry_run=args.dry_run)
        except Exception as e:
            print(f"生成或发送全球主要股指估值日报失败: {e}")

    if "news" in targets:
        print("\n=== 开始生成国内外股市政策与宏观风向日报 ===")
        try:
            msg = generate_macro_news_report(today)
            _deliver("国内外股市政策与宏观风向日报", msg, dry_run=args.dry_run)
        except Exception as e:
            print(f"生成或发送国内外股市政策与宏观风向日报失败: {e}")

    print("=== 所有任务执行完毕 ===")


if __name__ == "__main__":
    main()
