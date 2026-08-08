# The Seven Questions, Answered

The assignment requires a deterministic workflow and asks seven design questions. This condensed
answer ties each claim to an implemented mechanism or test.

Companion documents: [`high-level-design.md`](../high-level-design.md),
[`detailed-steps.md`](../detailed-steps.md), and the project [`README.md`](../../README.md).

---

## 0. Deterministic constraint

Identical inputs produce byte-identical output through four mechanisms:

1. **No wall clock in report content.** The assessment-date flag defaults to `2026-03-02`, the
   latest dated source note; using the current time would make reports change daily.
2. **Stable ordering.** Loads sort by filename, extractions by locator then theme, finding groups
   by problem key, and ranked risks use a stable identifier as the final tie-break.
3. **Derived identifiers.** Risk identifiers come from problem keys, not sequence numbers, so
   they remain stable as the risk set changes.
4. **Deterministic extraction.** The large language model (LLM) uses temperature zero, and
   content-hash caching makes reruns free.

Tests compare two in-process runs byte for byte, compare subprocess and in-process output, and
assert that the assessment date is the report's only clock. This reproducibility enables replay,
golden-report regression, status-transition alerts, meaningful diffs, and audits.

---

## 1. Steps needed to assess launch readiness

Readiness is decomposed into five questions before the pipeline runs:

| Question | Source and computed signal |
| --- | --- |
| Can demand be fulfilled? | Inventory joined to catalog prices: coverage by stock keeping unit (SKU), unmet units, and dollar exposure |
| Can shoppers buy? | Catalog product detail page (PDP) fields and publish state: blockers by style and cross-style field gaps |
| Will the campaign launch on time? | Checklist date graph: dependency chains, milestone slack, and overdue tasks |
| What will customers say? | Comparable-line reviews and returns: theme share against the materiality line and agreement with return category |
| What knowledge is absent from files? | Dated notes: contradictions, open decisions, unquantified blockers, slipped estimated times of arrival (ETAs), and cross-team conflict |

Five pipeline stages answer them:

1. **Load:** six files into typed, locator-addressable records with per-source status.
2. **Extract:** classify free text into a validated, closed theme vocabulary.
3. **Analyse:** compute findings and evidence independently for the five readiness questions.
4. **Score:** merge the same problem across files, resolve severity, rank risks, and decide status,
   confidence, and escalation.
5. **Render:** emit the eight required fields as Markdown and JavaScript Object Notation (JSON).

