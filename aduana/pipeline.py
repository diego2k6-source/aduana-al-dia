"""Ingest: fetch official sources -> filter -> dedupe -> translate titles -> set status.

Statuses:
    ready   publishable; social/email jobs pick it up
    review  waiting for the owner (approve via the workflow's approve_ids input)
    skipped owner rejected it, or it was too old to post
Publish modes (settings.publish_mode / PUBLISH_MODE):
    review         everything waits for approval (first days, optional)
    hold-failures  validated items publish; anything a validator rejected waits (launch default)
    auto           everything publishes; failed translations show the original title, labeled (Month 3)
"""

from __future__ import annotations

from .config import Settings
from .dates import days_back, today_local, utc_now_iso
from .sources import dof, federal_register, hts
from .store import Store
from .translate import available_providers, translate


def _needs_translation(item: dict) -> tuple[str, str] | None:
    if item.get("templated") or not item.get("title_original"):
        return None
    if item["lang_original"] == "en" and not item.get("title_es"):
        return "en", "es"
    if item["lang_original"] == "es" and not item.get("title_en"):
        return "es", "en"
    return None


def _status(item: dict, translation_ok: bool, mode: str) -> tuple[str, str | None]:
    if item.get("force_review"):
        return "review", item.get("review_reason") or "removal or anomaly: confirm at the source"
    if mode == "review":
        return "review", "publish_mode=review"
    if mode == "hold-failures" and not translation_ok:
        return "review", "translation missing or rejected by validator"
    return "ready", None


def ingest(settings: Settings, store: Store, log=print) -> tuple[list[dict], list[str]]:
    raw = settings.raw
    days = days_back(int(raw.get("lookback_days", 3)))
    since_iso = days[-1].isoformat()
    today_iso = today_local().isoformat()
    candidates: list[dict] = []
    errors: list[str] = []

    if settings.source("federal_register").get("enabled"):
        try:
            found = federal_register.fetch(raw, since_iso)
            log(f"federal_register: {len(found)} relevant documents since {since_iso}")
            candidates.extend(found)
        except Exception as exc:
            errors.append(f"federal_register: {exc}")

    if settings.source("dof").get("enabled"):
        for d in days:
            try:
                found = dof.to_items(dof.fetch_day(d), raw)
                log(f"dof {d.isoformat()}: {len(found)} relevant notes")
                candidates.extend(found)
            except Exception as exc:
                errors.append(f"dof {d.isoformat()}: {exc}")

    hts_cfg = settings.source("hts")
    if hts_cfg.get("enabled"):
        try:
            rows = hts.fetch_rows(hts_cfg)
            if not rows:
                errors.append("hts: search returned no rows; snapshot left unchanged")
            elif not store.hts_snapshot:
                store.hts_snapshot = rows
                log(f"hts: baseline recorded ({len(rows)} lines); changes alert from the next run")
            else:
                changes, suspicious = hts.diff(store.hts_snapshot, rows, today_iso, hts_cfg)
                if suspicious:
                    errors.append(
                        f"hts: {len(store.hts_snapshot) - len(rows)} lines vanished at once; "
                        "treated as an API glitch, snapshot left unchanged"
                    )
                else:
                    log(f"hts: {len(rows)} lines watched, {len(changes)} changes")
                    candidates.extend(changes)
                    store.hts_snapshot = rows
        except Exception as exc:
            errors.append(f"hts: {exc}")

    providers = available_providers(settings.secrets)
    if not providers:
        log("translate: no LLM keys set; titles stay in their original language")
    budget = int(raw.get("max_translations_per_run", 40))
    new_items = []
    seen_titles = {_title_key(i): i["id"] for i in store.items if i.get("title_original")}
    for item in candidates:
        if store.has(item["id"]) or any(i["id"] == item["id"] for i in new_items):
            continue
        key = _title_key(item)
        if item.get("title_original") and key in seen_titles:
            # Same source, same day, same title (e.g. a DOF note printed in two editions):
            # keep the record so it is never re-ingested, but never post it.
            item.update(status="skipped", review_reason=f"duplicate title of {seen_titles[key]}",
                        ingested_at=utc_now_iso(), posted={})
            store.add(item)
            log(f"skipped {item['id']}: duplicate title of {seen_titles[key]}")
            continue
        if item.get("title_original"):
            seen_titles[key] = item["id"]
        translation_ok = True
        direction = _needs_translation(item)
        if direction:
            src, tgt = direction
            text, meta = (None, {"provider": None, "validated": False, "attempts": []})
            if providers and budget > 0:
                budget -= 1
                text, meta = translate(item["title_original"], src, tgt, settings.secrets, log=log)
            item[f"title_{tgt}"] = text
            item["translation"] = meta
            translation_ok = text is not None
        item["status"], item["review_reason"] = _status(item, translation_ok, settings.publish_mode)
        item["ingested_at"] = utc_now_iso()
        item["posted"] = {}
        new_items.append(item)
        store.add(item)

    # Retry items still missing a translation (a provider was down, or no key existed yet).
    retranslated = []
    for item in store.items:
        if budget <= 0 or not providers:
            break
        if item.get("status") != "review" or item.get("force_review"):
            continue
        direction = _needs_translation(item)
        if not direction:
            continue
        src, tgt = direction
        budget -= 1
        text, meta = translate(item["title_original"], src, tgt, settings.secrets, log=log)
        item["translation"] = meta
        if text:
            item[f"title_{tgt}"] = text
            item["status"], item["review_reason"] = _status(item, True, settings.publish_mode)
            retranslated.append(item)
            log(f"retranslated {item['id']} via {meta['provider']} -> {item['status']}")

    store.state["last_ingest_at"] = utc_now_iso()
    store.state["last_ingest_errors"] = errors
    store.state["last_retranslated"] = [i["id"] for i in retranslated]
    return new_items, errors


def _title_key(item: dict) -> tuple:
    from .facts import normalize
    return (item.get("source"), item.get("published"), normalize(item.get("title_original") or ""))


def retranslate(store: Store, ids: list[str]) -> list[str]:
    """Clear the machine translation so the next ingest redoes it (e.g. after a glossary fix)."""
    changed = []
    for item_id in ids:
        item = store.get(item_id)
        if not item or item.get("templated"):
            continue
        target = "es" if item.get("lang_original") == "en" else "en"
        item[f"title_{target}"] = None
        item["translation"] = None
        if item.get("status") == "ready":
            item["status"] = "review"
        item["review_reason"] = "retranslation requested"
        changed.append(item_id)
    return changed


def approve(store: Store, ids: list[str], approve_all: bool = False) -> list[str]:
    changed = []
    for item in store.by_status("review"):
        if approve_all or item["id"] in ids:
            item["status"] = "ready"
            item["approved_at"] = utc_now_iso()
            changed.append(item["id"])
    return changed


def reject(store: Store, ids: list[str]) -> list[str]:
    changed = []
    for item_id in ids:
        item = store.get(item_id)
        if item and item.get("status") in ("review", "ready"):
            item["status"] = "skipped"
            changed.append(item_id)
    return changed
