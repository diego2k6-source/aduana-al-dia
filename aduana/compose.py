"""Fixed bilingual templates. No generated prose: titles (original or validated
translation) plus structured facts, each with a link to the official record."""

from __future__ import annotations

import re

from .dates import fmt

LABELS = {
    "en": {
        "agency": "Agency", "doc": "Document", "published": "Published", "effective": "Effective",
        "comments": "Comments due", "hts": "HTS lines cited", "source": "Official source",
        "fallback": "(original title in Spanish)", "change": "Change",
    },
    "es": {
        "agency": "Dependencia", "doc": "Documento", "published": "Publicado", "effective": "Entra en vigor",
        "comments": "Comentarios hasta", "hts": "Fracciones HTS citadas", "source": "Fuente oficial",
        "fallback": "(título original en inglés)", "change": "Cambio",
    },
}
HTS_FIELD_LABELS = {
    "description": ("Description", "Descripción"),
    "general": ("General", "General"),
    "special": ("Special", "Especial"),
    "other": ("Column 2", "Columna 2"),
    "footnotes": ("Footnotes", "Notas"),
}
TOPIC_TAGS = {
    "usmca": "#TMEC #USMCA", "section-301": "#Seccion301", "section-232": "#Seccion232",
    "immex": "#IMMEX", "carta-porte": "#CartaPorte", "ad-cvd": "#Antidumping",
}


