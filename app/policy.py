"""Every threshold, band, and ordering rule, with the observation that produced it.

Nothing in this module reads a file or makes a decision at runtime. It is a
declarative config so a reviewer in a launch meeting can audit the numbers
behind a ranking without reading the analysis code.

The distribution facts quoted below were measured on the 79 rows of
``data/inventory.csv`` before any of these constants were chosen.
"""

from __future__ import annotations

from app.models import RiskClass, Severity

POLICY_VERSION = "2026-03-02.1"

# --------------------------------------------------------------------------
# Determinism
# --------------------------------------------------------------------------

# The latest dated note in data/launch_notes.md. Used instead of the wall clock
# so report content is a function of the inputs alone and reruns are byte-identical.
DEFAULT_AS_OF = "2026-03-02"

# --------------------------------------------------------------------------
# Inventory coverage
# --------------------------------------------------------------------------

# coverage_with_incoming = (units_available + units_incoming) / expected_launch_week_demand.
# The 79 observed values have exactly one large discontinuity: 49.26%
# (SL-103-BON-XL) to 66.67% (SL-101-ONY-4X), a 17.4-point empty gap where the
# next-largest gap anywhere in the distribution is 6.2 points. All 46 in_stock
# rows sit above it and all 33 shortfall rows sit below it. Any boundary from
# 0.50 to 0.66 classifies all 79 rows identically, so this number carries no
# hidden judgment - it is a discontinuity observed in the data, not a threshold chosen.
COVERAGE_SHORTFALL_MAX = 0.58

# Within the shortfall population the two status groups overlap on coverage
# (backordered 26.4-32.3%, pending_buy_confirmation 30.5-49.3%), so coverage
# alone cannot separate a supply failure from an unmade decision. These two
# sub-bands only grade how deep a shortfall is, never what class it is.
COVERAGE_SEVERE_MAX = 0.35  # bottom of the observed shortfall range; effectively no cover
COVERAGE_WATCH_MAX = 0.85  # above the shortfall band but under demand; monitor, do not act

# Computing coverage on hand only destroys the structure above: the largest gap
# moves to 72.4-89.3%, inside the healthy cluster. Inbound units are also
# unevenly distributed - 572 on in_stock rows, 48 on backordered rows, and 0 on
# all 27 pending_buy_confirmation rows - so both figures are computed and the
# on-hand figure is disclosed wherever inbound stock is not credible.
STATUSES_WITH_UNCREDIBLE_INBOUND = ("backordered",)

# data/inventory.csv has no arrival-date column, so on that file alone the
# question of whether inbound stock lands before launch is unanswerable. These
# note dates carry the answer and are cited whenever the on-hand figure is disclosed.
INBOUND_CREDIBILITY_NOTE_DATES = ("2026-02-17", "2026-02-26")

# Risk class by inventory status, below the coverage band. This is the named
# rule that stops SL-103's larger $88,416 from outranking SL-101's committed
# $31,044 purely on dollars: SL-103's shortfall is contingent on a buy Merch is
# leaning against, so the action is "get the decision made", not "expedite the PO".
INVENTORY_STATUS_RISK_CLASS = {
    "backordered": RiskClass.SUPPLY,
    "pending_buy_confirmation": RiskClass.DECISION,
    "in_stock": RiskClass.SUPPLY,
}

# A supplier PO with no revised commit date cannot be pulled in by the launch
# team, so it is unrecoverable inside the window; an unmade internal decision is
# recoverable because the team controls it.
INVENTORY_STATUS_RECOVERABLE = {
    "backordered": False,
    "pending_buy_confirmation": True,
    "in_stock": True,
}

# Severity for an inventory shortfall group. Depth of the shortfall grades it;
# the dollar figure is reported as magnitude but does not set severity, because
# a large contingent exposure is not the same problem as a small committed one.
INVENTORY_SEVERITY_SEVERE = Severity.CRITICAL  # min coverage in the group below COVERAGE_SEVERE_MAX
INVENTORY_SEVERITY_SHORTFALL = Severity.HIGH  # min coverage below COVERAGE_SHORTFALL_MAX

