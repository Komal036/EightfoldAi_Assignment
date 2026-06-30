"""
Recruiter CSV export -> SourceRecord list.

Structured source: column names are assumed to roughly match ours, but we
still map explicitly rather than trusting the header blindly -- a stray
extra column (e.g. a "notes" or "source_system_id" column) is simply not in
COLUMN_MAP and gets dropped, per the "field present but not in our schema"
edge case.
"""

from __future__ import annotations

import csv
from typing import Optional

from ..models import SourceRecord
from ..normalize import normalize_email, normalize_name, normalize_phone

COLUMN_MAP = {
    "name": "full_name",
    "full_name": "full_name",
    "email": "emails",
    "phone": "phones",
    "current_company": "current_company",
    "title": "headline",
    "github": "github_username",   # used to drive the GitHub extractor, not part of canonical schema
}


def extract_csv(path: str) -> list[SourceRecord]:
    records: list[SourceRecord] = []
    try:
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                records.append(_row_to_record(row))
    except FileNotFoundError:
        # Missing source: caller treats an empty list as "this source had nothing to contribute"
        return []
    except csv.Error as e:
        rec = SourceRecord(source="csv", parse_error=f"csv_parse_error: {e}")
        records.append(rec)
    return records


def _row_to_record(row: dict) -> SourceRecord:
    rec = SourceRecord(source="csv")
    mapped: dict[str, Optional[str]] = {}
    for raw_col, value in row.items():
        if raw_col is None:
            continue
        canonical_field = COLUMN_MAP.get(raw_col.strip().lower())
        if canonical_field is None:
            continue  # not in our schema -- dropped deliberately, not silently merged
        mapped[canonical_field] = (value or "").strip() or None

    email_norm = normalize_email(mapped.get("emails")).value
    name_norm = normalize_name(mapped.get("full_name")).value
    phone_norm = normalize_phone(mapped.get("phones")).value if mapped.get("phones") else None

    if name_norm:
        rec.add("full_name", name_norm, "direct_field")
    if email_norm:
        rec.add("emails", email_norm, "direct_field")
    if mapped.get("phones"):
        rec.add("phones", mapped["phones"], "direct_field")  # normalized later in the shared pass
    if mapped.get("current_company"):
        rec.add("current_company", mapped["current_company"], "direct_field")
    if mapped.get("headline"):
        rec.add("headline", mapped["headline"], "direct_field")
    if mapped.get("github_username"):
        rec.add("github_username", mapped["github_username"], "direct_field")

    rec.match_keys = {
        "email": email_norm,
        "phone": phone_norm,
        "name": name_norm,
    }
    return rec
