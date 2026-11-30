"""Telegram 消息推送与 HTML 标签感知安全分片模块。"""

import re
import time

import requests

from stock_robot.config import TG_BOT_TOKEN, TG_CHAT_ID


def split_telegram_html(text, max_len=3800):
    """HTML 标签感知的安全分片器：防止长消息切分截断 <pre>/<i>/<b> 导致 Telegram 报 400。"""
    if len(text) <= max_len:
        return [text]

    tag_re = re.compile(r"<(/?)(pre|i|b|code|blockquote)\b[^>]*>", re.IGNORECASE)
    chunks = []
    current_chunk = ""
    open_tags = []

    for line in text.splitlines(keepends=True):
        close_overhead = sum(len(t) + 3 for t in open_tags)
        is_closing_only = line.strip().startswith("</")
        if (
            current_chunk
            and not is_closing_only
            and (len(current_chunk) + len(line) + close_overhead > max_len)
        ):
            closing_str = "".join(f"</{t}>" for t in reversed(open_tags))
            chunks.append(current_chunk + closing_str)
            reopen_str = "".join(
                f"<{t}>\n" if t == "pre" else f"<{t}>" for t in open_tags
            )
            current_chunk = reopen_str + line
        else:
            current_chunk += line

        for m in tag_re.finditer(line):
            is_close, tag = bool(m.group(1)), m.group(2).lower()
            if not is_close:
                open_tags.append(tag)
            else:
                for idx in range(len(open_tags) - 1, -1, -1):
                    if open_tags[idx] == tag:
                        open_tags.pop(idx)
                        break

    if current_chunk.strip():
        closing_str = "".join(f"</{t}>" for t in reversed(open_tags))
        chunks.append(current_chunk + closing_str)
    return chunks


def send_telegram_message(text, bot_token=None, chat_id=None):
    """发送消息到 Telegram，超长消息自动做 HTML 安全切分避免 400 错误。"""
    token = bot_token if bot_token is not None else TG_BOT_TOKEN
    target = chat_id if chat_id is not None else TG_CHAT_ID
    if not token or not target or not text:
        print("未配置 TG_BOT_TOKEN 或 TG_CHAT_ID，跳过推送。")
        return

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    chunks = split_telegram_html(text, max_len=3800)

    for i, chunk in enumerate(chunks, 1):
        try:
            res = requests.post(
                url,
                json={
                    "chat_id": target,
                    "text": chunk,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
                timeout=15,
            )
            if res.ok:
                print(f"Telegram 消息发送成功 (分片 {i}/{len(chunks)})")
            else:
                print(f"Telegram 发送响应失败: {res.status_code} - {res.text}")
        except Exception as e:
            print(f"Telegram 请求异常: {e}")
        time.sleep(0.5)
