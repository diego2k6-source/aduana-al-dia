"""Paid daily email digest via Brevo (free: 300 emails/day).

Subscribers come from the Cloudflare Worker (D1), never from this repo. The Worker
returns each subscriber's language and a signed unsubscribe URL.
"""

from __future__ import annotations

from html import escape

from . import http
from .compose import LABELS, fact_lines, title
from .config import Settings
from .dates import fmt, now_local, today_local, utc_now_iso
from .store import Store

DAILY_SEND_CAP = 280  # stay under Brevo's free 300/day


def pending_items(store: Store) -> list[dict]:
    since = store.state.get("last_digest_at", "")
    items = [i for i in store.by_status("ready") if (i.get("ingested_at") or "") > since]
    items.sort(key=lambda i: (i.get("published") or ""), reverse=True)
    return items


def fetch_subscribers(settings: Settings) -> list[dict]:
    s = settings.secrets
    data = http.get_json(
        f"{s['WORKER_URL'].rstrip('/')}/internal/subscribers",
        headers={"Authorization": f"Bearer {s['INTERNAL_API_TOKEN']}"},
    )
    return data.get("subscribers", [])


def _section(item: dict, lang: str, settings: Settings) -> tuple[str, str]:
    text, fallback = title(item, lang)
    note = f" {LABELS[lang]['fallback']}" if fallback else ""
    facts = fact_lines(item, lang)
    # Link only to the official source: links to shared hosting domains (*.workers.dev)
    # are a strong spam signal, and the official record is what readers need anyway.
    link = item["url"]
    html = (
        f'<tr><td style="padding:14px 0;border-bottom:1px solid #e3e7ee">'
        f'<div style="font-weight:700;font-size:16px;color:#0e1e36">{escape(text)}'
        f'<span style="color:#5b6778;font-weight:400;font-size:13px">{escape(note)}</span></div>'
        f'<div style="font-size:14px;color:#1d2430;margin-top:4px">{"<br>".join(escape(f) for f in facts)}</div>'
        f'<div style="font-size:13px;margin-top:6px"><a href="{escape(link)}">{LABELS[lang]["source"]}</a>'
        "</div></td></tr>"
    )
    plain = f"- {text}{note}\n  " + "\n  ".join(facts) + f"\n  {link}\n"
    return html, plain


def render(items: list[dict], lang_pref: str, settings: Settings, unsubscribe_url: str) -> tuple[str, str, str]:
    brand = settings.brand
    langs = ["en", "es"] if lang_pref == "both" else [lang_pref]
    date_label = " / ".join(fmt(today_local(), lang) for lang in langs)
    subject = f"{brand['name']} · {date_label} · {len(items)} " + (
        "cambios" if langs == ["es"] else "changes" if langs == ["en"] else "changes / cambios"
    )
    rows_html, plain = [], []
    for lang in langs:
        heading = "Cambios de hoy" if lang == "es" else "Today's changes"
        rows_html.append(f'<tr><td style="padding-top:18px;font-size:13px;letter-spacing:1px;color:#b07a12;font-weight:700">{heading.upper()}</td></tr>')
        plain.append(heading.upper())
        for item in items:
            h, p = _section(item, lang, settings)
            rows_html.append(h)
            plain.append(p)
    disclaimer = " ".join(brand[f"disclaimer_{lang}"] for lang in langs)
    address = settings.secrets.get("BUSINESS_POSTAL_ADDRESS", "")
    portal = settings.secrets.get("CUSTOMER_PORTAL_URL", "")
    footer_links = f'<a href="{escape(unsubscribe_url)}">Unsubscribe / Cancelar correos</a>'
    if portal:
        footer_links += f' · <a href="{escape(portal)}">Manage billing / Administrar pago</a>'
    html = (
        '<!DOCTYPE html><html><body style="margin:0;background:#f7f8fb;font-family:Segoe UI,Arial,sans-serif">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">'
        '<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="background:#fff;padding:24px;max-width:600px">'
        f'<tr><td style="font-size:22px;font-weight:800;color:#0e1e36">{escape(brand["name"])}</td></tr>'
        + "".join(rows_html)
        + f'<tr><td style="padding-top:20px;font-size:12px;color:#5b6778">{escape(disclaimer)}<br>{escape(address)}<br>{footer_links}</td></tr>'
        "</table></td></tr></table></body></html>"
    )
    text = "\n".join(plain) + f"\n\n{disclaimer}\n{address}\nUnsubscribe: {unsubscribe_url}\n"
    return subject, html, text


