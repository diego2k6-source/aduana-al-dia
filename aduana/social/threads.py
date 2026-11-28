"""Threads API: create a container, then publish. 500-character limit.

Long-lived Threads tokens last 60 days; the weekly `tokens` command refreshes it and
warns the owner (see README, "Token upkeep").
"""

from __future__ import annotations

import time

from .. import http
from ..compose import social_text

NEEDS_IMAGE = False
API = "https://graph.threads.net/v1.0"


def enabled(secrets: dict) -> bool:
    return bool(secrets.get("THREADS_USER_ID") and secrets.get("THREADS_TOKEN"))


def post(ctx) -> str:
    s = ctx.secrets
    text = social_text(ctx.item, ctx.brand, ctx.page_url, limit=500, with_tags=False)
    if ctx.dry_run:
        print(f"--- threads ({len(text)} chars) image={ctx.card_url}\n{text}\n")
        return "dry-run"
    payload = {"text": text, "access_token": s["THREADS_TOKEN"]}
    if ctx.card_url and ctx.card_path:
        payload.update({"media_type": "IMAGE", "image_url": ctx.card_url})
    else:
        payload["media_type"] = "TEXT"
    container = http.post_form(f"{API}/{s['THREADS_USER_ID']}/threads", payload)["id"]
    time.sleep(5)  # Meta recommends a short wait before publishing media containers
    data = http.post_form(f"{API}/{s['THREADS_USER_ID']}/threads_publish", {
        "creation_id": container, "access_token": s["THREADS_TOKEN"],
    })
    return data.get("id", "")


def refresh_token(secrets: dict) -> dict:
    """Extends a long-lived token's 60-day life. Returns the API response."""
    return http.get_json(
        "https://graph.threads.net/refresh_access_token",
        params={"grant_type": "th_refresh_token", "access_token": secrets["THREADS_TOKEN"]},
    )
