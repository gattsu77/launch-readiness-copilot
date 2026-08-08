"""Domain model for the Launch Readiness Copilot.

Every type here is a plain dataclass or enum. No I/O, no policy decisions, no
imports from any other ``app`` module, so the model can be imported by loaders,
analysis, scoring, and rendering without creating a cycle.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Severity(Enum):
    """Risk severity. ``rank`` gives a stable descending sort key."""

    CRITICAL = ("Critical", 0)
    HIGH = ("High", 1)
    MEDIUM = ("Medium", 2)
    LOW = ("Low", 3)

    def __init__(self, label: str, rank: int) -> None:
        self.label = label
        self.rank = rank


class ReadinessStatus(Enum):
    """The overall status enum reported as ``Overall Readiness Status``.

    ``INSUFFICIENT_DATA`` is deliberately ranked above the two optimistic values
    and below the pessimistic ones. It is not a severity: it says the question was
    not answerable. Without it, a run whose risk-bearing sources all failed to load
    reported ``Ready`` on the strength of "no risk was identified", turning absent
    evidence into a launch signal.
    """

    READY = ("Ready", 0)
    READY_WITH_WATCH_ITEMS = ("Ready with Watch Items", 1)
    INSUFFICIENT_DATA = ("Insufficient Data", 2)
    AT_RISK = ("At Risk", 3)
    NOT_READY = ("Not Ready", 4)

    def __init__(self, label: str, rank: int) -> None:
        self.label = label
        self.rank = rank


class Confidence(Enum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"

    def __init__(self, label: str) -> None:
        self.label = label


class RiskClass(Enum):
    """What kind of problem this is, which determines what the fix looks like.

    Kept as a separate axis from severity because coverage percentage alone
    cannot distinguish a supplier failure from an unmade internal decision, and
    the two need opposite recommended actions.
    """

    SUPPLY = "Supply"
    DECISION = "Decision"
    CONTENT = "Content"
    EXECUTION = "Execution"
    OPERATIONAL = "Operational"
    QUALITY = "Quality"

    def __init__(self, label: str) -> None:
        self.label = label


class LoadStatus(Enum):
    OK = "ok"
    DEGRADED = "degraded"
    FAILED = "failed"
    MISSING = "missing"


@dataclass(frozen=True)
class EvidenceRef:
    """A pointer to one specific record in one specific source file.

    ``locator`` is the addressable part and must resolve back to a real record:
    a CSV row number plus primary key, a JSON path, a task ID, or a markdown
    heading plus bullet index. ``tests/test_evidence_and_escalation.py`` walks
    every ref emitted by a real run and resolves it against the source file.
    """

    source_file: str
    locator: str
    excerpt: str
    values: dict[str, object] = field(default_factory=dict)

    @property
    def citation(self) -> str:
        return f"{self.source_file}, {self.locator}"


@dataclass(frozen=True)
class LoadResult:
    """Per-source outcome of loading, carried into the report as a data gap."""

    source_file: str
    status: LoadStatus
    record_count: int = 0
    warnings: tuple[str, ...] = ()

    @property
    def usable(self) -> bool:
        return self.status in (LoadStatus.OK, LoadStatus.DEGRADED)


@dataclass(frozen=True)
class ThemeExtraction:
    """The only shape an LLM is allowed to return.

    ``theme`` must be a member of the closed vocabulary in
    ``app/extraction/schema.py``; ``span`` must be a literal substring of the
    text that was sent; ``locator`` must name a record that was passed in.
    Enforced by ``app/extraction/validator.py`` after every call.
    """

    source_file: str
    locator: str
    theme: str
    polarity: str
    span: str
    confidence: float


@dataclass(frozen=True)
class Magnitude:
    """A computed size for a finding, in the natural unit of its domain.

    Deliberately not normalised into a single synthetic score. Comparing
    ``$88,416`` of unmet demand against ``0.35`` share-of-reviews on one axis
    would invent precision the data does not support, so ordering compares
    magnitudes only within a kind and falls back to a declared kind precedence
    otherwise (see ``app/policy.py``).
    """

    kind: str
    value: float
    label: str


@dataclass(frozen=True)
class BlastRadius:
    skus: int = 0
    styles: tuple[str, ...] = ()
    colors: tuple[str, ...] = ()
    teams: tuple[str, ...] = ()

    @property
    def label(self) -> str:
        from app.text import counted

        parts: list[str] = []
        if self.skus:
            parts.append(counted(self.skus, "SKU"))
        if self.styles:
            parts.append(f"{counted(len(self.styles), 'style')} ({', '.join(self.styles)})")
        if self.colors:
            parts.append(f"{counted(len(self.colors), 'color')} ({', '.join(self.colors)})")
        if self.teams:
            parts.append(f"{counted(len(self.teams), 'team')} ({', '.join(self.teams)})")
        return "; ".join(parts) if parts else "not quantified"


@dataclass(frozen=True)
class Finding:
    """One problem observed by one analysis module in one domain.

    Findings are pre-deduplication. Several findings sharing a ``problem_key``
    describe the same underlying problem seen in different files and are
    collapsed into a single :class:`Risk` by ``app/scoring.py``.
    """

    finding_id: str
    problem_key: str
    title: str
    detail: str
    domain: str
    risk_class: RiskClass
    proposed_severity: Severity
    severity_reason: str
    magnitude: Magnitude
    blast_radius: BlastRadius
    evidence: tuple[EvidenceRef, ...]
    recoverable: bool
    recoverability_note: str
    threatened_milestone: str | None = None
    days_to_milestone: int | None = None
    action: str = ""
    action_owner: str = ""
    confidence_notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Risk:
    """A deduplicated, severity-resolved, ranked risk as it appears in the report."""

    risk_id: str
    problem_key: str
    title: str
    detail: str
    severity: Severity
    severity_reason: str
    risk_class: RiskClass
    magnitude: Magnitude
    blast_radius: BlastRadius
    evidence: tuple[EvidenceRef, ...]
    corroborating_sources: tuple[str, ...]
    recoverable: bool
    recoverability_note: str
    threatened_milestone: str | None
    days_to_milestone: int | None
    contributing_findings: tuple[str, ...]
    confidence_notes: tuple[str, ...]

    @property
    def corroboration_count(self) -> int:
        return len(self.corroborating_sources)


@dataclass(frozen=True)
class RecommendedAction:
    action_id: str
    action: str
    owner: str
    urgency: str
    rationale: str
    risk_ids: tuple[str, ...]


@dataclass(frozen=True)
class ConfidenceAssessment:
    level: Confidence
    reducers: tuple[str, ...]
    raisers: tuple[str, ...]


@dataclass(frozen=True)
class Escalation:
    required: bool
    triggers: tuple[str, ...]


@dataclass(frozen=True)
class Contradiction:
    """Two or more dated claims about one topic that do not agree.

    Resolved by most-recent-dated-statement-wins, corroborated against computed
    values from the structured files. Never averaged, never first-read-wins.
    """

    topic: str
    resolved_position: str
    resolution_rule: str
    superseded: tuple[str, ...]
    evidence: tuple[EvidenceRef, ...]


@dataclass(frozen=True)
class ExtractionStats:
    """What the extraction layer did, for run metadata and confidence reducers."""

    mode: str
    # Which model produced the themes. Overridable per run via --bedrock-model-id or
    # BEDROCK_MODEL_ID, so "mode: bedrock" alone does not identify the extractor;
    # None on the lexicon path, where there is no model.
    model_id: str | None = None
    themes_accepted: int = 0
    themes_rejected: int = 0
    rejection_reasons: tuple[str, ...] = ()
    fell_back: bool = False
    fallback_reason: str | None = None
    llm_calls: int = 0
    cache_hits: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0


@dataclass(frozen=True)
class RunMetadata:
    as_of: str
    data_dir: str
    extraction: ExtractionStats
    load_results: tuple[LoadResult, ...]
    policy_version: str
    prompt_version: str


@dataclass(frozen=True)
class LaunchContext:
    launch_id: str
    launch_name: str
    launch_date: str
    paid_media_start_date: str
    email_send_date: str
    influencer_seeding_date: str


@dataclass(frozen=True)
class ReadinessReport:
    """The eight required fields, plus the allowed extras.

    Field names map to the report headings in ``app/report/markdown.py``:
    ``launch_name`` -> Launch Name, ``status`` -> Overall Readiness Status,
    ``executive_summary`` -> Executive Summary, ``risks`` -> Top Risks and
    Evidence / Citations, ``actions`` -> Recommended Actions, ``confidence``
    -> Confidence Level, ``escalation`` -> Human Review Required.
    """

    launch_name: str
    status: ReadinessStatus
    status_reason: str
    executive_summary: tuple[str, ...]
    risks: tuple[Risk, ...]
    actions: tuple[RecommendedAction, ...]
    confidence: ConfidenceAssessment
    escalation: Escalation
    watch_items: tuple[Risk, ...]
    data_gaps: tuple[str, ...]
    contradictions: tuple[Contradiction, ...]
    metadata: RunMetadata
