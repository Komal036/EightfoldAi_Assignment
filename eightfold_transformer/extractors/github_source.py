"""
GitHub profile URL -> SourceRecord.

Unstructured source: a public REST API (no auth needed for basic profile
data). GitHub usernames are sourced from a structured record's
github_username field (see csv_source/ats_json_source) so the resulting
SourceRecord can carry forward the same match_keys (email/name) the rest of
that candidate's data uses -- a profile URL alone has no email to match on.

Network failures, rate limiting, and unknown usernames are all "missing
source" cases: log and move on, never crash the run.
"""

from __future__ import annotations

import urllib.error
import urllib.request
import json

GITHUB_API = "https://api.github.com/users/{username}"
GITHUB_REPOS_API = "https://api.github.com/users/{username}/repos?per_page=100"

from ..models import SourceRecord


def extract_github(username: str, match_keys: dict) -> SourceRecord:
    rec = SourceRecord(source="github", match_keys=dict(match_keys))
    if not username:
        rec.parse_error = "no_username_provided"
        return rec

    try:
        profile = _get_json(GITHUB_API.format(username=username))
    except Exception as e:
        rec.parse_error = f"github_fetch_failed: {e}"
        return rec  # missing/garbage source -- degrade gracefully, don't crash

    if profile.get("name"):
        rec.add("full_name", profile["name"], "api")
    if profile.get("bio"):
        rec.add("headline", profile["bio"], "api")
    if profile.get("blog"):
        rec.add("links.portfolio", profile["blog"], "api")
    rec.add("links.github", f"https://github.com/{username}", "api")
    if profile.get("location"):
        rec.add("location.raw", profile["location"], "api")

    try:
        repos = _get_json(GITHUB_REPOS_API.format(username=username))
        langs = {r["language"] for r in repos if r.get("language")}
        for lang in langs:
            rec.add("skills", lang, "api_inferred")
    except Exception:
        pass  # repo languages are a nice-to-have; never let this fail the profile fetch

    return rec


def _get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "eightfold-transformer-demo"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read().decode("utf-8"))
