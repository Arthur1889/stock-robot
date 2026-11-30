#!/usr/bin/env bash
# 家里 Ubuntu Server (homeserver) 定时触发 GitHub Actions 工作流脚本模板
#
# 使用方法：
#   1. 将具有 Arthur1889/stock-robot 仓库 Actions 读写权限的 Fine-grained PAT 写入：
#      umask 077 && cat > ~/.stock_robot_pat
#   2. 赋予执行权限：chmod 700 ~/scripts/trigger-stock-robot.sh
#   3. 配置 UTC crontab（对应北京时间周一至周五 07:45 与 15:15）：
#      45 23 * * 0-4 /home/arthur/scripts/trigger-stock-robot.sh
#      15 7 * * 1-5 /home/arthur/scripts/trigger-stock-robot.sh

set -euo pipefail

PAT_FILE="${HOME}/.stock_robot_pat"
LOG_FILE="${HOME}/scripts/stock-robot-trigger.log"
URL="https://api.github.com/repos/Arthur1889/stock-robot/actions/workflows/daily_run.yml/dispatches"

if [ ! -r "$PAT_FILE" ]; then
  echo "$(date -u +"%Y-%m-%dT%H:%M:%SZ") ERROR: missing $PAT_FILE" >> "$LOG_FILE"
  exit 1
fi

TOKEN="$(tr -d '\r\n' < "$PAT_FILE")"
HTTP_CODE="$(curl -sS -o /tmp/stock_robot_resp.txt -w "%{http_code}" -X POST "$URL" \
  -H "Accept: application/vnd.github+json" \
  -H "Authorization: Bearer $TOKEN" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  -H "User-Agent: homeserver-stock-robot-cron" \
  -d '{"ref":"main"}')"

if [ "$HTTP_CODE" = "204" ]; then
  echo "$(date -u +"%Y-%m-%dT%H:%M:%SZ") OK: workflow_dispatch triggered (HTTP 204)" >> "$LOG_FILE"
else
  BODY="$(tr -d '\r\n' < /tmp/stock_robot_resp.txt | head -c 300)"
  echo "$(date -u +"%Y-%m-%dT%H:%M:%SZ") FAIL: HTTP $HTTP_CODE - $BODY" >> "$LOG_FILE"
  exit 1
fi