Analysis and scoring are necessary because one problem can appear as four signals, important
numbers must be computed, disagreement is evidence, and the largest dollar exposure is not
necessarily the worst risk. The complete fifty-step flow is in
[`detailed-steps.md`](../detailed-steps.md); threshold derivations are in
[`README.md` §7](../../README.md#7-analysis-rules-and-thresholds).

---

## 2. Deterministic logic versus LLM reasoning

The LLM only classifies the semantics of prose that keywords cannot reliably capture. Python
owns launch metadata, dates, milestones, coverage, unmet units, exposure, severity, risk class,
recoverability, ranking, status, confidence and its reasons, review triggers, actions, owners,
urgency, and every count, share, and percentage. The offline lexicon is the classification
fallback.

For each review or note bullet, the model returns only a theme label, polarity, verbatim span,
and locator. It never sees counts, proposes severity, or writes report prose. This narrow boundary
recognises semantic equivalents such as “elastic at the top rolls” and “waistband rolls down,”
and understands that an update that *has not arrived* signals absence. Report prose is instead
templated from computed values, keeping every statement traceable.

The boundary is enforced by:

- a Python-owned vocabulary of twenty labels; invented labels are dropped;
- identical post-call validation for both extractors: source-permitted theme, literal-substring
  span, locator present in the submitted records, and numeric confidence in range; and
- a tested import rule: `app/analysis/` and `app/scoring.py` cannot import `app/llm/`; a test
  walks the import graph.

On the same 57 records, the model and lexicon disagree on 16, giving 72% exact theme-set
agreement. Yet status, confidence, escalation, and the ordered top three risks are identical.
Only two permitted boundary effects occur: one theme moves from 30% to 20% and crosses the 25%
materiality line; one campaign task moves from watch item to rank four because the model calls it
a supply delay while the lexicon calls it a missing update. The live run also exposed four
defects that a stubbed client did not; see
[`llm-vs-lexicon-comparison.md`](llm-vs-lexicon-comparison.md).

---

## 3. Reliable and explainable workflow structure

Reliability comes from a one-way, five-stage architecture:

- each layer knows only the layer below; analysers are independent, loaders know no scoring
  rules, and only the orchestrator knows stage order;
- the domain model imports nothing from the package, preventing dependency cycles;
- scoring is pure: no clock, filesystem, or network, so identical findings return identically
  ordered risks; and
- 141 credential-free offline tests run in under one second and verify behaviours, not imports.

Explainability comes from four choices:

1. **Named, declarative thresholds with observations.** The coverage boundary lies in a 17-point
   empty observed gap; the next-largest gap is 6 points, and any value from 0.50 through 0.66
   classifies all 79 rows identically.
2. **Lexicographic ranking, not invented weights.** Factors are severity, recoverability, risk
   class, magnitude, then stable identifier.
3. **Printed derivations.** Each risk shows severity and rationale, magnitude, blast radius,
   confirming-source count, recoverability, and days to the threatened milestone in Markdown,
   with a full JSON breakdown.
4. **Itemised confidence and escalation.** The report lists every reducer, recovery, and fired
   trigger instead of hiding them in scores.

Every report stamps policy and prompt versions, making behaviour changes versioned diffs.

---

## 4. Preserving source evidence

Evidence is one first-class type used throughout: source file, format-specific locator, verbatim
excerpt, and computed values. Loaders assign stable locators:

| Source | Locator |
| --- | --- |
| Comma-separated values (CSV) | Row and primary key, such as `row 16, SKU SL-101-SAB-2X` |
| JSON | Document path, such as `products[2].pdp_status` |
| Campaign | Task identifier, such as `task CMP-01` |
| Review | Review identifier, such as `Review #4471` |
| Note | Section date and bullet index, such as `2026-02-26 bullet 3` |

Five properties preserve provenance:

- every risk has at least one reference that a test resolves against a real source record;
- a test re-reads every cited record and verifies its excerpt; model spans that are not literal
  input substrings are dropped before rendering;
- computed evidence retains inputs—for coverage: available and incoming units, demand, both
  ratios, status, unit price, and exposure—so readers can recompute results;
- null and empty string remain distinct gap types; and
- merged risks deduplicate evidence by file, locator, and excerpt.

Because citations point into source records, report sharing must respect source permissions.
Production authorization therefore belongs at ingestion, not final-report redaction.

---

## 5. Incomplete or conflicting information

### Incomplete data

Only total absence of usable input fails the run with a non-zero exit. Any lesser failure names
the source under data gaps, applies a named confidence reducer, and escalates human review.
Tests cover a missing source, corrupt JSON, and truncated CSV.

Three edge behaviours prevent false conclusions:

- **Insufficient-data guard:** an optimistic verdict requires readable risk-bearing sources.
  Otherwise an empty risk list could mean “could not inspect” yet incorrectly produce
  **Ready**. A pessimistic verdict is allowed when supporting evidence was found.
- **Missing price join:** report the shortfall in units, never as zero-dollar exposure.
- **Orphan sweep:** if a structured source is unreadable, an unattached note signal becomes a
  reduced-severity prose-only finding instead of disappearing.

### Conflicts and uncertainty

The rule is **latest dated statement wins, corroborated against structured computation**. The
sample progression—planning said coverage was fine on `2026-02-10`, operations contradicted it on
`2026-02-17`, and planning reversed itself on `2026-02-26`—is never averaged or resolved by read
order.

Refinements are explicit:

- conflict requires a prior “fine” claim; two reports of trouble corroborate;
- one bullet is one claim even if it carries multiple themes, avoiding iteration-order effects;
- disagreement between the latest claim and arithmetic adds a confidence reducer and human
  review; recency does not overrule computation; and
- a team's reversal adds its own confidence reducer.

Uncertainty is preserved rather than invented away. “Up to 30%, still confirming with the
third-party logistics provider (3PL)” retains full severity but reduced confidence. Repeated ETAs
are recorded, not accepted.

---

## 6. When human review is required

A pure function evaluates six named triggers:

| Trigger | Condition |
| --- | --- |
| Leadership decision open | Unresolved decision awaits sign-off |
| Critical risk | Any risk is Critical |
| Unresolved contradiction | Cross-source conflict has no resolved position |
| Status at risk or worse | Readiness is At Risk or Not Ready |
| Data-source failure | Source is missing, empty, or unparsable |
| Extraction fallback | Validation failed and extraction used the lexicon |

Tests prove that source failure alone and fallback alone trigger review, while a clean Ready
launch does not. The report always renders actionable trigger prose, never a bare Boolean. The
last two triggers describe system confidence, ensuring weakened evidence is visible.

On committed data, review is **Yes**: leadership sign-off is pending, a Critical risk exists, and
status is At Risk or worse. Source failure, fallback, and unresolved conflict remain off because
all sources load, extraction succeeds, and the contradiction resolves.

---

## 7. Production evolution

The typed-record contract makes evolution primarily an ingestion change:

- **Connectivity:** replace files with scheduled warehouse queries or change data capture,
  catalog application programming interfaces (APIs) and publish webhooks, project-tool APIs, and
  review-platform APIs. Replace the launch-specific note routing table and comparable-product
  map with scalable routing and merchandising-system data. Segment Confluence, Slack, or
  transcripts into dated records with stable locators.
- **Schema drift:** let an agent profile data and propose policy changes to a review queue, but
  never change thresholds unattended. New fields may add evidence automatically; thresholds
  change conclusions, reproducibility, and auditability.
- **Permissions:** filter records at ingestion. Citations inherit source access control lists
  (ACLs); if all evidence is filtered, remove the risk with disclosure. Users without price
  access receive unit magnitude through the existing missing-price degradation path.
- **Observability:** thread run identifiers through structured logs and per-stage traces; use
  golden-report regression for policy edits and monitor extraction share and rejection rate.
  Theme extraction agrees with independent human return categories on 18 of 18 returns, a
  continuous accuracy metric suitable for alerting.
- **Cost and latency:** retain four model calls per run regardless of volume, content-hash
  caching, input caps, Haiku as the low-cost closed-vocabulary model tier, and the zero-cost
  lexicon fallback for failures or budget caps.
- **Debugging:** persist the input snapshot and per-stage artifacts with run identifier, fixed
  assessment date, and policy version, allowing byte-identical replay and showing which stage
  lost a signal.
- **Scale and events:** fan out the pure single-launch pipeline by launch identifier and trigger
  on source changes. Cached extraction means inventory-only changes incur effectively zero model
  cost. Alert on transitions such as Ready with Watch Items to At Risk or review No to Yes.
- **Known strain:** large prose corpora need chunking with stable cross-chunk locators, and the
  hand-written note routing table is the first interpretive component to replace.