# --------------------------------------------------------------------------
# Catalog / PDP completeness
# --------------------------------------------------------------------------

# A shopper cannot buy what has no page. A draft PDP on a style the campaign
# already promotes is a launch blocker, not a content backlog item.
PDP_BLOCKING_STATUSES = ("draft",)

# Fields whose absence stops a PDP from being publishable. care_instructions is
# null for SL-102, SL-103, and SL-104; description and image_urls are empty for
# SL-103 only, which is why SL-103 grades harder than the other three.
PDP_REQUIRED_FIELDS = ("description", "care_instructions", "image_urls")

# Missing imagery or description makes a page unshippable; missing care
# instructions is a legal/compliance gap on an otherwise shippable page.
PDP_FIELD_SEVERITY = {
    "description": Severity.HIGH,
    "image_urls": Severity.HIGH,
    "care_instructions": Severity.MEDIUM,
}

PDP_DRAFT_SEVERITY = Severity.HIGH

# --------------------------------------------------------------------------
# Campaign timing
# --------------------------------------------------------------------------

# A task whose due date has already passed as of --as-of is slipped, not late-ish.
# A blocked task with no ETA is treated as unrecoverable until an ETA exists.
CAMPAIGN_BLOCKED_STATUSES = ("blocked",)
CAMPAIGN_INCOMPLETE_STATUSES = ("blocked", "in_progress", "not_started")

# Days of slack between a dependency's due date and the milestone it feeds. Below
# this a dependency chain is called at risk rather than merely tight. Two days is
# the observed gap between CMP-04 (due 3/08) and paid_media_start_date (3/10),
# so anything at or under it has no absorbing room left.
CAMPAIGN_DEPENDENCY_SLACK_DAYS = 2

CAMPAIGN_BLOCKED_CHAIN_SEVERITY = Severity.HIGH
CAMPAIGN_OVERDUE_SEVERITY = Severity.MEDIUM
CAMPAIGN_BLOCKED_NO_ETA_SEVERITY = Severity.HIGH

# --------------------------------------------------------------------------
# Feedback and returns themes
# --------------------------------------------------------------------------

# Share of reviews (or returns) carrying one negative theme, above which the
# theme is a launch risk rather than background noise. Set at 0.25 because the
# observed distribution is bimodal: the waistband theme appears in 7 of 20
# reviews (35%) and 6 of 18 returns (33%), while every other theme sits at or
# below 3 of 20 (15%). Any boundary between 0.16 and 0.33 gives the same answer.
THEME_MATERIAL_SHARE = 0.25

# A theme corroborated by an independent structured source is graded one step
# harder than the same theme seen in one place only.
THEME_SEVERITY_CORROBORATED = Severity.HIGH
THEME_SEVERITY_SINGLE_SOURCE = Severity.MEDIUM

# data/customer_feedback.md and data/returns_data.csv both describe the
# already-live Soft Lounge line, not the four unlaunched Spring Drop styles.
# Using them as a predictor rests on this assumption, which the report states
# wherever a theme risk is cited rather than burying it in a constant.
COMPARABLE_PRODUCT_PROXY = {
    "SL-BODY-01": ("SL-101", "SL-102"),
    "SL-BRIEF-01": ("SL-103",),
    "SL-DRESS-01": ("SL-101",),
}
COMPARABLE_PRODUCT_PROXY_BASIS = (
    "same Soft Lounge modal/spandex fabric and comparable construction; "
    "merchandising already uses this line to anticipate fit issues before a related launch"
)

# --------------------------------------------------------------------------
# Notes-derived operational signals
# --------------------------------------------------------------------------

# An unresolved decision that the notes themselves say needs leadership sign-off
# is the one finding that always escalates, regardless of severity math.
LEADERSHIP_DECISION_SEVERITY = Severity.CRITICAL

# An impact stated as a range with an explicit "still confirming" qualifier is a
# real risk with an unknown size. Treated as HIGH with reduced confidence rather
# than discounted to the low end of the range or accepted at the high end.
UNQUANTIFIED_BLOCKER_SEVERITY = Severity.HIGH

