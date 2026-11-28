"""Deterministic fact extraction and the translation validator.

The product promise is "facts only": every number, code and date a post shows must
come verbatim from the official record. Nothing here calls an LLM.
"""

from __future__ import annotations

import re
import unicodedata

HTS_RE = re.compile(r"(?<![\d.])(\d{4}\.\d{2}(?:\.\d{2}){0,2})(?![\d])")
NUM_RE = re.compile(r"\d+(?:[.,:/-]\d+)*")


def normalize(text: str) -> str:
    """Lowercase and strip accents, for keyword matching only."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text.lower()).strip()


def hts_codes(text: str) -> list[str]:
    seen: list[str] = []
    for code in HTS_RE.findall(text or ""):
        if code not in seen:
            seen.append(code)
    return seen


def numeric_tokens(text: str) -> set[str]:
    """Numbers normalized so '1,463' == '1.463' (US vs. Mexican digit grouping)."""
    out = set()
    for token in NUM_RE.findall(text or ""):
        token = token.rstrip(".,:/-")
        out.add(re.sub(r"[.,]", "", token))
    return out


def clean_llm_output(text: str) -> str:
    text = (text or "").strip()
    text = re.sub(r"^(translation|traducci[oó]n)\s*:\s*", "", text, flags=re.I)
    if len(text) >= 2 and text[0] in "\"'“«" and text[-1] in "\"'”»":
        text = text[1:-1].strip()
    return text


def validate_translation(source: str, output: str) -> tuple[bool, str]:
    """Accept a translated title only if it keeps every number/code and adds none."""
    output = clean_llm_output(output)
    if not output:
        return False, "empty output"
    if "\n" in output.strip():
        return False, "multi-line output"
    ratio = len(output) / max(len(source), 1)
    if ratio < 0.5 or ratio > 2.2:
        return False, f"length ratio {ratio:.2f} out of range"
    if normalize(output) == normalize(source) and re.search(r"[A-Za-z]{4,}", source):
        return False, "output identical to source"
    src_nums, out_nums = numeric_tokens(source), numeric_tokens(output)
    missing = src_nums - out_nums
    if missing:
        return False, f"missing numbers: {sorted(missing)}"
    added = out_nums - src_nums
    if added:
        return False, f"added numbers: {sorted(added)}"
    return True, "ok"
