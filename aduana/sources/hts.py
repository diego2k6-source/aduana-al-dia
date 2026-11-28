"""USITC Harmonized Tariff Schedule watch (REST API): diffs Chapter 99 lines over time.

Endpoint: https://hts.usitc.gov/reststop/search?keyword=9903.05
Every alert is a field-level diff with old and new values quoted verbatim.
The first run only records a baseline and emits nothing.
"""

from __future__ import annotations

import hashlib

from .. import http

API = "https://hts.usitc.gov/reststop/search"
FIELDS = {
    "description": ("Description", "Descripción"),
    "general": ("General duty column", "Columna de arancel «General»"),
    "special": ("Special duty column", "Columna de arancel «Especial»"),
    "other": ("Column 2 duty", "Columna 2 de arancel"),
    "footnotes": ("Footnotes", "Notas al pie"),
}


def _row(raw: dict) -> dict:
    footnotes = " | ".join(
        (f.get("value") or "").strip() for f in raw.get("footnotes") or [] if f.get("value")
    )
    return {
        "htsno": (raw.get("htsno") or "").strip(),
        "description": (raw.get("description") or "").strip(),
        "general": (raw.get("general") or "").strip(),
        "special": (raw.get("special") or "").strip(),
        "other": (raw.get("other") or "").strip(),
        "footnotes": footnotes,
    }


def fetch_rows(cfg: dict) -> dict[str, dict]:
    rows: dict[str, dict] = {}
    for keyword in cfg["search_keywords"]:
        data = http.get_json(API, params={"keyword": keyword})
        for raw in data if isinstance(data, list) else []:
            row = _row(raw)
            if row["htsno"] and any(row["htsno"].startswith(p) for p in cfg["watch_prefixes"]):
                rows[row["htsno"]] = row
    return rows


def _item(htsno: str, kind: str, changes: list[dict], today_iso: str) -> dict:
    digest = hashlib.sha1(repr((htsno, kind, changes)).encode()).hexdigest()[:8]
    if kind == "added":
        en, es = f"HTS {htsno}: new line listed", f"HTS {htsno}: nueva fracción publicada"
    elif kind == "removed":
        en, es = f"HTS {htsno}: line no longer listed", f"HTS {htsno}: la fracción ya no aparece"
    else:
        labels_en = ", ".join(FIELDS[c["field"]][0] for c in changes)
        labels_es = ", ".join(FIELDS[c["field"]][1] for c in changes)
        en, es = f"HTS {htsno} changed: {labels_en}", f"Cambió HTS {htsno}: {labels_es}"
    return {
        "id": f"hts:{htsno}:{today_iso}:{digest}",
        "source": "hts",
        "source_label_en": "Harmonized Tariff Schedule (USITC)",
        "source_label_es": "Tarifa Arancelaria Armonizada de EE. UU. (USITC)",
        "url": f"https://hts.usitc.gov/search?query={htsno}",
        "published": today_iso,
        "agency_en": "U.S. International Trade Commission (USITC)",
        "agency_es": "Comisión de Comercio Internacional de EE. UU. (USITC)",
        "doc_type_en": "Tariff schedule change",
        "doc_type_es": "Cambio en la tarifa arancelaria",
        "doc_number": htsno,
        "title_original": en,
        "lang_original": "en",
        "title_en": en,
        "title_es": es,
        "templated": True,
        "facts": {"hts_codes": [htsno], "hts_change": kind, "changes": changes},
        "topics": ["chapter-99", "tariffs"],
    }


def diff(old: dict[str, dict], new: dict[str, dict], today_iso: str, cfg: dict) -> tuple[list[dict], bool]:
    """Return (items, suspicious). Suspicious = too many removals (likely an API glitch)."""
    items = []
    removed = [k for k in old if k not in new]
    suspicious = bool(old) and len(removed) / len(old) > cfg.get("max_removed_ratio", 0.5)
    for htsno in sorted(new):
        if htsno not in old:
            items.append(_item(htsno, "added", [], today_iso))
            continue
        changes = [
            {"field": f, "old": old[htsno].get(f, ""), "new": new[htsno][f]}
            for f in FIELDS
            if old[htsno].get(f, "") != new[htsno][f]
        ]
        if changes:
            items.append(_item(htsno, "changed", changes, today_iso))
    for htsno in sorted(removed):
        item = _item(htsno, "removed", [], today_iso)
        item["force_review"] = True  # removals are the most likely API artifacts
        items.append(item)
    return items, suspicious
