"""
Runtime config projection layer. See design doc section 5.

The internal canonical record (default-schema dict) is never mutated here --
this only reads it and builds a *new* dict shaped by the config. Field
selection, renaming, per-field normalization overrides, and the on_missing
policy are all handled in this one place so validate.py always validates
against exactly what was requested.
"""

from __future__ import annotations

import re
from typing import Any


class ProjectionError(Exception):
    """Raised for a specific candidate when on_missing == 'error' and a
    required field is missing. Caught by the CLI per-candidate -- one
    candidate's strict config failure never halts the rest of the run."""


_TOKEN_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(\[(\d*)\])?$")


def get_path(obj: Any, path: str) -> Any:
    tokens = path.split(".")
    return _walk(obj, tokens)


def _walk(obj: Any, tokens: list[str]) -> Any:
    if not tokens:
        return obj
    tok, *rest = tokens
    m = _TOKEN_RE.match(tok)
    if not m:
        return None
    key, has_bracket, idx_str = m.group(1), m.group(2), m.group(3)

    current = obj.get(key) if isinstance(obj, dict) else None

    if not has_bracket:
        return _walk(current, rest)

    if current is None:
        current = []
    if idx_str == "":  # "skills[]" -> map remaining path over every item
        return [_walk(item, rest) for item in current]
    idx = int(idx_str)
    item = current[idx] if isinstance(current, list) and idx < len(current) else None
    return _walk(item, rest)


def _apply_normalize_override(value: Any, normalize: str | None) -> Any:
    if value is None or normalize is None:
        return value
    if normalize == "E.164":
        return value  # already E.164 from the internal normalization pass
    if normalize == "canonical":
        return value  # skill names are already canonicalized internally
    return value


def project_record(internal_record: dict, config: dict) -> dict:
    """Raises ProjectionError if on_missing == 'error' and a required field
    is missing for this specific record."""
    on_missing = config.get("on_missing", "null")
    include_confidence = config.get("include_confidence", False)
    include_provenance = config.get("include_provenance", False)

    out: dict = {}
    for field_spec in config.get("fields", []):
        out_key = field_spec["path"]
        source_path = field_spec.get("from", out_key)
        required = field_spec.get("required", False)

        value = get_path(internal_record, source_path)
        value = _apply_normalize_override(value, field_spec.get("normalize"))

        is_missing = value is None or value == [] or value == ""
        if is_missing:
            if required and on_missing == "error":
                raise ProjectionError(f"required field '{out_key}' missing (sourced from '{source_path}')")
            if on_missing == "omit":
                continue
            value = None  # 'null' policy (default)

        out[out_key] = value

    if include_confidence and "overall_confidence" in internal_record:
        out["overall_confidence"] = internal_record["overall_confidence"]
    if include_provenance and "provenance" in internal_record:
        out["provenance"] = internal_record["provenance"]

    return out
