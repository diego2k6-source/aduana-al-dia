"""Federal Register API (public, keyless): https://www.federalregister.gov/developers/documentation/api/v1"""

from __future__ import annotations

from .. import http
from ..facts import hts_codes
from ..relevance import is_excluded, matches, matches_words, topics_for

API = "https://www.federalregister.gov/api/v1/documents.json"
FIELDS = [
    "document_number", "title", "type", "publication_date", "effective_on",
    "comments_close_on", "html_url", "pdf_url", "agencies", "abstract", "action",
]
DOC_TYPE_ES = {
    "Rule": "Regla definitiva",
    "Proposed Rule": "Propuesta de regla",
    "Notice": "Aviso",
    "Presidential Document": "Documento presidencial",
}
MAX_PAGES = 5


def fetch_raw(agency_slugs: list[str], since_iso: str) -> list[dict]:
    params = [
        ("per_page", "100"),
        ("order", "newest"),
        ("conditions[publication_date][gte]", since_iso),
    ]
    params += [("conditions[agencies][]", slug) for slug in agency_slugs]
    params += [("fields[]", f) for f in FIELDS]
    data = http.get_json(API, params=params)
    results = list(data.get("results", []))
    pages = 1
    while data.get("next_page_url") and pages < MAX_PAGES:
        data = http.get_json(data["next_page_url"])
        results.extend(data.get("results", []))
        pages += 1
    return results


def is_relevant(text: str, agency: dict, cfg: dict, title: str = "") -> bool:
    """Keep a document if it names Mexico/USMCA (require_any), or, for agencies with
    broad_any, if its TITLE is about imports/exports/customs and it does not single out
    another country (general rules that apply to every importer)."""
    if not agency.get("require_any") or matches(text, agency["require_any"]):
        return True
    if agency.get("broad_any") and matches(title or text, agency["broad_any"]):
        return not matches_words(text, cfg.get("other_countries", []))
    return False


def to_item(doc: dict, settings_raw: dict) -> dict | None:
    cfg = settings_raw["sources"]["federal_register"]
    agencies_cfg = {a["slug"]: a for a in cfg["agencies"]}
    doc_slugs = [a.get("slug") for a in doc.get("agencies") or [] if a.get("slug")]
    agency = next((agencies_cfg[s] for s in doc_slugs if s in agencies_cfg), None)
    if agency is None:
        return None

    title = (doc.get("title") or "").strip()
    text = " ".join(filter(None, [title, doc.get("abstract"), doc.get("action")]))
    if not title or is_excluded(text, settings_raw):
        return None
    if not is_relevant(text, agency, cfg, title):
        return None

    doc_type = doc.get("type") or ""
    number = doc.get("document_number") or ""
    return {
        "id": f"fr:{number}",
        "source": "federal_register",
        "source_label_en": "Federal Register",
        "source_label_es": "Federal Register (Diario Oficial de EE. UU.)",
        "url": doc.get("html_url") or f"https://www.federalregister.gov/d/{number}",
        "published": doc.get("publication_date"),
        "agency_en": agency["label_en"],
        "agency_es": agency["label_es"],
        "doc_type_en": doc_type,
        "doc_type_es": DOC_TYPE_ES.get(doc_type, doc_type),
        "doc_number": number,
        "title_original": title,
        "lang_original": "en",
        "title_en": title,
        "title_es": None,
        "facts": {
            "effective_on": doc.get("effective_on"),
            "comments_close_on": doc.get("comments_close_on"),
            "hts_codes": hts_codes(text),
            "pdf_url": doc.get("pdf_url"),
        },
        "topics": topics_for(text, settings_raw),
    }


def fetch(settings_raw: dict, since_iso: str) -> list[dict]:
    cfg = settings_raw["sources"]["federal_register"]
    slugs = [a["slug"] for a in cfg["agencies"]]
    items = []
    for doc in fetch_raw(slugs, since_iso):
        item = to_item(doc, settings_raw)
        if item:
            items.append(item)
    return items
