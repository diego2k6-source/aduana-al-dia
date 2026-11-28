"""Instagram Content Publishing (professional account linked to the Facebook Page).

Two steps: create a media container from a public JPEG URL, then publish it.
Captions can't hold clickable links, so the caption points to the site page.
"""

from __future__ import annotations

import time

from .. import http
from ..compose import social_text
from .facebook import graph

NEEDS_IMAGE = True


def enabled(secrets: dict) -> bool:
    return bool(secrets.get("IG_USER_ID") and secrets.get("FB_PAGE_TOKEN"))


def post(ctx) -> str:
    s = ctx.secrets
    caption = social_text(ctx.item, ctx.brand, ctx.page_url, limit=2200, link_label="Link:")
    if ctx.dry_run:
        print(f"--- instagram image={ctx.card_url}\n{caption}\n")
        return "dry-run"
    base = f"{graph(s)}/{s['IG_USER_ID']}"
    container = http.post_form(f"{base}/media", {
        "image_url": ctx.card_url, "caption": caption, "access_token": s["FB_PAGE_TOKEN"],
    })["id"]
    for _ in range(10):
        status = http.get_json(
            f"{graph(s)}/{container}", params={"fields": "status_code", "access_token": s["FB_PAGE_TOKEN"]}
        ).get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"instagram container {status}")
        time.sleep(3)
    data = http.post_form(f"{base}/media_publish", {"creation_id": container, "access_token": s["FB_PAGE_TOKEN"]})
    return data.get("id", "")
