"""
Resume file(s) (PDF / DOCX / TXT) -> SourceRecord.

Unstructured. Text extraction only, then the same regex/keyword heuristics
as notes_source -- deliberately not an ML resume parser (design doc scope
cut: avoids hallucinated fields, trades some recall for zero invented data).

A resume with no extractable email still produces a record (so name/skills
aren't thrown away); it just won't have a usable match key, and merge.py's
identity resolution will leave it unmatched rather than guessing who it
belongs to.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..models import SourceRecord
from ..normalize import normalize_email
from .notes_source import COMPANY_RE, KNOWN_SKILLS, YEARS_EXP_RE

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
NAME_LIKE_RE = re.compile(r"^[A-Z][a-zA-Z'.-]+(?:\s+[A-Z][a-zA-Z'.-]+){1,2}$")


def extract_resume(path: str) -> SourceRecord:
    rec = SourceRecord(source="resume")
    p = Path(path)
    if not p.exists():
        rec.parse_error = "file_not_found"
        return rec

    try:
        text = _extract_text(p)
    except Exception as e:
        rec.parse_error = f"resume_parse_failed: {e}"
        return rec

    if not text or not text.strip():
        rec.parse_error = "empty_or_unreadable_resume"
        return rec

    email_match = EMAIL_RE.search(text)
    email_norm = normalize_email(email_match.group(0)).value if email_match else None

    name = None
    for line in text.splitlines()[:8]:  # name is almost always near the top
        line = line.strip()
        if NAME_LIKE_RE.match(line):
            name = line
            break

    years_match = YEARS_EXP_RE.search(text)
    years = float(years_match.group(1)) if years_match else None

    company_match = COMPANY_RE.search(text)
    company = company_match.group(1).strip() if company_match else None

    found_skills = [s for s in KNOWN_SKILLS if re.search(rf"\b{re.escape(s)}\b", text, re.IGNORECASE)]

    education = _extract_education(text)

    if name:
        rec.add("full_name", name, "regex")
    if email_norm:
        rec.add("emails", email_norm, "regex")
    if years is not None:
        rec.add("years_experience", years, "regex")
    if company:
        rec.add("current_company", company, "regex")
    for s in found_skills:
        rec.add("skills", s, "keyword_match")
    for edu in education:
        rec.add("education", edu, "regex")

    rec.match_keys = {"email": email_norm, "phone": None, "name": name}
    return rec


def _extract_text(p: Path) -> str:
    suffix = p.suffix.lower()
    if suffix == ".txt":
        return p.read_text(encoding="utf-8", errors="ignore")
    if suffix == ".pdf":
        import pdfplumber
        with pdfplumber.open(p) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    if suffix == ".docx":
        import docx
        d = docx.Document(str(p))
        return "\n".join(para.text for para in d.paragraphs)
    raise ValueError(f"unsupported resume format: {suffix}")


DEGREE_RE = re.compile(
    r"\b(B\.?Tech|M\.?Tech|B\.?E\.?|M\.?S\.?|B\.?S\.?|Bachelor[s']?|Master[s']?|Ph\.?D)\b"
    r"[^\n,]{0,40}?(?:in)?\s*([A-Za-z &]{3,40})?,?\s*([A-Z][A-Za-z .&]{3,60})?",
    re.IGNORECASE,
)


def _extract_education(text: str) -> list[dict]:
    out = []
    for m in DEGREE_RE.finditer(text):
        degree = m.group(1)
        field_ = (m.group(2) or "").strip() or None
        institution = (m.group(3) or "").strip() or None
        if institution or field_:
            out.append({"institution": institution, "degree": degree, "field": field_, "end_year": None})
    return out[:5]  # cap to avoid noisy over-matching on long documents
