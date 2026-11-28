"""Static bilingual site for Cloudflare Pages: index, one page per item, RSS (EN/ES), JSON.

Only items with status "ready" are published. Cards are rendered here so their public
URLs exist before Instagram/Threads/Facebook fetch them.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from email.utils import format_datetime
from html import escape
from urllib.parse import urlparse

from . import cards
from .compose import LABELS, fact_lines, item_page_url, slug, title, title_with_note
from .config import Settings
from .store import Store

INDEX_LIMIT = 150

CSS = """
:root{--navy:#0e1e36;--panel:#172d4e;--amber:#f5b041;--ink:#1d2430;--muted:#5b6778;--line:#e3e7ee;--bg:#f7f8fb}
*{box-sizing:border-box}body{margin:0;font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--ink);background:var(--bg)}
header{background:var(--navy);color:#fff;padding:28px 20px}header .wrap{max-width:860px;margin:0 auto}
header h1{margin:0;font-size:28px;letter-spacing:.5px}header h1 a{color:#fff;text-decoration:none}
header p{margin:6px 0 0;color:#c9d3e2}.amber{color:var(--amber)}
main{max-width:860px;margin:0 auto;padding:20px}
.lang{display:flex;gap:8px;margin:0 0 16px}.lang button{border:1px solid var(--line);background:#fff;padding:6px 14px;border-radius:20px;cursor:pointer;font:inherit}
.lang button[aria-pressed=true]{background:var(--navy);color:#fff;border-color:var(--navy)}
body.only-en .es,body.only-es .en{display:none}
.item{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin:0 0 12px}
.item h2{font-size:18px;margin:0 0 4px;line-height:1.35}.item h2 a{color:var(--ink);text-decoration:none}
.item .meta{color:var(--muted);font-size:14px;margin:0 0 6px}.badge{display:inline-block;font-size:12px;font-weight:600;background:var(--panel);color:#fff;border-radius:10px;padding:1px 8px;margin-right:6px}
.facts{margin:8px 0 0;padding-left:18px;color:var(--ink);font-size:15px}.note{color:var(--muted);font-size:13px}
.cta{background:var(--navy);color:#fff;border-radius:12px;padding:18px 20px;margin:0 0 20px}.cta a.btn{display:inline-block;background:var(--amber);color:var(--navy);font-weight:700;padding:8px 16px;border-radius:8px;text-decoration:none;margin-top:8px}
footer{max-width:860px;margin:0 auto;padding:20px;color:var(--muted);font-size:13px}
a{color:#1f5fbf}
"""

LANG_JS = """
const b=document.body,btns=document.querySelectorAll('.lang button');
function set(l){b.classList.remove('only-en','only-es');if(l!=='both')b.classList.add('only-'+l);
btns.forEach(x=>x.setAttribute('aria-pressed',x.dataset.l===l));try{localStorage.setItem('lang',l)}catch(e){}}
btns.forEach(x=>x.onclick=()=>set(x.dataset.l));set((()=>{try{return localStorage.getItem('lang')||'both'}catch(e){return 'both'}})());
"""


def _page(settings: Settings, body: str, page_title: str, description: str, canonical: str = "") -> str:
    brand = settings.brand
    canonical_tag = f'<link rel="canonical" href="{escape(canonical)}">' if canonical else ""
    feeds = ""
    if settings.site_url:
        feeds = (
            f'<link rel="alternate" type="application/rss+xml" title="{escape(brand["name"])} (EN)" href="{settings.site_url}/feed.xml">'
            f'<link rel="alternate" type="application/rss+xml" title="{escape(brand["name"])} (ES)" href="{settings.site_url}/feed.es.xml">'
        )
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(page_title)}</title><meta name="description" content="{escape(description)}">{canonical_tag}{feeds}
<style>{CSS}</style></head>
<body>
<header><div class="wrap"><h1><a href="{settings.site_url or '.'}/">{escape(brand['name'])}</a></h1>
<p class="en">{escape(brand['tagline_en'])}</p><p class="es">{escape(brand['tagline_es'])}</p></div></header>
<main>
<div class="lang" role="group" aria-label="Language / Idioma">
<button data-l="both" aria-pressed="true">EN + ES</button><button data-l="en">English</button><button data-l="es">Español</button></div>
{body}
</main>
<footer><p class="en">{escape(brand['disclaimer_en'])} Sources: Federal Register, Diario Oficial de la Federación (SIDOF), USITC HTS. Mexican DOF texts are linked, not reproduced.</p>
<p class="es">{escape(brand['disclaimer_es'])} Fuentes: Federal Register, Diario Oficial de la Federación (SIDOF), USITC HTS. Los textos del DOF se enlazan, no se reproducen.</p></footer>
<script>{LANG_JS}</script></body></html>
"""


def _item_block(item: dict, settings: Settings, heading_link: bool = True) -> str:
    href = item_page_url(item, settings.site_url) if heading_link else item["url"]
    parts = [f'<article class="item" id="{slug(item["id"])}">']
    badge = {"federal_register": "Federal Register", "dof": "DOF", "hts": "HTS"}.get(item["source"], item["source"])
    for lang in ("en", "es"):
        text, fallback = title(item, lang)
        note = f' <span class="note">{escape(LABELS[lang]["fallback"])}</span>' if fallback else ""
        parts.append(
            f'<div class="{lang}"><h2><span class="badge">{escape(badge)}</span>'
            f'<a href="{escape(href)}">{escape(text)}</a>{note}</h2>'
            f'<ul class="facts">' + "".join(f"<li>{escape(line)}</li>" for line in fact_lines(item, lang)) + "</ul></div>"
        )
    parts.append(
        f'<p class="meta"><a href="{escape(item["url"])}" rel="noopener">'
        f'<span class="en">Official source</span><span class="es"> · Fuente oficial</span> ↗</a></p></article>'
    )
    return "\n".join(parts)


def _cta(settings: Settings) -> str:
    link = settings.secrets.get("PAYMENT_LINK_URL")
    if not link:
        return ""
    d = settings.raw.get("digest", {})
    return (
        f'<section class="cta"><p class="en"><strong>{escape(d.get("price_label_en", ""))}</strong>. '
        "Every change from the Federal Register, Mexico's DOF and the HTS, in your inbox each morning.</p>"
        f'<p class="es"><strong>{escape(d.get("price_label_es", ""))}</strong>. '
        "Cada cambio del Federal Register, el DOF y la HTS, en su correo cada mañana.</p>"
        f'<a class="btn" href="{escape(link)}">Subscribe · Suscribirse</a></section>'
    )


def _rss(settings: Settings, items: list[dict], lang: str) -> str:
    brand = settings.brand
    base = settings.site_url or ""
    entries = []
    for item in items[:60]:
        text = title_with_note(item, lang)
        desc = " · ".join(fact_lines(item, lang))
        published = item.get("published") or item.get("ingested_at", "")[:10]
        try:
            pub = format_datetime(datetime.fromisoformat(published).replace(tzinfo=timezone.utc))
        except ValueError:
            pub = ""
        link = item_page_url(item, settings.site_url)
        entries.append(
            f"<item><title>{escape(text)}</title><link>{escape(link)}</link>"
            f"<guid isPermaLink=\"false\">{escape(item['id'])}</guid><pubDate>{pub}</pubDate>"
            f"<description>{escape(desc)}</description></item>"
        )
    tagline = brand[f"tagline_{lang}"]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
        f"<title>{escape(brand['name'])}</title><link>{escape(base or '/')}</link>"
        f"<description>{escape(tagline)}</description><language>{'es-mx' if lang == 'es' else 'en-us'}</language>"
        + "".join(entries)
        + "</channel></rss>\n"
    )


def build(settings: Settings, store: Store, log=print) -> list[dict]:
    out = settings.site_dir
    if out.exists():
        shutil.rmtree(out)
    (out / "i").mkdir(parents=True)
    ready = [i for i in store.items if i.get("status") == "ready"]
    ready.sort(key=lambda i: (i.get("published") or "", i.get("ingested_at") or ""), reverse=True)

    brand = settings.brand
    host = urlparse(settings.site_url).netloc if settings.site_url else ""
    body = _cta(settings) + "\n".join(_item_block(i, settings) for i in ready[:INDEX_LIMIT])
    if not ready:
        body += '<p class="en">No changes published yet.</p><p class="es">Aún no hay cambios publicados.</p>'
    (out / "index.html").write_text(
        _page(settings, body, f"{brand['name']} · U.S.–Mexico trade-rule changes", brand["tagline_en"], settings.site_url + "/"),
        encoding="utf-8",
    )

    for item in ready:
        page_title = f"{title(item, 'es')[0]} · {brand['name']}"
        html = _page(settings, _cta(settings) + _item_block(item, settings, heading_link=False),
                     page_title, title(item, "en")[0], item_page_url(item, settings.site_url))
        (out / "i" / f"{slug(item['id'])}.html").write_text(html, encoding="utf-8")

    (out / "feed.xml").write_text(_rss(settings, ready, "en"), encoding="utf-8")
    (out / "feed.es.xml").write_text(_rss(settings, ready, "es"), encoding="utf-8")
    public = [{k: v for k, v in i.items() if k not in ("translation", "posted", "review_reason")} for i in ready[:500]]
    (out / "items.json").write_text(json.dumps(public, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "robots.txt").write_text("User-agent: *\nAllow: /\n", encoding="utf-8")

    rendered = 0
    if cards.available():
        for item in ready[:40]:  # newest first; covers everything still eligible to post
            cards.render(item, brand, host, out / "cards")
            rendered += 1
    else:
        log("cards: Pillow not installed; social posts that need images will be skipped")
    log(f"site: {len(ready)} items, {rendered} cards -> {out}")
    return ready