def slug(item_id: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", item_id.lower()).strip("-")


def item_page_url(item: dict, site_url: str) -> str:
    return f"{site_url}/i/{slug(item['id'])}.html" if site_url else item["url"]


def card_url(item: dict, site_url: str) -> str | None:
    return f"{site_url}/cards/{slug(item['id'])}.jpg" if site_url else None


def truncate(text: str, limit: int | None) -> str:
    if limit is None or len(text) <= limit:
        return text
    return text[: max(limit - 1, 1)].rstrip(" ,;:-") + "…"


def title(item: dict, lang: str) -> tuple[str, bool]:
    """(title, is_fallback). Fallback = shown in the original language, labeled as such."""
    translated = item.get(f"title_{lang}")
    if translated:
        return translated, False
    if item.get("title_original"):
        return item["title_original"], True
    generic = {
        "en": f"New publication: {item.get('agency_en', '')}",
        "es": f"Nueva publicación: {item.get('agency_es', '')}",
    }
    return generic[lang], False


def title_with_note(item: dict, lang: str, limit: int | None = None) -> str:
    text, fallback = title(item, lang)
    text = truncate(text, limit)
    return f"{text} {LABELS[lang]['fallback']}" if fallback else text


ONE_LANGUAGE_NOTE = {
    "en": "(English only · título solo en inglés)",
    "es": "(Spanish only · título solo en español)",
}


def is_bilingual(item: dict) -> bool:
    return not (title(item, "en")[1] or title(item, "es")[1])


def title_lines(item: dict, limit: int | None = None) -> list[tuple[str, str]]:
    """[(flag, text)] for social posts and cards: two lines when translated, else one labeled line."""
    if is_bilingual(item):
        return [("🇺🇸", truncate(title(item, "en")[0], limit)), ("🇲🇽", truncate(title(item, "es")[0], limit))]
    original = item.get("lang_original", "en")
    text = truncate(title(item, original)[0], limit)
    return [("🇺🇸🇲🇽", f"{text} {ONE_LANGUAGE_NOTE[original]}")]


def short_agency(item: dict, lang: str) -> str:
    label = item.get(f"agency_{lang}") or ""
    m = re.search(r"\(([A-Z]{2,6})\)\s*$", label)
    return m.group(1) if m else label


def both_dates(value: str | None) -> str:
    return f"{fmt(value, 'en')} / {fmt(value, 'es')}" if value else ""


def fact_lines(item: dict, lang: str, value_limit: int | None = None) -> list[str]:
    """Single-language fact lines (site, email)."""
    L = LABELS[lang]
    f = item.get("facts", {})
    lines = [f"{L['agency']}: {item.get(f'agency_{lang}', '')}"]
    if item["source"] != "hts":
        lines.append(f"{L['doc']}: {item.get(f'doc_type_{lang}', '')} · {item.get('doc_number', '')}")
    if item.get("published"):
        lines.append(f"{L['published']}: {fmt(item['published'], lang)}")
    if f.get("effective_on"):
        lines.append(f"{L['effective']}: {fmt(f['effective_on'], lang)}")
    if f.get("comments_close_on"):
        lines.append(f"{L['comments']}: {fmt(f['comments_close_on'], lang)}")
    if f.get("hts_codes") and item["source"] != "hts":
        lines.append(f"{L['hts']}: {', '.join(f['hts_codes'][:8])}")
    for change in f.get("changes") or []:
        label = HTS_FIELD_LABELS[change["field"]][0 if lang == "en" else 1]
        old = truncate(change["old"] or "—", value_limit)
        new = truncate(change["new"] or "—", value_limit)
        lines.append(f"{label}: “{old}” → “{new}”")
    return lines


def compact_fact_lines(item: dict, value_limit: int | None = 120) -> list[str]:
    """Bilingual fact lines for social posts."""
    f = item.get("facts", {})
    agency = short_agency(item, "en")
    lines = []
    if item["source"] == "hts":
        lines.append(f"🏛 {agency} · HTS {item.get('doc_number', '')}")
    else:
        doc_type = item.get("doc_type_en", "")
        doc_type_es = item.get("doc_type_es", "")
        types = doc_type if doc_type == doc_type_es else f"{doc_type} / {doc_type_es}"
        lines.append(f"🏛 {agency} · {types} · {item.get('doc_number', '')}")
    if item.get("published") and item["source"] != "hts":
        lines.append(f"📰 Published / Publicado: {both_dates(item['published'])}")
    if f.get("effective_on"):
        lines.append(f"📅 Effective / Entra en vigor: {both_dates(f['effective_on'])}")
    if f.get("comments_close_on"):
        lines.append(f"🗓 Comments due / Comentarios hasta: {both_dates(f['comments_close_on'])}")
    if f.get("hts_codes") and item["source"] != "hts":
        lines.append(f"🔢 HTS: {', '.join(f['hts_codes'][:6])}")
    for change in f.get("changes") or []:
        en, es = HTS_FIELD_LABELS[change["field"]]
        label = en if en == es else f"{en} / {es}"
        lines.append(
            f"🔁 {label}: “{truncate(change['old'] or '—', value_limit)}” → “{truncate(change['new'] or '—', value_limit)}”"
        )
    return lines


def hashtags(item: dict, brand: dict, max_tags: int = 6) -> str:
    tags = list(brand.get("hashtags", []))
    for topic in item.get("topics", []):
        if topic in TOPIC_TAGS:
            tags.extend(TOPIC_TAGS[topic].split())
    seen = []
    for tag in tags:
        if tag not in seen:
            seen.append(tag)
    return " ".join(seen[:max_tags])


def _fit(build, limit: int) -> str:
    for title_limit in (None, 280, 200, 150, 110, 80, 60):
        text = build(title_limit)
        if len(text) <= limit:
            return text
    return truncate(build(40), limit)


def social_text(item: dict, brand: dict, link: str, limit: int, with_tags: bool = True,
                link_label: str | None = None) -> str:
    def build(title_limit):
        parts = [
            *(f"{flag} {text}" for flag, text in title_lines(item, title_limit)),
            "",
            *compact_fact_lines(item, 120 if title_limit is None else 60),
            f"🔗 {link_label + ' ' if link_label else ''}{link}",
            "",
            "Facts only · Solo hechos. Verify at the source / Verifique en la fuente.",
        ]
        if with_tags:
            parts.append(hashtags(item, brand))
        return "\n".join(parts).strip()
    return _fit(build, limit)


def telegram_html(item: dict, brand: dict, link: str, limit: int) -> str:
    from html import escape

    def build(title_limit):
        facts = "\n".join(escape(line) for line in compact_fact_lines(item, 120 if title_limit is None else 60))
        titles = "\n".join(f"<b>{flag} {escape(text)}</b>" for flag, text in title_lines(item, title_limit))
        return (
            f"{titles}\n\n"
            f"{facts}\n"
            f"🔗 <a href=\"{escape(link, quote=True)}\">Official source / Fuente oficial</a>\n\n"
            f"<i>Facts only · Solo hechos.</i> {escape(hashtags(item, brand, 4))}"
        )
    return _fit(build, limit)


def bluesky_text(item: dict, link: str, limit: int = 300) -> tuple[str, dict | None]:
    """Text plus a link facet with UTF-8 byte offsets, as the AT Protocol requires."""
    f = item.get("facts", {})
    date_line = f"📅 Effective / En vigor: {both_dates(f['effective_on'])}" if f.get("effective_on") else ""

    def build(title_limit):
        parts = [f"{flag} {text}" for flag, text in title_lines(item, title_limit)]
        if date_line:
            parts.append(date_line)
        parts.append(link)
        return "\n".join(parts)

    text = _fit(build, limit)
    encoded = text.encode("utf-8")
    link_bytes = link.encode("utf-8")
    start = encoded.find(link_bytes)
    facet = None
    if start >= 0:
        facet = {
            "index": {"byteStart": start, "byteEnd": start + len(link_bytes)},
            "features": [{"$type": "app.bsky.richtext.facet#link", "uri": link}],
        }
    return text, facet
