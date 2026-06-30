"""
Confidence scoring. See design doc section 4:

    field_confidence = source_authority * completeness_factor

with a corroboration boost when 2+ independent sources agree after
normalization, and overall_confidence as the mean of identity-critical
field confidences (name, email, phone) rather than an undifferentiated
average across every field.
"""

from __future__ import annotations

from .merge import source_authority
from .models import FieldValue

IDENTITY_CRITICAL_FIELDS = {"full_name", "emails", "phones"}
CORROBORATION_BONUS = 0.15


def score_field(winner: FieldValue, all_candidates: list[FieldValue]) -> float:
    authority = source_authority(winner.source)
    completeness = 1.0 - winner.normalization_penalty

    base = authority * completeness

    distinct_sources_agreeing = {
        fv.source for fv in all_candidates
        if str(fv.value).strip().lower() == str(winner.value).strip().lower()
    }
    if len(distinct_sources_agreeing) >= 2:
        base = min(1.0, base + CORROBORATION_BONUS)

    return round(min(1.0, max(0.0, base)), 3)


def score_overall(field_confidence: dict[str, float]) -> float | None:
    relevant = [v for k, v in field_confidence.items() if k in IDENTITY_CRITICAL_FIELDS]
    if not relevant:
        return None
    return round(sum(relevant) / len(relevant), 3)
