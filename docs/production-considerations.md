# Production Considerations

The assignment asks five production questions and says to be ready to answer them live. This
document is the answer to each — the position to open with, the concrete detail behind it, the
strongest point, the follow-up that is likely, and the limit to concede.

Full written treatment is in README §15. This is the spoken version.

---

## The framing to open with

> **The layering was chosen so that production is mostly a loader problem.**

Every source swaps its ingestion pattern and the analysis and scoring layers do not change,
because the typed record is the contract, not the file. `InventoryRow` does not care whether it
came from a CSV or a warehouse query.

Then immediately give the honest counterpoint, because an answer that claims everything is easy
is not credible:

> **Two things genuinely get replaced, and one of them is the first thing I would replace:** the
> note routing table, which is a hand-written regex list that will not survive a real notes
> corpus, and the comparable-product map, which is currently a hand-written assumption and should
> come from a merchandising system of record.

That pairing — a real structural claim plus a named exception to it — is the whole answer in
miniature.

---

## 1. How this would connect to real enterprise systems

```mermaid
flowchart TD
    WH[(Snowflake query or ERP change data capture)] ==> LOADERS
    CAT[(Catalog service API with publish webhooks)] ==> LOADERS
    PROJ[(Project tool API such as Jira or Asana)] ==> LOADERS
    REV[(Review platform API paginated to a store)] ==> LOADERS
    DOCS[(Confluence Slack or meeting transcripts)] ==> SEG
    SEG[Segmentation into dated addressable records] ==> LOADERS
    LOADERS[Loaders rewritten per source] ==>|identical typed records| CORE
    CORE[Analysis scoring and rendering unchanged] ==> OUT[(Readiness report per launch)]

    classDef source fill:#4A7FBA,stroke:#3A6A9A,color:#fff
    classDef process fill:#D4813A,stroke:#B06A2A,color:#fff
    classDef compute fill:#7B68B8,stroke:#5A4F98,color:#fff
    classDef storage fill:#3AAF8F,stroke:#2A9070,color:#fff

    class WH,CAT,PROJ,REV,DOCS source
    class SEG,LOADERS process
    class CORE compute
    class OUT storage

    linkStyle default stroke:#1a1a1a,stroke-width:3px,color:#000,font-weight:700
```

Blue is the enterprise system, orange is the layer that gets rewritten, purple is the layer that
does not, teal is the output.

| Source | Ingestion pattern | What happens to the deterministic layer |
| --- | --- | --- |
| Inventory | Scheduled Snowflake query into a typed record set, or change-data-capture off the ERP for near-real-time coverage | Unchanged |
| Product catalog and PDP | Catalog service REST API with ETag polling, plus a webhook on publish-state change | Unchanged |
| Campaign checklist | Project-tool API with incremental sync on task update | Unchanged, and **improved** — structured dependency fields would replace prose extraction outright |
| Customer feedback | Review-platform API paginated into an append-only store; extraction runs once per new review and caches by content hash | Unchanged |
| Returns | Warehouse table, incremental by return date | Unchanged |
| Launch notes | The genuinely hard one — Confluence, Slack, or meeting transcripts, each needing segmentation into dated addressable records before extraction | The **loader** must produce stable locators; the routing table is what needs replacing |

**Strongest point:** the campaign checklist row, because it inverts the usual expectation.
Today the dependency graph lives in prose and has to be recovered by pattern-matching a task
identifier out of an extracted span. In a real project tool that dependency is a structured
field — so connecting to the enterprise system makes that part of the pipeline *simpler and more
reliable*, not harder. Production is not uniformly a downgrade from the clean prototype.

**Schema drift is the part people forget.** In production the columns move — a warehouse adds a
promised arrival date, a catalog renames a field, a new source appears. The tractable version is
an agentic profiling step that runs *before* analysis and emits a **proposal, not a decision**:
sample each source, infer types and cardinality, detect distribution discontinuities of the same
kind that produced the coverage band, and write a candidate policy diff into a review queue —
"a 14-point gap now appears at 0.71; the current band at 0.58 no longer separates the
populations."

That proposal must sit behind a human gate and must never write thresholds unattended. The line
is precise and worth stating exactly: **new fields can be adopted automatically because they only
add evidence; new thresholds cannot, because they change conclusions.** If bands move on their
own, two promises break at once — byte-reproducibility, since identical inputs would score
differently after a silent shift, and auditability, since nobody could say why a risk ranked
where it did last week.

**Likely follow-up — "what about the arrival-date column you said was missing?"** That is the best
case for this design. The pipeline currently discloses on every run that inventory carries no
inbound arrival date, so inbound credibility is inferred from dated notes rather than measured.
A warehouse that supplies that column turns an inferred judgement into a computed one, removes a
standing confidence reducer, and changes no analysis logic — just the loader and one policy
constant.

**Concede:** notes are the source that does not fit the pattern. Segmenting a Slack thread or a
meeting transcript into records with locators stable enough to cite is real work, and the routing
table on top of it is hand-written for one launch's vocabulary.

---

## 2. How permissions would work

