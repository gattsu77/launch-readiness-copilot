"""Every citation in the report resolves to the bytes it claims to quote.

This is the test that makes the report trustworthy: it re-reads the source files
and confirms each locator points at a real record and each excerpt appears in it.
A hallucinated or stale citation fails here rather than in a launch meeting.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pytest

from app.loaders import load_file
from app.report.json_renderer import render_json


@pytest.fixture(scope="session")
def raw(data_dir: Path) -> dict[str, object]:
    """The source files, re-read independently of the loader layer under test."""
    with (data_dir / "inventory.csv").open(encoding="utf-8") as handle:
        inventory = list(csv.DictReader(handle))
    with (data_dir / "returns_data.csv").open(encoding="utf-8") as handle:
        returns = list(csv.DictReader(handle))
    return {
        "inventory.csv": inventory,
        "returns_data.csv": returns,
        "product_catalog.json": json.loads(
            (data_dir / "product_catalog.json").read_text(encoding="utf-8")
        ),
        "campaign_checklist.json": json.loads(
            (data_dir / "campaign_checklist.json").read_text(encoding="utf-8")
        ),
        "customer_feedback.md": (data_dir / "customer_feedback.md").read_text(encoding="utf-8"),
        "launch_notes.md": (data_dir / "launch_notes.md").read_text(encoding="utf-8"),
    }


def _squash(text: str) -> str:
    """Collapse whitespace, so a line-wrapped source still matches its quote."""
    return " ".join(text.split())


def _quoted_fragments(excerpt: str) -> list[str]:
    """Fragments the report presents as verbatim, in either quote style.

    The single-quote pattern requires a non-word character on each side so
    possessives such as ``Ops's`` are not mistaken for quote delimiters.
    """
    fragments = re.findall(r'"([^"]{3,})"', excerpt)
    fragments += re.findall(r"(?<![A-Za-z0-9])'([^']{3,})'(?![A-Za-z0-9])", excerpt)
    return [fragment.strip() for fragment in fragments if fragment.strip()]


def _all_evidence(report):
    for risk in report.risks + report.watch_items:
        for ref in risk.evidence:
            yield risk.risk_id, ref
    for contradiction in report.contradictions:
        for ref in contradiction.evidence:
            yield contradiction.topic, ref


def _resolve(ref, raw: dict[str, object], data_dir: Path) -> str:
    """Return the source text the locator addresses, or raise AssertionError."""
    locator = ref.locator

    if ref.source_file in ("inventory.csv", "returns_data.csv"):
        rows = raw[ref.source_file]
        assert locator.startswith("row "), locator
        index = int(locator.split()[1].rstrip(","))
        assert 1 <= index <= len(rows), f"{locator} out of range for {ref.source_file}"
        row = rows[index - 1]
        # A row locator also names its primary key so a reader can find it by eye;
        # the key has to match the row the index lands on, or the citation is stale.
        if "SKU " in locator:
            assert row["sku"] == locator.split("SKU ")[1].strip(), locator
        elif "RTN-" in locator:
            assert row["return_id"] == locator.split(", ")[1].strip(), locator
        return " ".join(row.values())

    if ref.source_file in ("product_catalog.json", "campaign_checklist.json"):
        document = raw[ref.source_file]
        if locator.startswith("task "):
            task_id = locator.split(maxsplit=1)[1]
            tasks = [
                item for item in document["campaign_tasks"] if item["task_id"] == task_id
            ]
            assert tasks, f"no task {task_id}"
            return json.dumps(tasks[0])
        if locator.startswith("products["):
            head, _, field = locator.partition("].")
            index = int(head[len("products[") :])
            products = document["products"]
            assert 0 <= index < len(products), locator
            product = products[index]
            if not field:
                return json.dumps(product)
            assert field in product, f"{locator} names a field that does not exist"
            return json.dumps(product[field])
        if locator in document:
            return json.dumps(document[locator])
        raise AssertionError(f"unresolvable locator {locator!r} in {ref.source_file}")

    # Markdown locators are resolved through the loader, which owns segmentation.
    payload = load_file(data_dir / ref.source_file).payload
    records = {
        record.locator: record.text
        for record in (*payload.reviews, *payload.note_bullets)
    }
    assert locator in records, f"unresolvable locator {locator!r} in {ref.source_file}"
    return records[locator]


def test_the_report_cites_at_least_one_of_every_source(report):
    cited = {ref.source_file for _, ref in _all_evidence(report)}
    assert cited == {
        "inventory.csv",
        "product_catalog.json",
        "customer_feedback.md",
        "returns_data.csv",
        "campaign_checklist.json",
        "launch_notes.md",
    }


def test_every_locator_resolves_to_a_real_record(report, raw, data_dir):
    unresolved: list[str] = []
    for owner, ref in _all_evidence(report):
        try:
            _resolve(ref, raw, data_dir)
        except AssertionError as error:
            unresolved.append(f"{owner}: {error}")
    assert unresolved == []


def test_every_markdown_excerpt_is_a_verbatim_span_of_the_record(report, raw, data_dir):
    """The prose sources are quoted, so the quote has to be the text.

    This is the check that would catch a paraphrase presented as evidence.
    """
    checked = 0
    ungrounded: list[str] = []
    for owner, ref in _all_evidence(report):
        if not ref.source_file.endswith(".md"):
            continue
        checked += 1
        source_text = _squash(_resolve(ref, raw, data_dir))
        if _squash(ref.excerpt) not in source_text:
            ungrounded.append(f"{owner} / {ref.locator}: {ref.excerpt!r}")
    assert ungrounded == []
    assert checked >= 15


def test_every_quoted_fragment_appears_in_the_record_it_cites(report, raw, data_dir):
    """Structured sources are summarised, but anything in quotes must be literal."""
    checked = 0
    ungrounded: list[str] = []
    for owner, ref in _all_evidence(report):
        source_text = _squash(_resolve(ref, raw, data_dir))
        for fragment in _quoted_fragments(ref.excerpt):
            checked += 1
            if _squash(fragment) not in source_text:
                ungrounded.append(f"{owner} / {ref.locator}: {fragment!r}")
    assert ungrounded == []
    assert checked >= 10


def test_computed_evidence_carries_its_inputs(report):
    """A derived number is only checkable if the report shows what produced it."""
    computed = [ref for _, ref in _all_evidence(report) if ref.values]
    assert computed

    for ref in computed:
        assert ref.source_file
        for key, value in ref.values.items():
            assert key
            assert isinstance(value, (int, float, str, bool))

    sl101 = [
        ref
        for ref in computed
        if ref.source_file == "inventory.csv" and "SL-101-SAB-2X" in ref.locator
    ]
    assert sl101
    values = sl101[0].values
    assert values["units_available"] == 17
    assert values["units_incoming"] == 6
    assert values["expected_launch_week_demand"] == 87
    assert values["unmet_units_with_incoming"] == 64
    assert values["unmet_demand_usd"] == pytest.approx(64 * 78.0)
    assert values["coverage_with_incoming"] == pytest.approx(23 / 87, abs=1e-4)


def test_no_excerpt_is_empty_or_a_placeholder(report):
    for owner, ref in _all_evidence(report):
        assert ref.excerpt.strip(), owner
        assert "TODO" not in ref.excerpt
        assert "..." not in ref.excerpt.replace("…", "")


def test_every_risk_cites_something(report):
    for risk in report.risks + report.watch_items:
        assert risk.evidence, risk.risk_id


def test_multi_source_risks_cite_each_source_they_claim(report):
    for risk in report.risks + report.watch_items:
        cited = {ref.source_file for ref in risk.evidence}
        assert set(risk.corroborating_sources) <= cited, risk.risk_id


def test_the_json_rendering_preserves_every_citation(report):
    payload = json.loads(render_json(report))
    rendered = sum(len(risk["evidence"]) for risk in payload["top_risks"])
    rendered += sum(len(risk["evidence"]) for risk in payload["watch_items"])
    expected = sum(len(risk.evidence) for risk in report.risks + report.watch_items)
    assert rendered == expected

    first = payload["top_risks"][0]["evidence"][0]
    assert set(first) == {"source_file", "locator", "excerpt", "values"}

    # The dedicated citations block covers the same ground, keyed by risk.
    by_risk = {item["risk_id"]: item["citations"] for item in payload["evidence_citations"]}
    for risk in report.risks:
        assert len(by_risk[risk.risk_id]) == len(risk.evidence)


# --------------------------------------------------------------------------
# Escalation, as the reader of the report encounters it
# --------------------------------------------------------------------------


def test_this_launch_requires_human_review_with_named_triggers(report, markdown):
    """A Critical risk plus an unresolved decision must never render as No."""
    assert report.escalation.required is True

    section = markdown.split("## Human Review Required")[1].split("\n## ")[0]
    assert "**Yes**" in section
    assert "**No**" not in section
    for trigger in report.escalation.triggers:
        assert trigger in section
    assert len(report.escalation.triggers) >= 3


def test_no_trigger_is_a_bare_boolean(report):
    """Each trigger has to say what fired, not just that something did."""
    for trigger in report.escalation.triggers:
        assert len(trigger.split()) >= 4
        assert trigger[0].isupper()
        assert not trigger.endswith(".")


def test_the_markdown_report_carries_all_eight_required_fields(markdown):
    headings = [
        "## Launch Name",
        "## Overall Readiness Status",
        "## Executive Summary",
        "## Top Risks",
        "## Evidence / Citations",
        "## Recommended Actions",
        "## Confidence Level",
        "## Human Review Required (Yes/No)",
        "## Watch Items",
    ]
    for heading in headings:
        assert heading in markdown

    # In the order the brief lists them, so a reader can follow it top to bottom.
    positions = [markdown.index(heading) for heading in headings]
    assert positions == sorted(positions)


def test_every_citation_in_the_markdown_names_a_file_and_a_locator(report, markdown):
    for _, ref in _all_evidence(report):
        rendered = f"`{ref.source_file}`, {ref.locator}"
        assert rendered in markdown, rendered
