"""Telegram Bot API: free channel posting. The bot must be an admin of the channel."""

from __future__ import annotations

import json
import uuid

from .. import http
from ..compose import telegram_html

NEEDS_IMAGE = False
API = "https://api.telegram.org/bot{token}/{method}"


def enabled(secrets: dict) -> bool:
    return bool(secrets.get("TELEGRAM_BOT_TOKEN") and secrets.get("TELEGRAM_CHANNEL_ID"))


def _call(token: str, method: str, payload: dict) -> dict:
    data = http.post_json(API.format(token=token, method=method), payload)
    if not data.get("ok"):
        raise RuntimeError(f"telegram {method}: {data.get('description')}")
    return data["result"]


def _send_photo(token: str, chat_id: str, photo_path, caption: str) -> dict:
    boundary = uuid.uuid4().hex
    fields = {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}
    body = b""
    for key, value in fields.items():
        body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode("utf-8")
    body += (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"card.jpg\"\r\n"
        "Content-Type: image/jpeg\r\n\r\n"
    ).encode("utf-8") + photo_path.read_bytes() + f"\r\n--{boundary}--\r\n".encode("utf-8")
    _, raw, _ = http.request(
        "POST", API.format(token=token, method="sendPhoto"), data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, timeout=60,
    )
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"telegram sendPhoto: {data.get('description')}")
    return data["result"]


def post(ctx) -> str:
    token, chat = ctx.secrets["TELEGRAM_BOT_TOKEN"], ctx.secrets["TELEGRAM_CHANNEL_ID"]
    if ctx.card_path:
        caption = telegram_html(ctx.item, ctx.brand, ctx.official_url, limit=1024)
        if ctx.dry_run:
            print(f"--- telegram sendPhoto ({len(caption)} chars)\n{caption}\n")
            return "dry-run"
        return str(_send_photo(token, chat, ctx.card_path, caption)["message_id"])
    text = telegram_html(ctx.item, ctx.brand, ctx.official_url, limit=4096)
    if ctx.dry_run:
        print(f"--- telegram sendMessage ({len(text)} chars)\n{text}\n")
        return "dry-run"
    result = _call(token, "sendMessage", {
        "chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True,
    })
    return str(result["message_id"])


def notify(secrets: dict, text: str) -> bool:
    """Plain message to the owner's private chat (review queue, failures)."""
    token, chat = secrets.get("TELEGRAM_BOT_TOKEN"), secrets.get("OWNER_TELEGRAM_CHAT_ID")
    if not (token and chat):
        return False
    _call(token, "sendMessage", {"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True})
    return True


def delete(secrets: dict, message_id: str) -> None:
    """Delete one of the bot's own channel posts (Telegram allows this within 48 hours)."""
    _call(secrets["TELEGRAM_BOT_TOKEN"], "deleteMessage",
          {"chat_id": secrets["TELEGRAM_CHANNEL_ID"], "message_id": int(message_id)})
