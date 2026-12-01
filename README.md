# Stock Robot

自动化股市估值、纳指 100 QDII 场外基金限购与国内外股市政策日报机器人，每个交易日按时向 Telegram 独立推送 4 份报表。

## 目录结构

```text
stock-robot/
├── .github/workflows/daily_run.yml   # GitHub Actions 云端执行工作流
├── reports/                          # 4 份独立日报 + 公共模块
│   ├── common.py                     # 共享配置、交易日判断、行情拉取与 Telegram 推送
│   ├── cn_valuation.py               # 1. A股/港股核心指数估值（蛋卷10年PE/PB + 新浪实时行情）
│   ├── qdii_nasdaq.py                # 2. 纳斯达克 100 QDII 场外基金限购监控（排除 C 类）
│   ├── global_valuation.py           # 3. 全球主要股指 & 纳指100/标普500 估值对比
│   └── macro_news.py                 # 4. 国内外股市政策与宏观风向（附原文 [详情] 链接）
├── main.py                           # 主入口（支持 --only / --dry-run / --force）
├── qdii_cache.json                   # QDII 每日限额快照缓存（Actions 自动更新）
└── requirements.txt                  # Python 依赖
```

## 本地调试

```bash
# 本地预览（不发送 Telegram、不修改 qdii_cache.json）
uv run --with-requirements requirements.txt python3 main.py --dry-run --force

# 单独调试某一份报表：cn / qdii / global / news
uv run --with-requirements requirements.txt python3 main.py --only cn --dry-run --force
```

## 定时触发（`homeserver` -> GitHub Actions）

为避免 GitHub Actions 原生 `schedule` 队列延迟，由 `homeserver` (Ubuntu Server, UTC) `crontab` 在工作日北京时间 **07:45 / 15:15** 调用 `workflow_dispatch` 准时触发：

```cron
45 23 * * 0-4 /home/arthur/scripts/trigger-stock-robot.sh
15 7 * * 1-5 /home/arthur/scripts/trigger-stock-robot.sh
```

触发接口（需在 `homeserver` 保存具备本仓库 Actions 读写权限的 Fine-grained PAT 至 `~/.stock_robot_pat`）：

```bash
curl -fsS -X POST \
  -H "Accept: application/vnd.github+json" \
  -H "Authorization: Bearer $(tr -d '\r\n' < ~/.stock_robot_pat)" \
  https://api.github.com/repos/Arthur1889/stock-robot/actions/workflows/daily_run.yml/dispatches \
  -d '{"ref":"main"}'
```

### GitHub Repository Secrets
- `TG_BOT_TOKEN`：Telegram Bot Token
- `TG_CHAT_ID`：接收推送的 Telegram Chat ID
