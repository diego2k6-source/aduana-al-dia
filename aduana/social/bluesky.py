"""Bluesky (AT Protocol): app-password session, optional image blob, link facet."""

from __future__ import annotations

import json

from .. import http
from ..compose import bluesky_text, title_with_note
from ..dates import utc_now_iso

NEEDS_IMAGE = False
PDS = "https://bsky.social/xrpc"


def enabled(secrets: dict) -> bool:
    return bool(secrets.get("BSKY_HANDLE") and secrets.get("BSKY_APP_PASSWORD"))


def build_record(item: dict, link: str, blob: dict | None) -> dict:
    text, facet = bluesky_text(item, link)
    record = {
        "$type": "app.bsky.feed.post",
        "text": text,
        "createdAt": utc_now_iso().replace("+00:00", "Z"),
        "langs": ["en", "es"],
    }
    if facet:
        record["facets"] = [facet]
    if blob:
        record["embed"] = {
            "$type": "app.bsky.embed.images",
            "images": [{"alt": title_with_note(item, "en", 300), "image": blob,
                        "aspectRatio": {"width": 1080, "height": 1350}}],
        }
    return record


def post(ctx) -> str:
    s = ctx.secrets
    if ctx.dry_run:
        record = build_record(ctx.item, ctx.page_url, {"$type": "blob", "dry": True} if ctx.card_path else None)
        print(f"--- bluesky ({len(record['text'])} chars)\n{record['text']}\n")
        return "dry-run"
    session = http.post_json(f"{PDS}/com.atproto.server.createSession", {
        "identifier": s["BSKY_HANDLE"], "password": s["BSKY_APP_PASSWORD"],
    })
    auth = {"Authorization": f"Bearer {session['accessJwt']}"}
    blob = None
    if ctx.card_path and ctx.card_path.stat().st_size < 950_000:
        _, raw, _ = http.request(
            "POST", f"{PDS}/com.atproto.repo.uploadBlob", data=ctx.card_path.read_bytes(),
            headers={**auth, "Content-Type": "image/jpeg"}, timeout=60,
        )
        blob = json.loads(raw)["blob"]
    record = build_record(ctx.item, ctx.page_url, blob)
    data = http.post_json(f"{PDS}/com.atproto.repo.createRecord", {
        "repo": session["did"], "collection": "app.bsky.feed.post", "record": record,
    }, headers=auth)
    return data.get("uri", "")


def delete(secrets: dict, uri: str) -> None:
    """Delete a post by its at:// URI (at://did/app.bsky.feed.post/rkey)."""
    session = http.post_json(f"{PDS}/com.atproto.server.createSession", {
        "identifier": secrets["BSKY_HANDLE"], "password": secrets["BSKY_APP_PASSWORD"],
    })
    rkey = uri.rsplit("/", 1)[-1]
    http.post_json(f"{PDS}/com.atproto.repo.deleteRecord", {
        "repo": session["did"], "collection": "app.bsky.feed.post", "rkey": rkey,
    }, headers={"Authorization": f"Bearer {session['accessJwt']}"})