# An ETA that has been restated across multiple updates is not evidence of
# progress. Detected from the text, never from trusting the stated date.
SLIPPED_ETA_SEVERITY = Severity.MEDIUM

# Two teams acting on incompatible assumptions without either writing the word
# disagree. Graded HIGH because the cost is rework already committed.
CROSS_TEAM_CONFLICT_SEVERITY = Severity.HIGH

# A note signal whose structured source could not be read, so nothing can size or
# corroborate it. Reported rather than dropped, but never above MEDIUM: the prose
# is enough to say a problem exists and not enough to say how big it is.
ORPHANED_SIGNAL_SEVERITY = Severity.MEDIUM

CONTRADICTION_RESOLUTION_RULE = (
    "most recent dated statement wins, corroborated against the computed value "
    "from the structured source; claims are never averaged and never resolved first-read-wins"
)

# Themes that take a position on whether a problem is under control, and can
# therefore contradict each other. Listening for coverage_claim alone made
# contradiction detection depend on one label winning a multi-label choice: the
# 2/17 Ops flag and the 2/26 Planning walk-back are equally well described as
# cross_team_conflict, and a live model labelled them that way, which silently
# emptied this whole section. A bullet saying a supplier is late or that two teams
# disagree is still asserting the problem is not fine.
#
# Order is also the per-bullet precedence when one bullet carries several of
# these: the most direct statement about the problem's state titles the claim, and
# the tuple order keeps that choice deterministic.
CONTRADICTION_CLAIM_THEMES = ("coverage_claim", "supply_delay", "cross_team_conflict")

# --------------------------------------------------------------------------
# Corroboration and deduplication
# --------------------------------------------------------------------------

# Independent source files confirming one problem_key, at or above which the
# merged risk is graded one severity step harder. Three files agreeing is
# stronger evidence than any single file can be, and SL-103 hits four.
CORROBORATION_ESCALATION_MIN = 3

# Corroboration can promote a risk to High but never to Critical. Critical is
# reserved for risks that gate the launch on their own merits - an unmade
# leadership decision, or a coverage shortfall with effectively no stock behind it
# - so that being well documented cannot by itself make a manageable problem read
# as a launch blocker.
CORROBORATION_ESCALATION_CEILING = Severity.HIGH

# --------------------------------------------------------------------------
# Ordering
# --------------------------------------------------------------------------

# Ordering is lexicographic over named factors rather than a weighted sum, because
# any set of weights would be a number invented rather than observed, and the one
# sentence in the report that most looks like an opinion - "the most significant
# risks are" - should rest on the most auditable rule in the codebase. The factors,
# in the order they are applied:
#
#   1. severity          - graded by the domain rules above
#   2. recoverability    - unrecoverable before recoverable (see below)
#   3. risk class        - see RISK_CLASS_PRECEDENCE
#   4. magnitude         - within a kind; across kinds, MAGNITUDE_KIND_PRECEDENCE
#   5. risk_id           - stability only, so reruns are byte-identical
#
# Recoverability precedes magnitude deliberately, and it is what produces the
# required SL-101 over SL-103 order at equal severity. SL-101's $31,044 is a
# committed shortfall with no supplier commit date, so nobody on the launch team
# can fix it; SL-103's larger $88,416 is contingent on a buy decision the team
# itself controls. At equal severity, the risk that cannot be fixed inside the
# window moves the launch date, while the one that can only moves a workload -
# so a naive dollar ranking gets this backwards.
ORDERING_FACTORS = (
    "severity",
    "recoverability",
    "risk_class",
    "magnitude",
    "risk_id",
)

# Compared only within a kind; across kinds this precedence decides, because a
# dollar figure is a harder number than a share of reviews and should not be
# outranked by one.
MAGNITUDE_KIND_PRECEDENCE = (
    "unmet_demand_usd",
    # The same shortfall with no price to value it, which happens only when the
    # catalog is unreadable. Still a counted shortfall, so it outranks the rest.
    "unmet_units",
    "styles_blocked",
    "tasks_blocked",
    "share_of_reviews",
    "signal_count",
)

