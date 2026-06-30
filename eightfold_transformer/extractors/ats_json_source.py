"""
ATS JSON blob -> SourceRecord list.

Per the brief: "semi-structured, with its own field names that do NOT match
ours." This extractor's whole job is the field-name translation; anything
not in ATS_FIELD_MAP is dropped at this boundary (with a debug note), so a
field present in the source but absent from our canonical schema never
leaks downstream.
"""

from __future__ import annotations

import json

from ..models import SourceRecord
from ..normalize import normalize_email, normalize_name, normalize_phone

# ATS uses its own vocabulary -- this is the explicit translation layer.
ATS_FIELD_MAP = {
    "candidate_name": "full_name",
    "contact_email": "emails",
    "contact_phone": "phones",
    "employer": "current_company",
    "job_title": "headline",
    "skill_tags": "skills",
}


def extract_ats_json(path: str) -> list[SourceRecord]:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return []
    except json.JSONDecodeError as e:
        return [SourceRecord(source="ats_json", parse_error=f"json_parse_error: {e}")]

    rows = data if isinstance(data, list) else data.get("candidates", [])
    records = []
    for row in rows:
        try:
            records.append(_row_to_record(row))
        except Exception as e:  # one malformed row never blanks the whole batch
            records.append(SourceRecord(source="ats_json", parse_error=f"row_error: {e}"))
    return records


def _row_to_record(row: dict) -> SourceRecord:
    rec = SourceRecord(source="ats_json")
    mapped = {}
    for raw_key, value in row.items():
        canonical_field = ATS_FIELD_MAP.get(raw_key)
        if canonical_field is None:
            continue  # ATS-only field, e.g. "internal_req_id" -- not ours, dropped
        mapped[canonical_field] = value

    email_norm = normalize_email(mapped.get("emails")).value if mapped.get("emails") else None
    name_norm = normalize_name(mapped.get("full_name")).value if mapped.get("full_name") else None
    phone_norm = normalize_phone(str(mapped.get("phones"))).value if mapped.get("phones") else None

    if name_norm:
        rec.add("full_name", name_norm, "direct_field")
    if email_norm:
        rec.add("emails", email_norm, "direct_field")
    if mapped.get("phones"):
        rec.add("phones", str(mapped["phones"]), "direct_field")
    if mapped.get("current_company"):
        rec.add("current_company", mapped["current_company"], "direct_field")
    if mapped.get("headline"):
        rec.add("headline", mapped["headline"], "direct_field")
    if mapped.get("skills"):
        skills = mapped["skills"]
        if isinstance(skills, str):
            skills = [s.strip() for s in skills.split(",") if s.strip()]
        for s in skills:
            rec.add("skills", s, "direct_field")

    rec.match_keys = {"email": email_norm, "phone": phone_norm, "name": name_norm}
    return rec
