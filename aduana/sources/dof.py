"""Diario Oficial de la Federación via SIDOF open-data JSON (Secretaría de Gobernación).

Endpoint: https://sidof.segob.gob.mx/dof/sidof/notas/DD-MM-YYYY
Licensing note: SIDOF's legal notice reportedly limits reproduction to non-commercial use.
We publish only the title (configurable), our own translation, and a link to the
official text. Never republish DOF body text.
"""

from __future__ import annotations

from datetime import date

from .. import http
from ..dates import dof_to_iso, iso_to_dof
from ..facts import hts_codes
from ..relevance import is_excluded, matches, topics_for

API = "https://sidof.segob.gob.mx/dof/sidof/notas/{date}"
EDITIONS = {
    "NotasMatutinas": ("Morning edition", "Edición matutina"),
    "NotasVespertinas": ("Evening edition", "Edición vespertina"),
    "NotasExtraordinarias": ("Special edition", "Edición extraordinaria"),
}
AGENCY_NAMES = {
    "SECRETARIA DE ECONOMIA": ("Mexico's Ministry of Economy (SE)", "Secretaría de Economía (SE)"),
    "SECRETARIA DE HACIENDA Y CREDITO PUBLICO": (
        "Mexico's Ministry of Finance (SHCP)",
        "Secretaría de Hacienda y Crédito Público (SHCP)",
    ),
    "AGENCIA NACIONAL DE ADUANAS DE MEXICO": (
        "Mexico's National Customs Agency (ANAM)",
        "Agencia Nacional de Aduanas de México (ANAM)",
    ),
    "SERVICIO DE ADMINISTRACION TRIBUTARIA": (
        "Mexico's Tax Administration Service (SAT)",
        "Servicio de Administración Tributaria (SAT)",
    ),
    "SECRETARIA DE COMUNICACIONES Y TRANSPORTES": (
        "Mexico's Ministry of Infrastructure, Communications and Transportation (SICT)",
        "Secretaría de Infraestructura, Comunicaciones y Transportes (SICT)",
    ),
    "SECRETARIA DE INFRAESTRUCTURA, COMUNICACIONES Y TRANSPORTES": (
        "Mexico's Ministry of Infrastructure, Communications and Transportation (SICT)",
        "Secretaría de Infraestructura, Comunicaciones y Transportes (SICT)",
    ),
}


def note_url(cod_nota, fecha_dof: str) -> str:
    return f"https://www.dof.gob.mx/nota_detalle.php?codigo={cod_nota}&fecha={fecha_dof.replace('-', '/')}"


def agency_labels(raw_name: str | None) -> tuple[str, str]:
    name = (raw_name or "").strip()
    if name.upper() in AGENCY_NAMES:
        return AGENCY_NAMES[name.upper()]
    pretty = name.title() if name else "Diario Oficial de la Federación"
    return pretty, pretty


def fetch_day(d: date) -> dict:
    # SIDOF answers 406 to "Accept: application/json" but serves JSON to "*/*".
    data = http.get_json(API.format(date=iso_to_dof(d)), headers={"Accept": "*/*"})
    return data if isinstance(data, dict) else {}


def to_items(day_payload: dict, settings_raw: dict) -> list[dict]:
    cfg = settings_raw["sources"]["dof"]
    items = []
    for edition_key, (edition_en, edition_es) in EDITIONS.items():
        for note in day_payload.get(edition_key) or []:
            title = (note.get("titulo") or "").strip()
            if not title or is_excluded(title, settings_raw):
                continue
            if not matches(title, cfg["strong_keywords"]):
                continue
            fecha = note.get("fecha") or ""
            cod = note.get("codNota")
            agency_en, agency_es = agency_labels(note.get("codOrgaDos"))
            items.append({
                "id": f"dof:{cod}",
                "source": "dof",
                "source_label_en": "Diario Oficial de la Federación (Mexico)",
                "source_label_es": "Diario Oficial de la Federación",
                "url": note_url(cod, fecha),
                "published": dof_to_iso(fecha) if fecha else None,
                "agency_en": agency_en,
                "agency_es": agency_es,
                "doc_type_en": edition_en,
                "doc_type_es": edition_es,
                "doc_number": str(cod),
                "title_original": title if cfg.get("publish_titles", True) else "",
                "lang_original": "es",
                "title_en": None,
                "title_es": title if cfg.get("publish_titles", True) else None,
                "facts": {
                    "edition_en": edition_en,
                    "edition_es": edition_es,
                    "page": note.get("pagina"),
                    "hts_codes": hts_codes(title),
                },
                "topics": topics_for(title, settings_raw),
            })
    return items


def fetch(settings_raw: dict, days: list[date]) -> list[dict]:
    items = []
    for d in days:
        items.extend(to_items(fetch_day(d), settings_raw))
    return items