# A committed supply failure ranks above a contingent decision, which ranks above
# work that is merely unfinished, which ranks above a product characteristic that
# is already made and cannot change before launch.
RISK_CLASS_PRECEDENCE = (
    RiskClass.SUPPLY,
    RiskClass.OPERATIONAL,
    RiskClass.DECISION,
    RiskClass.EXECUTION,
    RiskClass.CONTENT,
    RiskClass.QUALITY,
)

# When several findings collapse into one risk, the representative title comes
# from the highest-severity contributor, and this order breaks ties. Computed
# signals title the risk ahead of prose signals because they carry the numbers.
DOMAIN_TITLE_PRECEDENCE = ("inventory", "catalog", "campaign", "feedback", "notes")

# Risks at or below this severity are reported under Watch Items rather than Top
# Risks, so the Top Risks list stays short enough to act on in a launch meeting.
WATCH_ITEM_MAX_SEVERITY = Severity.LOW

TOP_RISK_LIMIT = 8

# Actions are generated for every risk at or above this severity, whether or not it
# fits inside TOP_RISK_LIMIT. That limit exists to keep a launch meeting readable,
# which is a display concern; letting it also gate action generation silently
# dropped a five-days-overdue Medium task from the only section that tells anyone
# to do something.
ACTION_SEVERITY_FLOOR = Severity.MEDIUM

# --------------------------------------------------------------------------
# Overall status
# --------------------------------------------------------------------------

# Any CRITICAL risk means the launch cannot be called ready on the evidence
# available. Two or more HIGH risks means the same in aggregate: the observed
# failure mode is several teams each judging their own issue survivable.
STATUS_NOT_READY_CRITICAL_MIN = 1
STATUS_AT_RISK_HIGH_MIN = 1
STATUS_WATCH_MEDIUM_MIN = 1

# --------------------------------------------------------------------------
# Confidence
# --------------------------------------------------------------------------

# Confidence starts High and steps down on the net of named reducers against named
# raisers. Itemised rather than scored so the report prints exactly what cost it
# confidence and what earned it back.
#
# Low is reserved for a report whose evidence base is itself compromised: a source
# that failed to load, or an extraction that fell back with no structured column to
# cross-check it against. A run where every file loaded and the extracted themes
# agree with an independent human-labelled column is uncertain about the forecast,
# not about the evidence, and should not read as Low.
CONFIDENCE_STEP_DOWN_AT = (1, 4)  # net >=1 -> Medium, net >=4 -> Low

CONFIDENCE_REDUCER_LABELS = {
    "reversed_assessment": (
        "A team's own assessment reversed over time (Planning 2026-02-10 vs 2026-02-26), "
        "so the current position may not be final"
    ),
    "unquantified_impact": "At least one impact is stated as an unconfirmed range",
    "slipped_eta": "At least one ETA has been restated across multiple updates",
    "missing_arrival_dates": (
        "data/inventory.csv carries no inbound arrival date, so inbound credibility "
        "is inferred from dated notes rather than measured"
    ),
    "comparable_product_proxy": (
        "Fit and quality themes come from the already-live Soft Lounge line, not the "
        "four unlaunched Spring Drop styles"
    ),
    "unverifiable_note_signal": (
        "At least one risk rests on the launch notes alone because the structured source "
        "that would size it could not be read"
    ),
    "claim_contradicts_computed": (
        "The most recent written claim disagrees with the value computed from the "
        "structured source, so recency alone does not settle it"
    ),
    "data_gap": "At least one source file failed to load or loaded with warnings",
    "extraction_fallback": "Theme extraction fell back to the deterministic lexicon",
    "unresolved_decision": "A launch-date decision is still open, so the plan itself may change",
}

