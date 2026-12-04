"""Keyword relevance: is a document about U.S.–Mexico trade rules? Which topics?

Keywords match as word prefixes ("aduana" matches "aduanal" but "anam" does not
match "Panamá").
"""

from __future__ import annotations

import re
from functools import lru_cache

from .facts import normalize


@lru_cache(maxsize=1024)
def _pattern(keyword: str) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9])" + re.escape(normalize(keyword)))


def matches(text: str, keywords: list[str]) -> list[str]:
    norm = normalize(text)
    return [kw for kw in keywords if _pattern(kw).search(norm)]


@lru_cache(maxsize=1024)
def _word(keyword: str) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9])" + re.escape(normalize(keyword)) + r"(?![a-z0-9])")


def matches_words(text: str, keywords: list[str]) -> list[str]:
    """Whole-word/phrase match (used for country names: 'Mali' must not match 'malicious')."""
    norm = normalize(text)
    return [kw for kw in keywords if _word(kw).search(norm)]


def is_excluded(text: str, settings_raw: dict) -> bool:
    return bool(matches(text, settings_raw.get("exclude_keywords", [])))


def topics_for(text: str, settings_raw: dict) -> list[str]:
    return [
        topic
        for topic, keywords in settings_raw.get("topics", {}).items()
        if matches(text, keywords)
    ]
