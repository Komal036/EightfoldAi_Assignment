"""
Applies normalize.py's field-type rules across one SourceRecord's raw values.
Runs once per source, before any cross-source comparison -- see design doc
section 1 ("a phone number is E.164 ... before two sources are ever asked
'do you agree'").
"""

from __future__ import annotations

from .models import SourceRecord
from .normalize import (
    canonicalize_skill,
    normalize_country,
    normalize_date,
    normalize_email,
    normalize_name,
    normalize_phone,
)

DATE_FIELDS = {"experience.start", "experience.end", "education.end_year"}


def normalize_source_record(rec: SourceRecord, known_canonical_skills: list[str]) -> SourceRecord:
    for fv in rec.fields:
        if fv.field == "emails":
            result = normalize_email(fv.value)
        elif fv.field == "phones":
            result = normalize_phone(str(fv.value))
        elif fv.field == "full_name":
            result = normalize_name(fv.value)
        elif fv.field == "skills":
            result = canonicalize_skill(fv.value, known_canonical_skills)
            if result.value and result.value not in known_canonical_skills:
                known_canonical_skills.append(result.value)
        elif fv.field == "location.country":
            result = normalize_country(fv.value)
        else:
            continue  # other fields (headline, company, free-form strings) pass through as-is

        fv.value = result.value
        fv.normalization_penalty = result.confidence_penalty
        fv.normalization_note = result.note

    rec.fields = [fv for fv in rec.fields if fv.value not in (None, "", [])]
    return rec
