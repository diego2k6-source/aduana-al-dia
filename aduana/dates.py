"""Date helpers. Laredo runs on Central time; dates are stored as ISO strings."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo

    _TZ = ZoneInfo("America/Chicago")
except Exception:  # Windows without tzdata: fall back to CST (no DST)
    _TZ = timezone(timedelta(hours=-6))

MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_ES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def now_local() -> datetime:
    return datetime.now(_TZ)


def today_local() -> date:
    return now_local().date()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def parse_iso(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def fmt(value: str | date | None, lang: str) -> str:
    d = parse_iso(value) if isinstance(value, str) or value is None else value
    if d is None:
        return ""
    if lang == "es":
        return f"{d.day} {MONTHS_ES[d.month - 1]} {d.year}"
    return f"{MONTHS_EN[d.month - 1]} {d.day}, {d.year}"


def dof_to_iso(value: str) -> str:
    """'25-11-2026' -> '2026-11-25'."""
    day, month, year = value.split("-")
    return f"{year}-{int(month):02d}-{int(day):02d}"


def iso_to_dof(d: date) -> str:
    return d.strftime("%d-%m-%Y")


def days_back(n: int, end: date | None = None) -> list[date]:
    end = end or today_local()
    return [end - timedelta(days=i) for i in range(n)]