Open by scoping it honestly: **none of this is implemented, by instruction — it is discussion
only.** Then give the position.

- **Row-level access.** Launch visibility is the natural boundary; a merchandiser on Spring Drop
  should not read an unannounced launch. Enforce it **at ingestion**, by filtering the record set
  the pipeline is given — not by filtering the finished report.
- **Column-level access.** Cost and margin are the sensitive fields. Dollar exposure is *computed*
  from the catalog price, so a user without price access receives the unit-based magnitude.
- **Citations inherit the ACL of their source.** A citation is a pointer into a source record, so
  a report is only as shareable as its least-shareable citation. A risk whose entire evidence set
  is filtered out must be **removed with a disclosure**, never shown unsupported.
- **Service account versus on-behalf-of.** Ingestion runs as a service account with read-only
  least privilege per source. Report *delivery* is on-behalf-of, evaluated at read time against
  the requesting user, so a cached report cannot leak to a later reader with narrower access.
- **Secrets.** Standard chain only, as now — environment variables, instance roles, or a secrets
  manager. Never in config files, never logged, never in run metadata.

**Strongest point:** the column-level answer, because the mechanism already exists for a different
reason. The pipeline already reports the shortfall in units rather than dollars when the price
join is unavailable — a degradation path built for data quality, since a missing price must make
the dollar figure disappear rather than resolve to `$0`. That is exactly what a permissions model
needs, which is a good sign the layering is right rather than a coincidence.

**Likely follow-up — "why not just redact the finished report?"** Because redaction leaves dangling
citations and inconsistent totals. If you strip an evidence line, the risk above it still claims
to be confirmed by three sources and the executive summary still quotes an exposure figure
computed from the record you removed. Filtering at ingestion means every downstream number is
internally consistent with what the reader is allowed to see.

**Concede:** enforcing at ingestion means a user with narrower access gets a genuinely different
report, not a masked one. Two people can look at "the same" launch and see different totals, and
that has to be designed for — probably by disclosing that a filtered view is filtered.

---

## 3. How observability and evaluation would work

- **Run identifiers and structured logs.** One run ID threaded through every stage, emitted as
  JSON lines with stage, duration, record counts, and outcome. Today's logging is human-readable
  on stderr; production wants it machine-readable.
- **Per-stage traces.** Load, extract, analyse, score, render, each with timing and input-output
  cardinality. The stage boundaries already exist in the orchestrator, so this is instrumentation
  rather than restructuring.
- **Golden-report regression.** Freeze a report per fixture set, diff on every change, and report
  which assertions moved. This is the primary guard against a policy edit silently reshuffling
  rankings.
- **Drift detection on extraction output.** Track per-theme extraction share, rejection rate, and
  lexicon-versus-model agreement over time. A theme share moving without new data means the model
  or the prompt changed — and the prompt version is already stamped in run metadata, which is what
  makes that correlation possible.
- **Human-feedback capture.** Every risk has a stable derived identifier, so accept, dismiss, and
  reprioritise feedback can be recorded against it across runs.

**Strongest point:** there is already a real, cheap, continuous accuracy signal, and it was not
built for evaluation. Extracted themes agree with the independent, human-written return-reason
category on **18 of 18 returns**. That is a genuine held-out label for the one interpretive layer
in the system, produced by humans for an unrelated business reason, available on every run at
zero cost. In production it should be a monitored metric with an alert threshold rather than a
line in a report.

**Second strongest:** dismissal clustering. If dismissals concentrate on one rule, that is the
strongest available signal that a threshold is wrong — and it is precisely the evidence a
threshold change should be required to show before passing the human gate from question 1. The
observability story and the schema-drift story connect there, which is worth pointing out.

**Likely follow-up — "how do you evaluate the LLM part specifically, since there's no ground
truth?"** Three ways, in order of strength: the structured cross-validation above, which is real
ground truth on the returns; lexicon-versus-model agreement as a drift signal rather than a
correctness signal, since neither is authoritative; and the validator rejection rate, which
measures schema compliance rather than accuracy but catches a model or prompt going wrong fast.
Be explicit that only the first is ground truth.

**Concede:** there is no `evals/` directory in this repo. The regression coverage a golden harness
would give lives inside the pytest suite — byte-identical rerun assertions, a locator-resolution
walk, and a pinned relative risk order — but the standalone harness that diffs a fresh run against
a committed golden report and reports which assertions moved is the honest gap. The committed
example JSON report is already the artifact it would diff against.

---

## 4. How costs and latency would be managed

**Cost is bounded by a constant, not by data volume.** That is the design property, and everything
else follows.

- **Batching.** Four calls per run, one per free-text source, capped by a policy constant rather
  than by record count. The naive design is one call per review — roughly 60 on this data, growing
  linearly with the corpus.
- **Caching.** Content-addressed on prompt version, model identifier, and prompt text, so a rerun
  after a source change re-extracts only what changed. Invalidation is automatic on a prompt
  version bump, which is what makes versioning load-bearing rather than cosmetic.
