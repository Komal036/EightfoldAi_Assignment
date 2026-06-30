# Multi-Source Candidate Data Transformer

Eightfold Engineering Intern Assignment — Stage 2 (Implementation)
Author: Komal Kumari (kumarikomal3434@gmail.com)

This implements the design described in `Komal Kumari_kumarikomal3434@gmail.com_Eightfold.pdf`
(Stage 1). Read that first for the *why*; this README is the *how to run it*.

## What's covered

- **Structured sources:** recruiter CSV export, ATS JSON blob (with deliberately
  mismatched field names, mapped explicitly — unmapped fields are dropped, not merged).
- **Unstructured sources:** GitHub profile (real public REST API, no auth), recruiter
  notes (.txt free text), resume files (.txt / .pdf / .docx).
- Normalization (E.164 phones, YYYY-MM dates with no fabricated months, ISO
  3166-1 alpha-2 countries, fuzzy-canonicalized skills).
- Identity resolution + conflict resolution with provenance (losing values
  kept, not discarded) and an explicit confidence formula.
- A runtime config / projection layer matching the brief's example shape
  (field selection, renaming, normalization overrides, `on_missing` policy).
- Edge cases: missing source, malformed source, conflicting values, shared/
  multiplex email (auto-split, cross-tagged), unmapped fields, garbage rows.
- 15 tests covering normalization, merge/split, projection, and an
  end-to-end run on the sample inputs.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate   # optional but recommended
pip install -r requirements.txt
```

## Run it (default schema)

```bash
python cli.py run \
  --csv sample_inputs/recruiters.csv \
  --ats-json sample_inputs/ats_export.json \
  --notes sample_inputs/notes_komal.txt \
  --resume sample_inputs/resume_sample.txt \
  --out output_default.json
```

This fetches each candidate's GitHub profile live where a `github` username
is present in the CSV (the sample uses `octocat`, GitHub's own public test
account, as a stand-in). Pass `--no-github` to skip live network calls.

## Run it (custom runtime config)

```bash
python cli.py run \
  --csv sample_inputs/recruiters.csv \
  --notes sample_inputs/notes_komal.txt \
  --config sample_config.json \
  --out output_custom.json \
  --no-github
```

`sample_config.json` mirrors the brief's example: renames `emails[0]` to
`primary_email`, projects `skills[].name` into a flat string array, and sets
`on_missing: "null"`. Try `on_missing: "error"` on a config with a `required`
field that's actually missing to see a candidate get a structured projection
error in stderr instead of a crash (the rest of the run still completes).

## Run the tests

```bash
python -m pytest tests/ -v
```

## Project layout

```
eightfold_transformer/
  models.py          # FieldValue, SourceRecord, CandidateProfile, ProvenanceEntry
  normalize.py        # per-type normalization rules
  normalize_pass.py    # applies normalize.py across one SourceRecord
  extractors/          # one thin module per source type
  merge.py             # identity resolution + conflict resolution
  confidence.py         # field_confidence = source_authority * completeness_factor
  pipeline.py            # orchestrates extract -> normalize -> merge -> confidence
  schema.py               # CandidateProfile -> default output schema
  project.py                # runtime config projection layer
  validate.py                 # output validation
cli.py                # thin CLI surface
sample_inputs/         # sample CSV / ATS JSON / notes / resume
sample_config.json      # example runtime config
tests/test_pipeline.py    # pytest suite
```

## Known limitations (deliberately descoped, see design doc section 6)

- Single-hop identity matching only (no multi-hop graph clustering).
- Resume parsing is regex/heuristic, not ML-based — trades some recall for
  zero hallucinated fields.
- LinkedIn is not implemented as a live source since there's no public,
  scraping-friendly API; the extractor pattern (see `github_source.py`) is
  directly reusable if a LinkedIn data source becomes available via an
  official partner API.

## Demo video

Record a ~2 minute screen capture running the two commands above end-to-end,
showing the default output and the custom-config output, and talk through
one decision you're proud of (e.g. the multiplex-email split, or the
explicit confidence formula) plus one edge case you handled.
