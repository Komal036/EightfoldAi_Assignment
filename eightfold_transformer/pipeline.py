"""
Orchestrates: ingest -> extract -> normalize -> merge -> score confidence.
(Project + validate happen separately, in project.py / validate.py, since
those depend on the runtime config and shouldn't touch this internal record.)
"""

from __future__ import annotations

import uuid

from . import extractors
from .confidence import score_field, score_overall
from .merge import cluster_records, resolve_fields
from .models import CandidateProfile, ProvenanceEntry, SourceRecord
from .normalize_pass import normalize_source_record


def run_pipeline(
    csv_path: str | None = None,
    ats_json_path: str | None = None,
    notes_path: str | None = None,
    resume_paths: list[str] | None = None,
    fetch_github: bool = True,
) -> tuple[list[CandidateProfile], list[SourceRecord]]:
    all_records: list[SourceRecord] = []

    # --- Extraction (structured: must have at least one) ---
    if csv_path:
        all_records.extend(extractors.extract_csv(csv_path))
    if ats_json_path:
        all_records.extend(extractors.extract_ats_json(ats_json_path))

    # --- Extraction (unstructured: must have at least one) ---
    if notes_path:
        all_records.extend(extractors.extract_notes(notes_path))
    for rp in resume_paths or []:
        all_records.append(extractors.extract_resume(rp))

    if fetch_github:
        for username, match_keys in _collect_github_usernames(all_records):
            all_records.append(extractors.extract_github(username, match_keys))

    # --- Normalize (per source, before any comparison) ---
    known_skills: list[str] = []
    for rec in all_records:
        if not rec.parse_error:
            normalize_source_record(rec, known_skills)

    # --- Merge / identity resolution ---
    clusters = cluster_records(all_records)
    profiles = [_build_profile(cluster) for cluster in clusters]
    profiles = [p for p in profiles if p.full_name or p.emails or p.phones or p.skills]

    skipped = [r for r in all_records if r.parse_error]
    return profiles, skipped


def _collect_github_usernames(records: list[SourceRecord]) -> list[tuple[str, dict]]:
    out = []
    for rec in records:
        for fv in rec.fields:
            if fv.field == "github_username":
                out.append((fv.value, rec.match_keys))
    return out


def _build_profile(cluster: list[SourceRecord]) -> CandidateProfile:
    resolved, multiplex = resolve_fields(cluster)

    profile = CandidateProfile(candidate_id=str(uuid.uuid4())[:8])
    shared_email = next((r.shared_email_with_others for r in cluster if r.shared_email_with_others), None)
    if multiplex or shared_email:
        profile.shared_identifier_flag = (
            f"shares_email_with_other_candidate:{shared_email}" if shared_email else "multiplex_email_unresolved"
        )

    field_confidence: dict[str, float] = {}

    for field, candidates in resolved.items():
        if not candidates:
            continue
        winner = candidates[0]
        conf = score_field(winner, candidates)

        if field == "emails":
            profile.emails = [str(fv.value) for fv in candidates]
        elif field == "phones":
            profile.phones = [str(fv.value) for fv in candidates]
        elif field == "skills":
            profile.skills = [
                {"name": fv.value, "confidence": score_field(fv, candidates), "sources": [fv.source]}
                for fv in candidates
            ]
        elif field == "education":
            profile.education = [fv.value for fv in candidates]
        elif field == "experience":
            profile.experience = [fv.value for fv in candidates]
        elif field == "links.github":
            profile.links = profile.links or {}
            profile.links["github"] = winner.value
        elif field == "links.portfolio":
            profile.links = profile.links or {}
            profile.links["portfolio"] = winner.value
        elif field == "location.raw":
            profile.location = profile.location or {}
            profile.location["raw"] = winner.value
        elif field == "full_name":
            profile.full_name = winner.value
        elif field == "headline":
            profile.headline = winner.value
        elif field == "years_experience":
            profile.years_experience = winner.value
        elif field == "current_company":
            profile.headline = profile.headline or f"Currently at {winner.value}"
        else:
            continue

        field_confidence[field] = conf
        rejected = (
            [{"value": fv.value, "source": fv.source} for fv in candidates[1:]]
            if field not in ("emails", "phones", "skills", "education", "experience")
            else []
        )
        profile.provenance.append(
            ProvenanceEntry(field=field, source=winner.source, method=winner.method, rejected_values=rejected)
        )

    profile.field_confidence = field_confidence
    profile.overall_confidence = score_overall(field_confidence)
    return profile