- **Model tiering.** Haiku is the right extraction tier because the task is short-span
  classification against a closed vocabulary, not reasoning, and the schema does most of the work.
  A harder interpretive task — reconciling contradictory notes, say — would be a separate
  escalated call, not an upgrade of the extraction tier.
- **Input caps.** Truncation is explicit and counted, so one large source cannot silently inflate
  cost.
- **Budget caps.** Per-run and per-day token ceilings, failing over to the lexicon when a cap is
  hit.
- **Measured, not estimated.** One cold live run: 4 calls, 4,388 input and 5,140 output tokens,
  $0.030, about 27 seconds. Offline is well under a second at zero cost.

**Strongest point:** the offline lexicon is a complete first-class path, not a degraded mode — it
is what the test suite runs and what the committed example report was generated from. That means
a budget cap has somewhere to fail over to **using the same mechanism as the existing
model-failure path**, so adding budget enforcement introduces no new failure mode and no new code
path to test. Cost control reuses the reliability design rather than sitting beside it.

**On latency specifically:** the offline path is sub-second and the four model calls are
independent and parallelisable, so latency is not the binding constraint here — **source freshness
is**. A report is only as current as the last warehouse sync, and optimising a 27-second run
against a six-hour-old inventory snapshot is optimising the wrong number. Say that; it shows you
know which constraint actually binds.

**Likely follow-up — "what if the notes corpus is 100x bigger?"** Then the input cap binds and the
answer is chunking with locators stable across chunk boundaries, which is real work because a
locator that shifts between chunks breaks every citation pointing at it. That is one of the two
places this design would strain, and it is worth naming before being asked.

**Concede:** the output cap was set wrong once and it mattered. Making the prompt properly
multi-label made replies longer, the densest source ran past a 2,000-token ceiling, and the
truncated JSON was reported as a bad model rather than a budget mistake. Both were fixed — the cap
is 6,000 with roughly 3x headroom, and the client now checks the stop reason — but it is a good
illustration that a cost control is a correctness surface, not just a spend control.

---

## 5. How to debug and maintain this system

- **Replayable runs.** Persist the exact input snapshot alongside the run identifier. Combined
  with the fixed assessment date and the pinned policy version, any historical report reproduces
  byte for byte — which is only true because determinism was a requirement rather than a
  nice-to-have.
- **Per-stage artifact dumps.** A flag that writes the loaded records, the validated extractions,
  and the pre-merge findings to disk.
- **A version-pinned prompt registry.** The prompt version is already in run metadata and already
  keys the cache. In production prompts belong in a registry with the same discipline as a schema
  migration: additive changes get a new version, the old version stays resolvable, and any report
  can be traced to the prompt that produced it.
- **Policy changes are the maintenance risk, not code changes.** Every threshold is a named
  constant with its rationale in one file, so a change is reviewable as a diff, and the policy
  version plus the golden harness turns "someone moved a band" from an invisible behaviour change
  into a failing test with a named owner.

**Strongest point:** the per-stage artifact dumps, framed by the question debugging actually asks.
Nobody asks "why did this crash" — it does not crash. They ask **"why is my team's issue not in
this report"**, or "why did this rank fourth". That is a *which stage lost the signal* question,
and it is answered by diffing two adjacent stage dumps: was the record loaded, was a theme
extracted from it, did an analyser raise a finding, did the finding merge into someone else's
risk, did the display cap hide it. Each of those is a different fix, and without dumps you are
guessing between five layers.

**Likely follow-up — "how do you know a change didn't break something subtle?"** Three layers: the
141-test suite for behaviours, the golden-report diff for content, and the policy version stamp
for attribution. The important admission is that the first two are not enough on their own — four
real defects passed 114 green tests because a stub client returns whatever the test author
expected. That is why running the real model at least once is part of the test strategy rather
than a demo.

**Concede:** the note routing table is the maintenance liability. It is an ordered regex list, it
is the least generalisable code in the repo, and its only safety net is a test asserting no bullet
falls through unrouted — so the failure is loud rather than silent, but on new data it needs
replacing with something learned rather than written.

---

## Bonus: scaling, which usually gets asked next

- **Single launch to many is fan-out, not redesign.** The pipeline is already a pure function of
  one launch's inputs, so a scheduled job enumerates active launches and runs one independent
  assessment each. The change needed is a launch identifier threaded through the loaders and
  output paths, not new analysis.
- **Incremental re-assessment.** Trigger on source change rather than on a schedule. Because
  extraction is cached by content hash, a changed inventory file re-runs the deterministic layer
  at effectively zero model cost — the expensive stage is skipped precisely when nothing it reads
  has changed.
- **Alert on transitions, not on reports.** The valuable event is not the report, it is the
  *change*: Ready with Watch Items becoming At Risk, a new Critical risk appearing, or human
  review flipping to Yes. Because reports are byte-reproducible, a transition is a reliable diff
  between two runs rather than something inferred.

**Where it would strain — name both before being asked.** Prose volume, where a real notes corpus
exceeds the input cap and needs chunking with stable locators. And the note routing table, which
is hand-written for one launch's vocabulary and is the first thing to replace, before anything
else on this page.
