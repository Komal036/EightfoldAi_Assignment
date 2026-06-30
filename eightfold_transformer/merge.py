"""
Identity resolution + conflict resolution. See design doc section 3.

Two passes:
 1. cluster_records(): group SourceRecords into per-candidate clusters using
    the match-key policy (email primary, name+phone fallback), with a guard
    against the "shared/multiplex email" edge case (design doc section 6) --
    if an email cluster contains sharply different names, it's split rather
    than blindly merged.
 2. resolve_fields(): within one cluster, pick a winning value per scalar
    field (source-priority + recency/completeness tiebreak) and union list
    fields, keeping losers in provenance instead of discarding them.
"""

from __future__ import annotations

from rapidfuzz import fuzz

from .models import FieldValue, SourceRecord

STRUCTURED_SOURCES = {"csv", "ats_json"}
IDENTITY_FIELDS = {"full_name", "emails", "phones", "current_company", "headline"}
LIST_FIELDS = {"emails", "phones", "skills", "experience", "education", "links"}

NAME_SPLIT_THRESHOLD = 55  # rapidfuzz score below this -> treat as different people sharing an email


def cluster_records(records: list[SourceRecord]) -> list[list[SourceRecord]]:
    clusters: list[list[SourceRecord]] = []

    by_email: dict[str, list[SourceRecord]] = {}
    unmatched: list[SourceRecord] = []

    for rec in records:
        if rec.parse_error:
            continue  # malformed source records contribute nothing to identity, but aren't fatal
        email = rec.match_keys.get("email")
        if email:
            by_email.setdefault(email, []).append(rec)
        else:
            unmatched.append(rec)

    for email, recs in by_email.items():
        clusters.extend(_split_on_name_divergence(recs))

    # Fallback matching for records with no email: name + phone
    for rec in unmatched:
        name, phone = rec.match_keys.get("name"), rec.match_keys.get("phone")
        placed = False
        if name and phone:
            for cluster in clusters:
                for other in cluster:
                    if other.match_keys.get("name") == name and other.match_keys.get("phone") == phone:
                        cluster.append(rec)
                        placed = True
                        break
                if placed:
                    break
        if not placed:
            clusters.append([rec])

    return clusters


def _split_on_name_divergence(recs: list[SourceRecord]) -> list[list[SourceRecord]]:
    """Edge case: a shared/generic email (family, role-based corporate inbox)
    showing up under clearly different names. Don't silently blend two
    people's experience and education -- split into separate clusters."""
    names = [r.match_keys.get("name") for r in recs if r.match_keys.get("name")]
    if len(names) < 2:
        return [recs]

    base = names[0]
    diverges = any(fuzz.token_sort_ratio(base, n) < NAME_SPLIT_THRESHOLD for n in names[1:])
    if not diverges:
        return [recs]

    groups: list[list[SourceRecord]] = []
    for rec in recs:
        name = rec.match_keys.get("name")
        placed = False
        for g in groups:
            g_name = next((r.match_keys.get("name") for r in g if r.match_keys.get("name")), None)
            if name and g_name and fuzz.token_sort_ratio(name, g_name) >= NAME_SPLIT_THRESHOLD:
                g.append(rec)
                placed = True
                break
        if not placed:
            groups.append([rec])

    if len(groups) > 1:
        shared_email = next((r.match_keys.get("email") for r in recs if r.match_keys.get("email")), None)
        for g in groups:
            for rec in g:
                rec.shared_email_with_others = shared_email
    return groups


def source_authority(source: str) -> float:
    if source in STRUCTURED_SOURCES:
        return 0.9
    if source == "github":
        return 0.7
    if source == "resume":
        return 0.6
    return 0.5  # notes / other free text


def resolve_fields(cluster: list[SourceRecord]) -> tuple[dict[str, list[FieldValue]], bool]:
    """Returns (field -> list of FieldValue contributing to that field, ordered
    winner-first), plus a bool flag for whether this cluster still carries
    divergent names (multiplex-email signal, surfaced for the caller to flag)."""

    by_field: dict[str, list[FieldValue]] = {}
    for rec in cluster:
        for fv in rec.fields:
            by_field.setdefault(fv.field, []).append(fv)

    resolved: dict[str, list[FieldValue]] = {}
    for field, candidates in by_field.items():
        if field in LIST_FIELDS:
            resolved[field] = _dedupe_list_field(candidates)
        else:
            resolved[field] = _rank_scalar_field(candidates)

    names = {r.match_keys.get("name") for r in cluster if r.match_keys.get("name")}
    multiplex = len(names) > 1 and any(
        fuzz.token_sort_ratio(a, b) < NAME_SPLIT_THRESHOLD for a in names for b in names if a != b
    )
    return resolved, multiplex


def _rank_scalar_field(candidates: list[FieldValue]) -> list[FieldValue]:
    def score(fv: FieldValue) -> float:
        authority = source_authority(fv.source)
        if fv.field in IDENTITY_FIELDS and fv.source in STRUCTURED_SOURCES:
            authority += 0.1  # structured sources preferred for identity fields specifically
        completeness = 1.0 - fv.normalization_penalty
        length_bonus = min(len(str(fv.value)), 50) / 1000  # tie-break toward more complete-looking values
        return authority * completeness + length_bonus

    return sorted(candidates, key=score, reverse=True)


def _dedupe_list_field(candidates: list[FieldValue]) -> list[FieldValue]:
    seen = set()
    out = []
    for fv in candidates:
        key = str(fv.value).strip().lower() if isinstance(fv.value, str) else str(fv.value)
        if key in seen:
            continue
        seen.add(key)
        out.append(fv)
    return out
