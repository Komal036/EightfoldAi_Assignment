#!/usr/bin/env python3
"""
Thin CLI -- the input/output surface required by the brief (lower priority
than the engine, per the instructions, but kept simple and explicit).

Usage:
    python cli.py run --csv sample_inputs/recruiters.csv \\
                       --ats-json sample_inputs/ats_export.json \\
                       --notes sample_inputs/notes_komal.txt \\
                       --resume sample_inputs/resume_sample.txt \\
                       --out output_default.json

    python cli.py run --csv sample_inputs/recruiters.csv \\
                       --notes sample_inputs/notes_komal.txt \\
                       --config sample_config.json \\
                       --out output_custom.json
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict

from eightfold_transformer.pipeline import run_pipeline
from eightfold_transformer.project import ProjectionError, project_record
from eightfold_transformer.schema import to_default_schema
from eightfold_transformer.validate import validate_against_config, validate_default_schema


def main():
    parser = argparse.ArgumentParser(description="Multi-Source Candidate Data Transformer")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="run the pipeline end-to-end")
    run_p.add_argument("--csv", help="path to recruiter CSV export")
    run_p.add_argument("--ats-json", help="path to ATS JSON blob")
    run_p.add_argument("--notes", help="path to recruiter notes .txt")
    run_p.add_argument("--resume", action="append", default=[], help="path to a resume file (repeatable)")
    run_p.add_argument("--config", help="path to a runtime output config JSON; omit for default schema")
    run_p.add_argument("--out", default="output.json", help="where to write the resulting JSON")
    run_p.add_argument("--no-github", action="store_true", help="skip live GitHub API calls")

    args = parser.parse_args()

    if not (args.csv or args.ats_json):
        print("error: at least one structured source (--csv or --ats-json) is required", file=sys.stderr)
        sys.exit(1)
    if not (args.notes or args.resume):
        print("error: at least one unstructured source (--notes or --resume) is required", file=sys.stderr)
        sys.exit(1)

    profiles, skipped = run_pipeline(
        csv_path=args.csv,
        ats_json_path=args.ats_json,
        notes_path=args.notes,
        resume_paths=args.resume,
        fetch_github=not args.no_github,
    )

    for s in skipped:
        print(f"[skipped] source={s.source} error={s.parse_error}", file=sys.stderr)

    default_records = [to_default_schema(p) for p in profiles]

    config = None
    if args.config:
        with open(args.config, encoding="utf-8") as f:
            config = json.load(f)

    output = []
    for rec in default_records:
        if config is None:
            errors = validate_default_schema(rec)
            if errors:
                print(f"[validation warning] candidate_id={rec['candidate_id']}: {errors}", file=sys.stderr)
            output.append(rec)
        else:
            try:
                projected = project_record(rec, config)
            except ProjectionError as e:
                print(f"[projection error] candidate_id={rec['candidate_id']}: {e}", file=sys.stderr)
                continue  # this candidate is dropped from a strict config's output, others proceed
            errors = validate_against_config(projected, config)
            if errors:
                print(f"[validation warning] candidate_id={rec['candidate_id']}: {errors}", file=sys.stderr)
            output.append(projected)

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, default=str)

    print(f"Wrote {len(output)} candidate record(s) to {args.out}")


if __name__ == "__main__":
    main()
