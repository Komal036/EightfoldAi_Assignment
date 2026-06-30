"""
Per-field normalization. Runs on a SourceRecord's raw values *before* merge,
so two sources are never compared in their original, inconsistent formats.

Matches design doc section 2:
 - phones -> E.164, fallback to digits-only + low_confidence flag if country can't be inferred
 - dates  -> YYYY-MM; a year-only date keeps month=None rather than faking "-01"
 - country -> ISO 3166-1 alpha-2
 - skills -> lower-cased, de-duplicated, canonical-name lookup + fuzzy near-duplicate collapse
"""

from __future__ import annotations

import re
from typing import Optional

import phonenumbers
from rapidfuzz import fuzz

# A small static lookup for common skill aliases. Real system would load this
# from a maintained taxonomy; this is enough to demonstrate the mechanism.
SKILL_ALIASES = {
    "reactjs": "react",
    "react.js": "react",
    "nodejs": "node.js",
    "node": "node.js",
    "py": "python",
    "python3": "python",
    "tensor flow": "tensorflow",
    "ml": "machine learning",
    "js": "javascript",
}

COUNTRY_NAME_TO_ISO2 = {
    "india": "IN", "united states": "US", "usa": "US", "u.s.a.": "US",
    "united kingdom": "GB", "uk": "GB", "canada": "CA", "germany": "DE",
    "australia": "AU", "singapore": "SG", "france": "FR",
}

FUZZY_SKILL_THRESHOLD = 85  # rapidfuzz score 0-100, ~ Levenshtein similarity ratio 0.85


class NormalizationResult:
    def __init__(self, value, confidence_penalty: float = 0.0, note: Optional[str] = None):
        self.value = value
        self.confidence_penalty = confidence_penalty  # 0.0 = no penalty, up to 1.0
        self.note = note


def normalize_phone(raw: str, default_region: str = "IN") -> NormalizationResult:
    raw = (raw or "").strip()
    if not raw:
        return NormalizationResult(None)
    try:
        parsed = phonenumbers.parse(raw, default_region)
        if phonenumbers.is_valid_number(parsed):
            e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
            return NormalizationResult(e164)
    except phonenumbers.NumberParseException:
        pass
    # Fallback: digits-only, flagged low confidence because we could not
    # confirm a country code -- never silently invent one.
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return NormalizationResult(None)
    return NormalizationResult(digits, confidence_penalty=0.4, note="country_unconfirmed")


MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}


def normalize_date(raw) -> NormalizationResult:
    """Returns 'YYYY-MM' or 'YYYY' (month withheld, never fabricated)."""
    if raw is None:
        return NormalizationResult(None)
    if isinstance(raw, (int, float)):
        return NormalizationResult(str(int(raw)))
    raw = str(raw).strip()
    if not raw:
        return NormalizationResult(None)

    # Already YYYY-MM or YYYY-MM-DD
    m = re.match(r"^(\d{4})-(\d{2})(-\d{2})?$", raw)
    if m:
        return NormalizationResult(f"{m.group(1)}-{m.group(2)}")

    # "Jan 2023" / "January 2023" / "2023 Jan"
    m = re.match(r"^([A-Za-z]{3,9})\.?\s+(\d{4})$", raw)
    if m:
        mon = MONTHS.get(m.group(1).lower()[:3] if m.group(1).lower()[:4] != "sept" else "sept")
        if mon:
            return NormalizationResult(f"{m.group(2)}-{mon:02d}")

    # Year only -- keep month null rather than defaulting to "-01"
    m = re.match(r"^(\d{4})$", raw)
    if m:
        return NormalizationResult(m.group(1), note="month_unknown")

    return NormalizationResult(None, confidence_penalty=0.5, note="unparseable_date")


def normalize_country(raw: str) -> NormalizationResult:
    if not raw:
        return NormalizationResult(None)
    raw_clean = raw.strip()
    if len(raw_clean) == 2 and raw_clean.isalpha():
        return NormalizationResult(raw_clean.upper())
    iso2 = COUNTRY_NAME_TO_ISO2.get(raw_clean.lower())
    if iso2:
        return NormalizationResult(iso2)
    return NormalizationResult(raw_clean, confidence_penalty=0.3, note="country_not_mapped")


def canonicalize_skill(raw: str, known_canonical: list[str]) -> NormalizationResult:
    """Lower-case, alias-map, then fuzzy-collapse near-duplicates onto an
    already-seen canonical name (e.g. "Python3" / "python" / "Python Development" -> "python")."""
    if not raw:
        return NormalizationResult(None)
    s = raw.strip().lower()
    s = SKILL_ALIASES.get(s, s)

    if s in known_canonical:
        return NormalizationResult(s)

    best_match, best_score = None, 0
    for existing in known_canonical:
        score = fuzz.token_sort_ratio(s, existing)
        if score > best_score:
            best_match, best_score = existing, score

    if best_match and best_score >= FUZZY_SKILL_THRESHOLD:
        return NormalizationResult(best_match, note=f"fuzzy_collapsed_from='{s}'")

    return NormalizationResult(s)


def normalize_email(raw: str) -> NormalizationResult:
    if not raw:
        return NormalizationResult(None)
    s = raw.strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", s):
        return NormalizationResult(s, confidence_penalty=0.5, note="malformed_email")
    return NormalizationResult(s)


def normalize_name(raw: str) -> NormalizationResult:
    if not raw:
        return NormalizationResult(None)
    cleaned = re.sub(r"\s+", " ", raw.strip())
    return NormalizationResult(cleaned)