def message_payload(settings: Settings, sub: dict, subject: str, html: str, text: str) -> dict:
    """Brevo transactional payload with the headers Gmail/Yahoo expect from bulk senders."""
    s = settings.secrets
    payload = {
        "sender": {"email": s["DIGEST_FROM_EMAIL"], "name": s.get("DIGEST_FROM_NAME") or settings.brand["name"]},
        "to": [{"email": sub["email"]}],
        "subject": subject,
        "htmlContent": html,
        "textContent": text,
        "headers": {
            "List-Unsubscribe": f"<{sub['unsubscribe_url']}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",  # RFC 8058 one-click
        },
    }
    if s.get("DIGEST_REPLY_TO"):
        payload["replyTo"] = {"email": s["DIGEST_REPLY_TO"], "name": payload["sender"]["name"]}
    return payload


def send_test(settings: Settings, store: Store, to_email: str, log=print) -> int:
    """Send the latest digest to one address (e.g. a mail-tester.com inbox). Touches no state."""
    s = settings.secrets
    items = sorted(store.by_status("ready"), key=lambda i: i.get("published") or "", reverse=True)[:5]
    if not items:
        log("digest test: no published items to send")
        return 0
    unsub = f"{s['WORKER_URL'].rstrip('/')}/unsubscribe"
    subject, html, text = render(items, "both", settings, unsub)
    http.post_json("https://api.brevo.com/v3/smtp/email",
                   message_payload(settings, {"email": to_email, "unsubscribe_url": unsub}, subject, html, text),
                   headers={"api-key": s["BREVO_API_KEY"]})
    log(f"digest test: {len(items)} items sent to the test address")
    return 1


def send(settings: Settings, store: Store, force: bool = False, log=print) -> int:
    s = settings.secrets
    needed = ["WORKER_URL", "INTERNAL_API_TOKEN", "BREVO_API_KEY", "DIGEST_FROM_EMAIL", "BUSINESS_POSTAL_ADDRESS"]
    missing = [k for k in needed if not s.get(k)]
    if missing:
        log(f"digest: skipped, missing {', '.join(missing)}")
        return 0
    today = today_local().isoformat()
    lo, hi = settings.raw.get("digest", {}).get("local_send_window", [6, 11])
    if not force:
        if store.state.get("last_digest_date") == today:
            log("digest: already sent today")
            return 0
        if not lo <= now_local().hour < hi:
            log(f"digest: outside send window {lo}:00–{hi}:00 local")
            return 0
    items = pending_items(store)
    if not items and force:
        # Manual test resend: reuse the most recent published items.
        items = sorted(store.by_status("ready"), key=lambda i: i.get("published") or "", reverse=True)[:5]
        log(f"digest: forced resend of {len(items)} recent items")
    if not items:
        log("digest: no new items; nothing sent")
        return 0
    subscribers = fetch_subscribers(settings)
    sent = 0
    for sub in subscribers[:DAILY_SEND_CAP]:
        subject, html, text = render(items, sub.get("lang") or "both", settings, sub["unsubscribe_url"])
        if settings.dry_run:
            log(f"digest (dry run): would send '{subject}' to subscriber #{sent + 1}")
            sent += 1
            continue
        http.post_json("https://api.brevo.com/v3/smtp/email", message_payload(settings, sub, subject, html, text),
                       headers={"api-key": s["BREVO_API_KEY"]})
        sent += 1
    if len(subscribers) > DAILY_SEND_CAP:
        log(f"digest: WARNING {len(subscribers)} subscribers exceeds the free cap of {DAILY_SEND_CAP}/day")
    if not settings.dry_run:
        store.state["last_digest_date"] = today
        store.state["last_digest_at"] = utc_now_iso()
    log(f"digest: {len(items)} items sent to {sent} subscribers")
    return sent
