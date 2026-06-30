"""
Recruiter notes (.txt) -> SourceRecord list.

Unstructured, free prose. We don't attempt real NLP here -- regex/keyword
heuristics only, on purpose (see design doc scope cut: no ML-based parsing,
to avoid hallucinated fields). A heuristic that finds nothing just leaves
that field unset; it never guesses.

File format expected for the demo: one block per candidate, separated by a
blank line, first line "email: <address>" to anchor identity.
"""

from __future__ import annotations

import re

from ..models import SourceRecord
from ..normalize import normalize_email

KNOWN_SKILLS = [
    "python", "java", "javascript", "react", "node.js", "sql", "aws",
    "docker", "kubernetes", "machine learning", "tensorflow", "pytorch",
    "go", "rust", "c++", "django", "flask", "fastapi",
]

YEARS_EXP_RE = re.compile(r"(\d+(?:\.\d+)?)\s*\+?\s*years?", re.IGNORECASE)
COMPANY_RE = re.compile(r"(?:currently at|works? at|working at)\s+([A-Z][A-Za-z0-9&.,' ]+?)(?:[.,]|\s+as\b|$)", re.IGNORECASE)


def extract_notes(path: str) -> list[SourceRecord]:
    try:
        with open(path, encoding="utf-8") as f:
            content = f.read()
    except FileNotFoundError:
        return []

    blocks = [b.strip() for b in content.split("\n\n") if b.strip()]
    records = []
    for block in blocks:
        try:
            records.append(_parse_block(block))
        except Exception as e:
            records.append(SourceRecord(source="notes", parse_error=f"block_parse_error: {e}"))
    return records


def _parse_block(block: str) -> SourceRecord:
    rec = SourceRecord(source="notes")

    email_match = re.search(r"email:\s*([^\s]+)", block, re.IGNORECASE)
    email_norm = normalize_email(email_match.group(1)).value if email_match else None

    name_match = re.search(r"^(?:candidate:|name:)?\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)", block)
    name = name_match.group(1).strip() if name_match else None

    years_match = YEARS_EXP_RE.search(block)
    years = float(years_match.group(1)) if years_match else None

    company_match = COMPANY_RE.search(block)
    company = company_match.group(1).strip() if company_match else None

    found_skills = [s for s in KNOWN_SKILLS if re.search(rf"\b{re.escape(s)}\b", block, re.IGNORECASE)]

    title_match = re.search(r"(?:title|role):\s*([^\n,.]+)", block, re.IGNORECASE)
    headline = title_match.group(1).strip() if title_match else None

    if name:
        rec.add("full_name", name, "regex")
    if email_norm:
        rec.add("emails", email_norm, "regex")
    if years is not None:
        rec.add("years_experience", years, "regex")
    if company:
        rec.add("current_company", company, "regex")
    if headline:
        rec.add("headline", headline, "regex")
    for s in found_skills:
        rec.add("skills", s, "keyword_match")

    rec.match_keys = {"email": email_norm, "phone": None, "name": name}
    return rec
