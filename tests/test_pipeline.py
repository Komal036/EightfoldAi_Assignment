"""
Run with: pytest tests/ -v
(or: python -m pytest tests/ -v)
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from eightfold_transformer.merge import cluster_records, resolve_fields
from eightfold_transformer.models import SourceRecord
from eightfold_transformer.normalize import (
    canonicalize_skill,
    normalize_date,
    normalize_phone,
)
from eightfold_transformer.project import get_path, project_record, ProjectionError
from eightfold_transformer.schema import to_default_schema
from eightfold_transformer.pipeline import run_pipeline


SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "..", "sample_inputs")


# ---------- normalize.py ----------

def test_phone_e164():
    result = normalize_phone("+91 98765 43210")
    assert result.value == "+919876543210"


def test_phone_unconfirmed_country_falls_back_with_penalty():
    result = normalize_phone("12345")  # too short/ambiguous to confirm a country
    assert result.confidence_penalty > 0


def test_date_year_only_keeps_month_null_not_fabricated():
    result = normalize_date("2023")
    assert result.value == "2023"
    assert "-" not in result.value  # never silently appended "-01"


def test_date_month_year_parses():
    result = normalize_date("Jan 2023")
    assert result.value == "2023-01"


def test_skill_fuzzy_collapse():
    known = ["python"]
    result = canonicalize_skill("Python3", known)
    assert result.value == "python"


# ---------- merge.py: identity resolution ----------

def test_records_with_same_email_cluster_together():
    a = SourceRecord(source="csv", match_keys={"email": "a@x.com", "name": "Jane Doe", "phone": None})
    b = SourceRecord(source="ats_json", match_keys={"email": "a@x.com", "name": "Jane Doe", "phone": None})
    clusters = cluster_records([a, b])
    assert len(clusters) == 1
    assert len(clusters[0]) == 2


def test_multiplex_email_with_divergent_names_splits():
    a = SourceRecord(source="csv", match_keys={"email": "shared@corp.com", "name": "Priya Mehta", "phone": None})
    b = SourceRecord(source="ats_json", match_keys={"email": "shared@corp.com", "name": "Rahul Verma", "phone": None})
    clusters = cluster_records([a, b])
    assert len(clusters) == 2, "sharply different names on one email must not be auto-merged"


def test_malformed_record_excluded_from_clustering_but_does_not_crash():
    bad = SourceRecord(source="ats_json", parse_error="row_error: boom")
    good = SourceRecord(source="csv", match_keys={"email": "ok@x.com", "name": "Ok Person", "phone": None})
    clusters = cluster_records([bad, good])
    assert len(clusters) == 1
    assert len(clusters[0]) == 1


# ---------- merge.py: conflict resolution ----------

def test_structured_source_wins_identity_field_over_unstructured():
    structured = SourceRecord(source="csv")
    structured.add("full_name", "Komal Kumari", "direct_field")
    unstructured = SourceRecord(source="resume")
    unstructured.add("full_name", "K. Kumari", "regex")
    resolved, _ = resolve_fields([structured, unstructured])
    assert resolved["full_name"][0].source == "csv"


# ---------- project.py: runtime config projection ----------

def test_get_path_simple_and_index():
    obj = {"emails": ["a@x.com", "b@x.com"]}
    assert get_path(obj, "emails[0]") == "a@x.com"


def test_get_path_map_over_list():
    obj = {"skills": [{"name": "python"}, {"name": "sql"}]}
    assert get_path(obj, "skills[].name") == ["python", "sql"]


def test_project_record_applies_rename_and_required():
    internal = {"full_name": "Jane Doe", "emails": ["jane@x.com"]}
    config = {
        "fields": [
            {"path": "full_name", "required": True},
            {"path": "primary_email", "from": "emails[0]", "required": True},
        ],
        "on_missing": "null",
    }
    out = project_record(internal, config)
    assert out == {"full_name": "Jane Doe", "primary_email": "jane@x.com"}


def test_project_record_error_policy_raises_for_missing_required_field():
    internal = {"full_name": "Jane Doe", "emails": []}
    config = {
        "fields": [{"path": "primary_email", "from": "emails[0]", "required": True}],
        "on_missing": "error",
    }
    try:
        project_record(internal, config)
        assert False, "expected ProjectionError"
    except ProjectionError:
        pass


def test_project_record_omit_policy_drops_missing_keys():
    internal = {"full_name": "Jane Doe", "emails": []}
    config = {
        "fields": [{"path": "primary_email", "from": "emails[0]"}],
        "on_missing": "omit",
    }
    out = project_record(internal, config)
    assert "primary_email" not in out


# ---------- end-to-end (gold-ish) ----------

def test_pipeline_end_to_end_on_sample_inputs():
    profiles, skipped = run_pipeline(
        csv_path=os.path.join(SAMPLE_DIR, "recruiters.csv"),
        ats_json_path=os.path.join(SAMPLE_DIR, "ats_export.json"),
        notes_path=os.path.join(SAMPLE_DIR, "notes_komal.txt"),
        resume_paths=[os.path.join(SAMPLE_DIR, "resume_sample.txt")],
        fetch_github=False,  # keep this test network-independent
    )
    names = {p.full_name for p in profiles}
    assert "Komal Kumari" in names
    assert "Ananya Singh" in names
    # the multiplex-email row must produce two distinct candidates, not one merged one
    assert "Priya Mehta" in names and "Rahul Verma" in names

    komal = next(p for p in profiles if p.full_name == "Komal Kumari")
    record = to_default_schema(komal)
    assert record["emails"] == ["kumarikomal3434@gmail.com"]
    assert record["overall_confidence"] is not None
    assert any(s["name"] == "python" for s in record["skills"])


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-v"]))