CONFIDENCE_RAISER_LABELS = {
    "multi_source_corroboration": (
        "The highest-severity risks are each confirmed by more than one independent source file"
    ),
    "all_sources_loaded": "All six source files loaded without warnings",
    "structured_cross_validation": (
        "The extracted feedback themes agree with the independent structured "
        "return_reason_category column"
    ),
}

# --------------------------------------------------------------------------
# Escalation
# --------------------------------------------------------------------------

# Urgency labels on recommended actions, in days from --as-of to the milestone the
# risk threatens. Seven days is one working week: inside it there is no room to
# re-plan, so the action is immediate.
ACTION_URGENCY_IMMEDIATE_DAYS = 7
ACTION_URGENCY_THIS_WEEK_DAYS = 14

ESCALATION_TRIGGER_LABELS = {
    "leadership_decision_open": "An unresolved decision is awaiting leadership sign-off",
    "critical_risk": "At least one Critical-severity risk was identified",
    "unresolved_contradiction": "A cross-source contradiction is unresolved",
    "status_at_risk_or_worse": "Overall readiness status is At Risk or worse",
    "data_source_failure": "A source file is missing, empty, or failed to parse",
    "extraction_fallback": "LLM extraction failed validation and fell back to the lexicon",
}

# --------------------------------------------------------------------------
# LLM cost controls
# --------------------------------------------------------------------------

# One batched call per text source, so a bad extraction traces to one prompt and
# per-run cost is bounded by a constant rather than by record count.
LLM_MAX_CALLS_PER_RUN = 4
LLM_MAX_INPUT_CHARS_PER_CALL = 24_000  # truncated explicitly, and the truncation is recorded
# Exhaustive multi-label output carries one verbatim span per theme, so the reply
# is long relative to the input. launch_notes.md, the densest source, needed just
# over 2,000 tokens and was silently cut mid-JSON at that ceiling; 6,000 leaves
# roughly 3x headroom on the worst observed source.
LLM_MAX_OUTPUT_TOKENS = 6_000
LLM_TEMPERATURE = 0.0
LLM_MAX_ATTEMPTS = 3
LLM_RETRY_BASE_SECONDS = 0.5

# Share of one source's extractions that may fail validation before the whole
# source falls back to the lexicon. Above a third, the model is not following
# the schema and its surviving output is not trustworthy either.
LLM_MAX_REJECTION_SHARE = 0.34

DEFAULT_BEDROCK_MODEL_ID = "us.anthropic.claude-haiku-4-5-20251001-v1:0"
DEFAULT_BEDROCK_REGION = "us-east-1"

# Published Claude Haiku 4.5 rates, per million tokens, used only to print an
# estimate in run metadata. Not a billing source of truth.
BEDROCK_INPUT_COST_PER_MTOK = 1.00
BEDROCK_OUTPUT_COST_PER_MTOK = 5.00


def coverage_severity(min_coverage: float) -> tuple[Severity, str]:
    """Grade an inventory shortfall group by the depth of its worst row."""
    if min_coverage < COVERAGE_SEVERE_MAX:
        return (
            INVENTORY_SEVERITY_SEVERE,
            f"worst row covers {min_coverage:.0%} of launch-week demand, below the "
            f"{COVERAGE_SEVERE_MAX:.0%} severe-shortfall line",
        )
    return (
        INVENTORY_SEVERITY_SHORTFALL,
        f"worst row covers {min_coverage:.0%} of launch-week demand, below the "
        f"{COVERAGE_SHORTFALL_MAX:.0%} shortfall band boundary",
    )


def escalate(severity: Severity) -> Severity:
    """Step a severity up by one, saturating at CRITICAL."""
    order = [Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL]
    return order[min(order.index(severity) + 1, len(order) - 1)]


def magnitude_kind_rank(kind: str) -> int:
    try:
        return MAGNITUDE_KIND_PRECEDENCE.index(kind)
    except ValueError:
        return len(MAGNITUDE_KIND_PRECEDENCE)


def risk_class_rank(risk_class: RiskClass) -> int:
    try:
        return RISK_CLASS_PRECEDENCE.index(risk_class)
    except ValueError:
        return len(RISK_CLASS_PRECEDENCE)
