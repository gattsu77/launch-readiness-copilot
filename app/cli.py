"""Command-line entry point. Argument parsing and exit codes only.

    python -m app.cli --data-dir data --out out/report.md

Runs with no credentials and no network by default.
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

from app.orchestrator import NoUsableInputError, RunOptions, run
from app.policy import DEFAULT_AS_OF, DEFAULT_BEDROCK_MODEL_ID
from app.report import render_json, render_markdown


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description=(
            "Produce an evidence-cited Launch Readiness Report from the local launch files."
        ),
    )
    parser.add_argument(
        "--data-dir",
        default="data",
        help="directory holding the launch source files (default: data)",
    )
    parser.add_argument(
        "--out",
        default="out/report.md",
        help=(
            "path for the markdown report; the JSON report is written alongside it with a "
            ".json suffix (default: out/report.md)"
        ),
    )
    parser.add_argument(
        "--json-out",
        default=None,
        help="explicit path for the JSON report (default: --out with a .json suffix)",
    )
    parser.add_argument(
        "--as-of",
        default=DEFAULT_AS_OF,
        help=(
            f"assessment date in YYYY-MM-DD form (default: {DEFAULT_AS_OF}, the latest dated "
            f"note in the source data). Fixed rather than wall-clock so runs are reproducible."
        ),
    )
    parser.add_argument(
        "--llm",
        choices=("none", "bedrock"),
        default="none",
        help="extraction backend (default: none, the offline lexicon)",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="force the offline lexicon extractor, overriding --llm",
    )
    parser.add_argument(
        "--bedrock-model-id",
        default=None,
        help=(
            f"Bedrock model ID; also settable via BEDROCK_MODEL_ID "
            f"(default: {DEFAULT_BEDROCK_MODEL_ID})"
        ),
    )
    parser.add_argument(
        "--bedrock-region",
        default=None,
        help="Bedrock region; also settable via BEDROCK_REGION or AWS_REGION",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="bypass the LLM response cache (has no effect in offline mode)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="suppress progress logging on stderr",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    logging.basicConfig(
        level=logging.ERROR if args.quiet else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    try:
        date.fromisoformat(args.as_of)
    except ValueError:
        print(f"error: --as-of must be YYYY-MM-DD, got {args.as_of!r}", file=sys.stderr)
        return 2

    options = RunOptions(
        data_dir=Path(args.data_dir),
        as_of=args.as_of,
        llm="none" if args.no_llm else args.llm,
        bedrock_model_id=args.bedrock_model_id,
        bedrock_region=args.bedrock_region,
        use_cache=not args.no_cache,
    )

    try:
        report = run(options)
    except NoUsableInputError as exc:
        # The only hard failure: nothing usable was read at all.
        print(f"error: {exc}", file=sys.stderr)
        return 1

    markdown_path = Path(args.out)
    json_path = Path(args.json_out) if args.json_out else markdown_path.with_suffix(".json")

    try:
        # SECURITY-REVIEW: writes to an operator-supplied output path. Parent
        # directories are created but the path is not otherwise interpreted, and no
        # input file content is used to build it.
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        markdown_path.write_text(render_markdown(report), encoding="utf-8")
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(render_json(report), encoding="utf-8")
    except OSError as exc:
        print(f"error: could not write report output: {exc.strerror}", file=sys.stderr)
        return 1

    print(f"{report.launch_name}: {report.status.label}")
    print(f"  Confidence: {report.confidence.level.label}")
    print(f"  Human review required: {'Yes' if report.escalation.required else 'No'}")
    print(f"  Top risks: {len(report.risks)} (watch items: {len(report.watch_items)})")
    print(f"  Markdown: {markdown_path}")
    print(f"  JSON:     {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
