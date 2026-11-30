# Stock Robot

自动化股市估值、纳指 100 QDII 场外基金限购与国内外股市政策日报机器人，每个交易日按时向 Telegram 依次独立推送 4 份精选报表。

## 功能概览（4 条独立推送）

1. **A股/港股核心指数估值日报** (`stock_robot/reports/cn_valuation.py`)
   - 覆盖宽基（沪深300、创业板指、中证500、中证1000）与核心行业（中证白酒、全指信息、科创50、恒生科技）。
   - 采用**蛋卷近 10 年真实 PE/PB 分位 + 股息率**，结合**新浪实时行情**消除 15:15 收盘日线延迟。
2. **纳斯达克 100 QDII 场外基金监控日报** (`stock_robot/reports/qdii_nasdaq.py`)
   - 全量监控全市场非 C 类人民币纳指 100 场外基金（A/I/D/E/F 类），自动对比前一日限额变化。
   - 并发解析基金公告 PDF 识别直销/代销限额与综合运营费率，提供手机端定宽速览表、明细卡片及官方 `[公告PDF]` 链接。
3. **全球主要股指 & 美股核心估值日报** (`stock_robot/reports/global_valuation.py`)
   - 汇总美/欧/亚太 12 个核心股指涨跌幅、PE 与历史分位，重点展示 **纳指 100 vs 标普 500** 深度对比表（PE/PB 10 年分位、30/50/70 参考线、ROE、股息率、PEG、盈利收益率与 10 年期美债 ERP）。
4. **国内外股市政策与宏观风向日报** (`stock_robot/reports/macro_news.py`)
   - 聚焦直接左右股市走向的海外央行利率/贸易政策、国内金融监管/货币财政政策及市场资金面风向，自动跨源去重降噪，每条附带可点击的 `[详情]` 原文超链接。

## 目录结构

```text
stock-robot/
├── .github/workflows/daily_run.yml        # GitHub Actions 云端执行工作流
├── stock_robot/                           # 核心业务包
│   ├── config.py                          # 全局配置、指数清单与政策过滤规则
│   ├── utils.py                           # 北京时间、精确交易日判定、等宽对齐工具
│   ├── data_sources.py                    # 蛋卷/新浪/Yahoo 公共行情与估值拉取
│   ├── notifier.py                        # Telegram 推送与 HTML 安全分片器
│   └── reports/                           # 4 大独立报表模块
│       ├── cn_valuation.py                # 报表 1：A股/港股核心指数估值
│       ├── qdii_nasdaq.py                 # 报表 2：纳指 100 QDII 限购监控
│       ├── global_valuation.py            # 报表 3：全球股指 & 纳指/标普估值表
│       └── macro_news.py                  # 报表 4：国内外股市政策与宏观风向
├── data/
│   └── qdii_cache.json                    # QDII 每日限额缓存快照（自动更新）
├── deploy/                                # 外部准时触发器部署归档
│   ├── homeserver/trigger-stock-robot.sh  # 家里 Ubuntu Server crontab 触发脚本模板
│   └── cloudflare-worker/                 # Cloudflare Workers Cron 备选触发器
├── tests/
│   └── test_utils.py                      # 核心工具离线单元测试
├── main.py                                # 统一入口（支持 --only / --dry-run / --force）
└── requirements.txt                       # Python 依赖清单
```

## 本地调试与测试

```bash
# 运行离线单元测试
uv run --with-requirements requirements.txt python3 -m unittest discover -s tests -v

# 仅本地预览单条报表（不推送 Telegram、不修改缓存）
uv run --with-requirements requirements.txt python3 main.py --only cn --dry-run --force
uv run --with-requirements requirements.txt python3 main.py --only qdii --dry-run --force
uv run --with-requirements requirements.txt python3 main.py --only global --dry-run --force
uv run --with-requirements requirements.txt python3 main.py --only news --dry-run --force
```

## 定时触发部署

为绕开 GitHub Actions 原生 `schedule` 排队延迟，本项目采用 **`homeserver` (Ubuntu Server) `crontab` 准时调用 GitHub `workflow_dispatch` API**（工作日北京时间 **07:45** 与 **15:15** 秒级触发），GitHub Actions 仅负责云端拉数推送与更新 `data/qdii_cache.json`。详见 [`deploy/homeserver/trigger-stock-robot.sh`](deploy/homeserver/trigger-stock-robot.sh)。

### 所需 GitHub Repository Secrets
- `TG_BOT_TOKEN`：Telegram Bot Token
- `TG_CHAT_ID`：接收推送的 Telegram Chat ID
