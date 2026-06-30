"""
Validates output JSON before it's returned. Deliberately simple/explicit
rather than a full JSON-Schema engine, so it's easy to read and reason about
in the demo video.
"""

from __future__ import annotations

DEFAULT_SCHEMA_TYPES = {
    "candidate_id": str,
    "full_name": (str, type(None)),
    "emails": list,
    "phones": list,
    "skills": list,
    "experience": list,
    "education": list,
    "provenance": list,
    "overall_confidence": (float, int, type(None)),
}


def validate_default_schema(record: dict) -> list[str]:
    errors = []
    for field, expected_type in DEFAULT_SCHEMA_TYPES.items():
        if field not in record:
            errors.append(f"missing required key: {field}")
            continue
        if not isinstance(record[field], expected_type):
            errors.append(f"{field}: expected {expected_type}, got {type(record[field])}")
    return errors


def validate_against_config(record: dict, config: dict) -> list[str]:
    """Confirms the projected record actually matches what the config asked
    for: every non-omitted field present, required fields not null unless
    on_missing == 'null' was explicitly requested."""
    errors = []
    on_missing = config.get("on_missing", "null")
    for field_spec in config.get("fields", []):
        key = field_spec["path"]
        required = field_spec.get("required", False)
        if key not in record:
            if on_missing != "omit":
                errors.append(f"expected key '{key}' present in projected output")
            continue
        if required and record[key] is None and on_missing != "null":
            errors.append(f"required field '{key}' is null but on_missing policy is '{on_missing}'")
    return errors
