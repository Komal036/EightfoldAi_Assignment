"""Serialize the internal CandidateProfile to the default schema from the brief."""

from __future__ import annotations

from dataclasses import asdict

from .models import CandidateProfile


def to_default_schema(profile: CandidateProfile) -> dict:
    return {
        "candidate_id": profile.candidate_id,
        "full_name": profile.full_name,
        "emails": profile.emails,
        "phones": profile.phones,
        "location": profile.location,
        "links": profile.links,
        "headline": profile.headline,
        "years_experience": profile.years_experience,
        "skills": profile.skills,
        "experience": profile.experience,
        "education": profile.education,
        "provenance": [
            {
                "field": p.field,
                "source": p.source,
                "method": p.method,
                **({"rejected_values": p.rejected_values} if p.rejected_values else {}),
            }
            for p in profile.provenance
        ],
        "overall_confidence": profile.overall_confidence,
        **(
            {"shared_identifier_flag": profile.shared_identifier_flag}
            if profile.shared_identifier_flag
            else {}
        ),
    }
