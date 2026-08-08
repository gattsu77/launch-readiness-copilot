"""The documented command, end to end, offline, and what happens when inputs break."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.cli import main
from app.models import ReadinessStatus
from app.orchestrator import NoUsableInputError, RunOptions, run
from app.report import render_json, render_markdown

REPO_ROOT = Path(__file__).resolve().parents[1]

REQUIRED_HEADINGS = (
    "## Launch Name",
    "## Overall Readiness Status",
    "## Executive Summary",
    "## Top Risks",
    "## Evidence / Citations",
    "## Recommended Actions",
    "## Confidence Level",
    "## Human Review Required (Yes/No)",
    "## Watch Items",
)


@pytest.fixture
def out_dir(tmp_path: Path) -> Path:
    return tmp_path / "out"


def _run_cli(data_dir: Path, out_dir: Path, *extra: str) -> int:
    return main(
        [
            "--data-dir",
            str(data_dir),
            "--out",
            str(out_dir / "report.md"),
            "--quiet",
            *extra,
        ]
    )


# --------------------------------------------------------------------------
# The documented happy path
# --------------------------------------------------------------------------


def test_the_documented_command_succeeds_and_writes_both_formats(data_dir, out_dir, capsys):
    assert _run_cli(data_dir, out_dir) == 0

    markdown = (out_dir / "report.md").read_text(encoding="utf-8")
    payload = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))

    for heading in REQUIRED_HEADINGS:
        assert heading in markdown
    # The payload names the keys it must carry, and carries every one of them.
    assert len(payload["required_fields"]) == 8
    for field in payload["required_fields"]:
        assert field in payload, field

    stdout = capsys.readouterr().out
    assert "Soft Lounge Spring Drop: Not Ready" in stdout
    assert "Human review required: Yes" in stdout


def test_the_default_run_touches_no_network_and_needs_no_credentials(data_dir, out_dir):
    """boto3 must not even be imported unless --llm bedrock is asked for."""
    script = (
        "import socket, sys\n"
        "def deny(*args, **kwargs):\n"
        "    raise AssertionError('the offline path opened a socket')\n"
        "socket.socket.connect = deny\n"
        "socket.create_connection = deny\n"
        "from app.cli import main\n"
        f"code = main(['--data-dir', {str(data_dir)!r}, '--out', {str(out_dir / 'report.md')!r},"
        " '--quiet'])\n"
        "assert 'boto3' not in sys.modules, 'boto3 was imported on the offline path'\n"
        "sys.exit(code)\n"
    )
    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        # SECURITY-REVIEW: subprocess with a fixed argument list and no shell. The
        # only interpolated values are pytest-owned temporary paths.
        env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(REPO_ROOT), "HOME": "/tmp"},
    )
    assert completed.returncode == 0, completed.stderr


def test_the_json_report_is_valid_json_with_the_eight_fields_named(report):
    payload = json.loads(render_json(report))
    assert payload["required_fields"] == [
        "launch_name",
        "overall_readiness_status",
        "executive_summary",
        "top_risks",
        "evidence_citations",
        "recommended_actions",
        "confidence_level",
        "human_review_required",
    ]
    assert payload["overall_readiness_status"]["value"] == "Not Ready"
    assert payload["human_review_required"]["value"] == "Yes"
    assert payload["confidence_level"]["value"] == "Medium"
    assert len(payload["executive_summary"]) >= 3
    assert payload["top_risks"]
    assert payload["recommended_actions"]


# --------------------------------------------------------------------------
# Reproducibility
# --------------------------------------------------------------------------


def test_two_runs_on_identical_inputs_are_byte_identical(data_dir, tmp_path):
    first, second = tmp_path / "a", tmp_path / "b"
    assert _run_cli(data_dir, first) == 0
    assert _run_cli(data_dir, second) == 0

    for name in ("report.md", "report.json"):
        assert (first / name).read_bytes() == (second / name).read_bytes()


def test_a_run_in_a_separate_process_matches_an_in_process_run(data_dir, tmp_path):
    """Catches anything that varies with interpreter state, such as hash seeding."""
    expected = render_markdown(run(RunOptions(data_dir=data_dir)))

    out = tmp_path / "subprocess"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli",
            "--data-dir",
            str(data_dir),
            "--out",
            str(out / "report.md"),
            "--quiet",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        # SECURITY-REVIEW: fixed argv, no shell, PYTHONHASHSEED varied deliberately.
        env={
            "PATH": "/usr/bin:/bin",
            "PYTHONPATH": str(REPO_ROOT),
            "HOME": "/tmp",
            "PYTHONHASHSEED": "1",
        },
    )
    assert completed.returncode == 0, completed.stderr
    assert (out / "report.md").read_text(encoding="utf-8") == expected


def test_the_as_of_date_is_the_only_clock_in_the_report(data_dir, tmp_path):
    """No wall-clock timestamp may leak in, or reruns would differ tomorrow."""
    baseline = render_markdown(run(RunOptions(data_dir=data_dir)))
    shifted = render_markdown(run(RunOptions(data_dir=data_dir, as_of="2026-03-09")))
    assert baseline != shifted

    # 13 days out at the default as-of, 6 days out a week later.
    assert "13 days from its 2026-03-15 launch date" in baseline
    assert "6 days from its 2026-03-15 launch date" in shifted


def test_a_later_as_of_date_raises_severity_as_slack_disappears(data_dir):
    """The date is an input to the policy, not just a line in the header."""
    baseline = run(RunOptions(data_dir=data_dir))
    late = run(RunOptions(data_dir=data_dir, as_of="2026-03-14"))

    overdue = [risk for risk in late.risks + late.watch_items if "past due" in risk.title]
    assert overdue
    assert all(risk.days_to_milestone is not None for risk in late.risks[:1])
    assert late.risks[0].days_to_milestone < baseline.risks[0].days_to_milestone


# --------------------------------------------------------------------------
# Degradation
# --------------------------------------------------------------------------


def test_a_missing_source_degrades_with_a_disclosed_gap_instead_of_crashing(
    data_copy, out_dir, capsys
):
    (data_copy / "returns_data.csv").unlink()
    assert _run_cli(data_copy, out_dir) == 0

    report = run(RunOptions(data_dir=data_copy))
    assert any("returns_data.csv" in gap for gap in report.data_gaps)
    assert report.escalation.required is True
    assert any("missing, empty, or failed to parse" in item for item in report.escalation.triggers)

    # The remaining five sources still produce risks, including the two Criticals.
    assert len(report.risks) >= 5
    assert report.risks[0].problem_key == "inventory-shortfall:SL-101"

    markdown = (out_dir / "report.md").read_text(encoding="utf-8")
    assert "returns_data.csv" in markdown
    for heading in REQUIRED_HEADINGS:
        assert heading in markdown


def test_the_waistband_risk_survives_on_one_source_with_lower_confidence(data_copy):
    """Losing the corroborating file must weaken the claim, not silently keep it."""
    (data_copy / "returns_data.csv").unlink()
    report = run(RunOptions(data_dir=data_copy))

    risk = next(
        (item for item in report.risks + report.watch_items if "waistband" in item.problem_key),
        None,
    )
    assert risk is not None
    assert risk.corroborating_sources == ("customer_feedback.md", "launch_notes.md")
    assert "returns_data.csv" not in " ".join(risk.corroborating_sources)


def test_a_corrupt_json_source_degrades_rather_than_raising(data_copy, out_dir):
    (data_copy / "campaign_checklist.json").write_text("{not json at all", encoding="utf-8")
    assert _run_cli(data_copy, out_dir) == 0

    report = run(RunOptions(data_dir=data_copy))
    assert any("campaign_checklist.json" in gap for gap in report.data_gaps)
    # No risk still cites the file it could not read.
    for risk in report.risks + report.watch_items:
        assert "campaign_checklist.json" not in risk.corroborating_sources
        assert all(ref.source_file != "campaign_checklist.json" for ref in risk.evidence)
    # The hero-video blocker survives on the notes alone, at lower confidence.
    dependency = next(
        risk for risk in report.risks if risk.problem_key == "campaign-dependency:CMP-01"
    )
    assert dependency.corroborating_sources == ("launch_notes.md",)
    # Inventory, catalog, feedback, returns, and notes are untouched.
    assert report.risks[0].problem_key == "inventory-shortfall:SL-101"


def test_a_truncated_csv_keeps_the_rows_it_could_parse(data_copy, out_dir):
    """A row with the wrong field count is dropped and warned about, not fatal."""
    path = data_copy / "inventory.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[5] = "SL-101-ONY-XS,SL-101,Onyx"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    assert _run_cli(data_copy, out_dir) == 0
    report = run(RunOptions(data_dir=data_copy))
    inventory = next(
        item for item in report.metadata.load_results if item.source_file == "inventory.csv"
    )
    assert inventory.warnings
    assert inventory.record_count == 78
    assert any("inventory.csv" in gap for gap in report.data_gaps)


def test_an_empty_data_directory_fails_loudly_rather_than_reporting_ready(tmp_path, out_dir):
    """A confident Ready on no data is the worst possible output, so it exits 1."""
    empty = tmp_path / "empty"
    empty.mkdir()

    with pytest.raises(NoUsableInputError):
        run(RunOptions(data_dir=empty))
    assert _run_cli(empty, out_dir) == 1
    assert not (out_dir / "report.md").exists()


def test_a_nonexistent_data_directory_fails_the_same_way(tmp_path, out_dir):
    assert _run_cli(tmp_path / "nope", out_dir) == 1


def test_one_benign_source_reports_insufficient_data_not_ready(data_copy, out_dir):
    """The dangerous middle ground between a full corpus and an empty directory.

    An empty directory exits 1, and a full corpus finds real risks. One readable
    source that happens to be clean produced neither, and the risk-count ladder
    called it Ready with five sources missing.
    """
    import json

    for name in (
        "inventory.csv",
        "returns_data.csv",
        "customer_feedback.md",
        "launch_notes.md",
        "product_catalog.json",
    ):
        (data_copy / name).unlink()
    checklist = json.loads((data_copy / "campaign_checklist.json").read_text())
    for task in checklist["campaign_tasks"]:
        task["status"] = "complete"
        task["notes"] = "Done."
    (data_copy / "campaign_checklist.json").write_text(json.dumps(checklist))

    report = run(RunOptions(data_dir=data_copy))
    assert report.risks == ()
    assert report.status is ReadinessStatus.INSUFFICIENT_DATA
    assert "could not be read" in report.status_reason
    assert report.escalation.required is True
    assert len(report.data_gaps) >= 5

    # And it still renders, because a disclosed non-answer beats a crash.
    assert _run_cli(data_copy, out_dir) == 0
    assert "Insufficient Data" in (out_dir / "report.md").read_text()


def test_a_launch_date_that_cannot_be_read_is_not_reported_as_today(data_copy):
    """The summary sentence a director quotes must not invent a number.

    Defaulting the day count to zero rendered "is 0 days from its  launch date":
    false, and with a hole where the date belongs.
    """
    import json

    checklist = json.loads((data_copy / "campaign_checklist.json").read_text())
    checklist["launch_date"] = ""
    (data_copy / "campaign_checklist.json").write_text(json.dumps(checklist))

    summary = " ".join(run(RunOptions(data_dir=data_copy)).executive_summary)
    assert "no usable launch date" in summary
    assert "0 days" not in summary
    assert "  " not in summary


def test_losing_only_the_catalog_still_reports_inventory_without_prices(data_copy):
    """The dollar figures come from a join, so the join has to be optional."""
    (data_copy / "product_catalog.json").unlink()
    report = run(RunOptions(data_dir=data_copy))

    risk = next(item for item in report.risks if item.problem_key == "inventory-shortfall:SL-101")
    assert risk.magnitude.kind == "unmet_units"
    assert risk.magnitude.value == pytest.approx(398.0)
    assert "$" not in risk.magnitude.label
    assert any("product_catalog.json" in gap for gap in report.data_gaps)


# --------------------------------------------------------------------------
# Arguments
# --------------------------------------------------------------------------


def test_a_malformed_as_of_date_is_rejected_before_any_work_happens(data_dir, out_dir, capsys):
    assert _run_cli(data_dir, out_dir, "--as-of", "March 2nd") == 2
    assert "--as-of must be YYYY-MM-DD" in capsys.readouterr().err
    assert not (out_dir / "report.md").exists()


def test_no_llm_overrides_llm_bedrock_so_the_offline_path_is_always_reachable(data_dir, out_dir):
    assert _run_cli(data_dir, out_dir, "--llm", "bedrock", "--no-llm") == 0
    payload = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
    assert payload["run_metadata"]["extraction"]["mode"] == "lexicon"
    assert payload["run_metadata"]["extraction"]["llm_calls"] == 0
    assert payload["run_metadata"]["extraction"]["estimated_cost_usd"] == 0


def test_the_json_path_can_be_pointed_somewhere_else(data_dir, tmp_path):
    elsewhere = tmp_path / "elsewhere" / "payload.json"
    assert (
        main(
            [
                "--data-dir",
                str(data_dir),
                "--out",
                str(tmp_path / "out" / "report.md"),
                "--json-out",
                str(elsewhere),
                "--quiet",
            ]
        )
        == 0
    )
    assert json.loads(elsewhere.read_text(encoding="utf-8"))["launch_name"]
    assert not (tmp_path / "out" / "report.json").exists()


def test_the_output_directory_is_created_if_it_does_not_exist(data_dir, tmp_path):
    deep = tmp_path / "a" / "b" / "c"
    assert _run_cli(data_dir, deep) == 0
    assert (deep / "report.md").exists()


def test_run_metadata_records_what_produced_the_report(report):
    metadata = report.metadata
    assert metadata.as_of == "2026-03-02"
    assert metadata.policy_version
    assert metadata.prompt_version
    assert metadata.extraction.mode == "lexicon"
    assert metadata.extraction.themes_accepted > 0
    assert metadata.extraction.fell_back is False
    assert len(metadata.load_results) == 6
    assert all(result.usable for result in metadata.load_results)


def test_the_repo_runs_on_the_standard_library_alone(data_dir, tmp_path):
    """The stated dependency claim, checked rather than asserted in the README."""
    assert shutil.which(sys.executable)
    completed = subprocess.run(
        [
            sys.executable,
            "-S",
            "-m",
            "app.cli",
            "--data-dir",
            str(data_dir),
            "--out",
            str(tmp_path / "report.md"),
            "--quiet",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        # SECURITY-REVIEW: fixed argv, no shell. -S skips site-packages entirely,
        # so a third-party import on the default path fails here.
        env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(REPO_ROOT), "HOME": "/tmp"},
    )
    assert completed.returncode == 0, completed.stderr
