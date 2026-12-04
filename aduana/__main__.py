"""CLI: python -m aduana <command>

  ingest            fetch sources, translate titles, queue items
  approve IDS|--all mark review items ready (comma/space separated ids)
  reject IDS        mark items skipped
  build             render the static site and cards into site/
  post              publish eligible items to enabled social platforms
  digest [--force]  send the paid email digest (once per day, morning window)
  notify-failure    tell the owner a workflow failed
  tokens            refresh the Threads token and report expiry
  status            print queue counts
  run               ingest + build + post + digest (local convenience)
"""

from __future__ import annotations

import argparse
import sys

from . import digest, pipeline, site, social
from .config import load_settings
from .social import telegram, threads
from .store import Store


def _ids(values: list[str]) -> list[str]:
    out = []
    for value in values:
        out.extend(v.strip() for v in value.replace(",", " ").split() if v.strip())
    return out


def _actions_url(settings) -> str:
    repo = settings.secrets.get("GITHUB_REPOSITORY")
    server = settings.secrets.get("GITHUB_SERVER_URL") or "https://github.com"
    return f"{server}/{repo}/actions/workflows/daily.yml" if repo else "the GitHub Actions 'daily' workflow"


def _notify(settings, text: str) -> None:
    try:
        if not telegram.notify(settings.secrets, text):
            print("(owner notification skipped: OWNER_TELEGRAM_CHAT_ID not set)")
    except Exception as exc:
        print(f"owner notification failed: {exc}")


def cmd_ingest(settings, store, args) -> int:
    new_items, errors = pipeline.ingest(settings, store)
    retranslated = set(store.state.get("last_retranslated", []))
    review = [i for i in new_items if i["status"] == "review"]
    review += [i for i in store.by_status("review") if i["id"] in retranslated and i not in review]
    print(f"ingest: {len(new_items)} new, {len(review)} waiting for review, {len(errors)} source errors")
    for err in errors:
        print(f"  ! {err}")
    if review:
        lines = [f"{len(review)} item(s) waiting for review / en revisión:"]
        for i in review[:12]:
            lines.append(f"• {i['id']} ({i.get('review_reason')})")
            lines.append(f"  EN: {(i.get('title_en') or '—')[:160]}")
            lines.append(f"  ES: {(i.get('title_es') or '—')[:160]}")
            lines.append(f"  {i['url']}")
        lines.append(f"Approve: run {_actions_url(settings)} with approve_ids (ids or 'all'); reject_ids to skip.")
        _notify(settings, "\n".join(lines))
    if errors:
        _notify(settings, "Source errors during ingest:\n" + "\n".join(errors)[:3500])
    return 0


def cmd_approve(settings, store, args) -> int:
    ids = _ids(args.ids)
    changed = pipeline.approve(store, ids, approve_all=args.all or ids == ["all"])
    print(f"approved: {changed or 'none'}")
    return 0


def cmd_reject(settings, store, args) -> int:
    print(f"skipped: {pipeline.reject(store, _ids(args.ids)) or 'none'}")
    return 0


def cmd_retranslate(settings, store, args) -> int:
    print(f"queued for retranslation: {pipeline.retranslate(store, _ids(args.ids)) or 'none'}")
    return 0


def cmd_unpost(settings, store, args) -> int:
    errors = social.unpost(settings, store, _ids(args.ids))
    if errors:
        _notify(settings, "Unpost errors:\n" + "\n".join(errors)[:3500])
        return 1
    return 0


def cmd_build(settings, store, args) -> int:
    site.build(settings, store)
    return 0


def cmd_post(settings, store, args) -> int:
    errors = social.post_all(settings, store, only=_ids(args.only) if args.only else None)
    if errors:
        _notify(settings, "Social posting errors:\n" + "\n".join(errors)[:3500])
        return 1
    return 0


def cmd_digest(settings, store, args) -> int:
    if args.test_to:
        digest.send_test(settings, store, args.test_to)
        return 0
    digest.send(settings, store, force=args.force)
    return 0


def cmd_notify_failure(settings, store, args) -> int:
    run = settings.secrets.get("GITHUB_RUN_ID")
    repo = settings.secrets.get("GITHUB_REPOSITORY")
    link = f"{settings.secrets.get('GITHUB_SERVER_URL') or 'https://github.com'}/{repo}/actions/runs/{run}" if run and repo else ""
    _notify(settings, f"⚠️ Aduana al Día workflow failed. {args.message or ''}\n{link}".strip())
    return 0


def cmd_tokens(settings, store, args) -> int:
    if threads.enabled(settings.secrets):
        try:
            data = threads.refresh_token(settings.secrets)
            days = int(data.get("expires_in", 0)) // 86400
            new_token = data.get("access_token")
            msg = f"Threads token refreshed; valid ~{days} more days."
            if new_token and new_token != settings.secrets["THREADS_TOKEN"]:
                msg += " Meta returned a NEW token: update the THREADS_TOKEN secret."
            print(msg)
            if "NEW token" in msg or days < 15:
                _notify(settings, msg)
        except Exception as exc:
            _notify(settings, f"Threads token refresh failed: {exc}")
            return 1
    else:
        print("tokens: Threads not configured")
    return 0


def cmd_status(settings, store, args) -> int:
    counts: dict[str, int] = {}
    for item in store.items:
        counts[item.get("status", "?")] = counts.get(item.get("status", "?"), 0) + 1
    print(f"items: {len(store.items)} {counts}")
    print(f"publish_mode: {settings.publish_mode}  dry_run: {settings.dry_run}")
    print(f"platforms enabled: {social.enabled_platforms(settings) or 'none'}")
    for item in store.by_status("review")[:20]:
        print(f"  review {item['id']}: {item.get('review_reason')}")
    return 0


def cmd_run(settings, store, args) -> int:
    cmd_ingest(settings, store, args)
    store.save()
    site.build(settings, store)
    code = cmd_post(settings, store, argparse.Namespace(only=None))
    digest.send(settings, store)
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aduana", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("ingest")
    p = sub.add_parser("approve"); p.add_argument("ids", nargs="*"); p.add_argument("--all", action="store_true")
    p = sub.add_parser("reject"); p.add_argument("ids", nargs="+")
    p = sub.add_parser("retranslate"); p.add_argument("ids", nargs="+")
    p = sub.add_parser("unpost"); p.add_argument("ids", nargs="+")
    sub.add_parser("build")
    p = sub.add_parser("post"); p.add_argument("--only", nargs="*")
    p = sub.add_parser("digest"); p.add_argument("--force", action="store_true"); p.add_argument("--test-to", default="")
    p = sub.add_parser("notify-failure"); p.add_argument("--message", default="")
    sub.add_parser("tokens")
    sub.add_parser("status")
    sub.add_parser("run")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    settings = load_settings()
    store = Store(settings.data_dir)
    handler = {
        "ingest": cmd_ingest, "approve": cmd_approve, "reject": cmd_reject,
        "retranslate": cmd_retranslate, "unpost": cmd_unpost, "build": cmd_build,
        "post": cmd_post, "digest": cmd_digest, "notify-failure": cmd_notify_failure,
        "tokens": cmd_tokens, "status": cmd_status, "run": cmd_run,
    }[args.command]
    try:
        return handler(settings, store, args)
    finally:
        if args.command not in ("build", "status", "notify-failure", "tokens"):
            store.state["last_command"] = args.command
            store.save()


if __name__ == "__main__":
    sys.exit(main())
