"""
Core data shapes used across the pipeline.

Design note: extraction never produces the canonical record directly. Every
extractor emits a SourceRecord made of small (field, value, source, method)
tuples -- see the design doc, section 1. This keeps source-specific parsing
quirks (CSV column names, ATS JSON shape, GitHub API shape, free-text regex
heuristics) completely out of normalize/merge/confidence, which only ever
see this one common shape.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class FieldValue:
    """One (field, value, source, method) tuple, the atomic unit of provenance."""

    field: str          # canonical field path, e.g. "full_name", "phones", "skills"
    value: Any
    source: str          # "csv" | "ats_json" | "github" | "resume" | "notes" | "linkedin"
    method: str          # how it was obtained, e.g. "direct_field", "regex", "api"
    confidence: Optional[float] = None  # filled in by confidence.py, not extractors
    normalization_penalty: float = 0.0   # 0..1, set by normalize_pass.py when a value had to be guessed
    normalization_note: Optional[str] = None


@dataclass
class SourceRecord:
    """Everything one extractor produced for one candidate, from one source."""

    source: str
    fields: list[FieldValue] = field(default_factory=list)
    match_keys: dict[str, Optional[str]] = field(default_factory=dict)  # email/phone/name, normalized
    parse_error: Optional[str] = None  # set when this source was malformed/garbage but didn't crash the run
    shared_email_with_others: Optional[str] = None  # set when split out of a multiplex-email cluster

    def add(self, field_name: str, value: Any, method: str) -> None:
        if value in (None, "", [], {}):
            return
        self.fields.append(FieldValue(field=field_name, value=value, source=self.source, method=method))


@dataclass
class ProvenanceEntry:
    field: str
    source: str
    method: str
    rejected_values: list[dict] = field(default_factory=list)  # losing candidates kept, not discarded


@dataclass
class CandidateProfile:
    """The internal canonical record -- never mutated by the runtime config."""

    candidate_id: str
    full_name: Optional[str] = None
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    location: Optional[dict] = None
    links: Optional[dict] = None
    headline: Optional[str] = None
    years_experience: Optional[float] = None
    skills: list[dict] = field(default_factory=list)       # [{name, confidence, sources[]}]
    experience: list[dict] = field(default_factory=list)    # [{company, title, start, end, summary}]
    education: list[dict] = field(default_factory=list)     # [{institution, degree, field, end_year}]
    provenance: list[ProvenanceEntry] = field(default_factory=list)
    field_confidence: dict[str, float] = field(default_factory=dict)
    overall_confidence: Optional[float] = None
    shared_identifier_flag: Optional[str] = None  # set for the multiplex-email edge case
