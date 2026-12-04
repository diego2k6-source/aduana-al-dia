"""Social auto-poster. Each platform is enabled only when its secrets are present.

Free, automatable at $0: Telegram channel, Facebook Page, Instagram (professional),
Threads, Bluesky. Not automatable for free (left out on purpose): TikTok (unaudited
apps post private-only), X (pay-per-post), Pinterest (trial pins are sandbox-only),
WhatsApp broadcasts (charged per message since Oct 1, 2026).
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from ..compose import card_url, item_page_url, slug
from ..config import Settings
from ..dates import parse_iso, today_local, utc_now_iso
from ..store import Store
from . import bluesky, facebook, instagram, telegram, threads

PLATFORMS = {
    "telegram": telegram,
    "facebook": facebook,
    "instagram": instagram,
    "threads": threads,
    "bluesky": bluesky,
}


class Context:
    def __init__(self, settings: Settings, item: dict):
        self.settings = settings
        self.secrets = settings.secrets
        self.brand = settings.brand
        self.item = item
        self.dry_run = settings.dry_run
        self.page_url = item_page_url(item, settings.site_url)
        self.official_url = item["url"]
        self.card_url = card_url(item, settings.site_url)
        path = settings.site_dir / "cards" / f"{slug(item['id'])}.jpg"
        self.card_path: Path | None = path if path.exists() else None


def enabled_platforms(settings: Settings, only: list[str] | None = None) -> list[str]:
    names = [n for n, mod in PLATFORMS.items() if mod.enabled(settings.secrets)]
    return [n for n in names if not only or n in only]


def eligible(store: Store, settings: Settings) -> list[dict]:
    max_age = int(settings.raw.get("post_max_age_days", 5))
    cutoff = today_local() - timedelta(days=max_age)
    items = []
    for item in store.by_status("ready"):
        published = parse_iso(item.get("published"))
        if published and published < cutoff:
            continue
        items.append(item)
    items.sort(key=lambda i: (i.get("published") or "", i.get("ingested_at") or ""))
    return items


def post_all(settings: Settings, store: Store, only: list[str] | None = None, log=print) -> list[str]:
    """Post eligible items to each enabled platform. Returns a list of error strings."""
    platforms = enabled_platforms(settings, only)
    if not platforms:
        log("social: no platforms configured (set secrets to enable)")
        return []
    cap = int(settings.raw.get("max_posts_per_run", 4))
    errors: list[str] = []
    for name in platforms:
        module = PLATFORMS[name]
        todo = [i for i in eligible(store, settings) if name not in i.setdefault("posted", {})][:cap]
        for item in todo:
            ctx = Context(settings, item)
            if module.NEEDS_IMAGE and not (ctx.card_url and ctx.card_path):
                log(f"social[{name}] skip {item['id']}: needs a public card image (set SITE_URL, install Pillow)")
                continue
            try:
                post_id = module.post(ctx)
            except Exception as exc:
                errors.append(f"{name} {item['id']}: {exc}")
                log(f"social[{name}] FAILED {item['id']}: {str(exc)[:200]}")
                continue
            if not settings.dry_run:
                item["posted"][name] = {"at": utc_now_iso(), "id": str(post_id)}
            log(f"social[{name}] {'(dry run) ' if settings.dry_run else ''}posted {item['id']} -> {post_id}")
    return errors


def unpost(settings: Settings, store: Store, ids: list[str], log=print) -> list[str]:
    """Delete the bot's posts for these items where the platform allows it, and mark
    the items skipped so the site and digest drop them. Returns error strings."""
    errors = []
    for item_id in ids:
        item = store.get(item_id)
        if not item:
            errors.append(f"{item_id}: not found")
            continue
        for name, info in list((item.get("posted") or {}).items()):
            module = PLATFORMS.get(name)
            if not module or not hasattr(module, "delete") or not module.enabled(settings.secrets):
                log(f"unpost[{name}] {item_id}: no automatic delete; remove it by hand")
                continue
            try:
                if not settings.dry_run:
                    module.delete(settings.secrets, info["id"])
                info["deleted_at"] = utc_now_iso()
                log(f"unpost[{name}] deleted {item_id}")
            except Exception as exc:
                errors.append(f"{name} {item_id}: {exc}")
                log(f"unpost[{name}] FAILED {item_id}: {str(exc)[:200]}")
        item["status"] = "skipped"
        item["review_reason"] = "removed by owner (off-topic)"
    return errors
