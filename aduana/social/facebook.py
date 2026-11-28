"""Facebook Page posting via the Graph API with a long-lived Page access token.

Posting to a Page you manage needs only standard access (no App Review) per Meta's
permissions docs. Token goes in the POST body, never the URL.
"""

from __future__ import annotations

from .. import http
from ..compose import social_text

NEEDS_IMAGE = False


def enabled(secrets: dict) -> bool:
    return bool(secrets.get("FB_PAGE_ID") and secrets.get("FB_PAGE_TOKEN"))


def graph(secrets: dict) -> str:
    return f"https://graph.facebook.com/{secrets.get('GRAPH_API_VERSION') or 'v23.0'}"


def post(ctx) -> str:
    s = ctx.secrets
    message = social_text(ctx.item, ctx.brand, ctx.official_url, limit=5000)
    if ctx.dry_run:
        print(f"--- facebook ({'photo' if ctx.card_url else 'feed'})\n{message}\n")
        return "dry-run"
    if ctx.card_url:
        data = http.post_form(f"{graph(s)}/{s['FB_PAGE_ID']}/photos", {
            "url": ctx.card_url, "message": message, "access_token": s["FB_PAGE_TOKEN"],
        })
        return data.get("post_id") or data.get("id", "")
    data = http.post_form(f"{graph(s)}/{s['FB_PAGE_ID']}/feed", {
        "message": message, "link": ctx.page_url, "access_token": s["FB_PAGE_TOKEN"],
    })
    return data.get("id", "")
