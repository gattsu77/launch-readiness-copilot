# Production Considerations

The core position is that production is mostly a loader problem: typed records are the contract,
so each source can change ingestion without changing analysis, scoring, or rendering. An
`InventoryRow`, for example, is independent of whether it came from a comma-separated values
(CSV) file or a warehouse query.

Two exceptions should be named immediately. The hand-written note-routing regex table will not
survive a real notes corpus, and the hand-written comparable-product map should come from a
merchandising system of record. Full treatment appears in the
[production roadmap](../../README.md#15-production-roadmap).

## 1. Enterprise connections

```mermaid
flowchart TD
    WH[(Snowflake or ERP CDC)] ==> LOADERS
    CAT[(Catalog API and webhooks)] ==> LOADERS
    PROJ[(Jira or Asana API)] ==> LOADERS
    REV[(Review API and store)] ==> LOADERS
    DOCS[(Confluence Slack or transcripts)] ==> SEG
    SEG[Create dated addressable records] ==> LOADERS
    LOADERS[Source-specific loaders] ==>|typed records| CORE
    CORE[Analysis scoring and rendering] ==> OUT[(Launch readiness report)]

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

Blue marks source systems, orange replaceable ingestion, purple unchanged computation, and teal
the output. **ERP** is enterprise resource planning, **CDC** is change data capture, and **API** is
application programming interface.

- **Inventory:** scheduled Snowflake query to typed records, or ERP CDC for near-real-time
  coverage. Analysis stays unchanged.
- **Catalog and product detail page (PDP):** catalog representational state transfer (REST) API
  with entity tag (ETag) polling and a publish-state webhook. Analysis stays unchanged.
- **Campaign checklist:** incremental project-tool sync on task updates. Structured dependency
  fields replace prose extraction, making production simpler and more reliable.
- **Feedback:** paginate the review API into an append-only store; extract each new review once
  and cache by content hash. **Returns:** increment a warehouse table by return date.
- **Notes:** segment Confluence, Slack, or transcripts into dated records with stable locators.
  This loader is genuinely difficult, and the routing table must be replaced.

**Strongest point.** Enterprise integration can improve the pipeline: a project tool provides the
dependency graph as structured data instead of forcing task identifiers to be recovered from
prose.

**Schema drift.** Before analysis, an agentic profiler should sample sources, infer types and
cardinality, detect distribution discontinuities, and place a candidate policy diff in a human
review queue—for example, “a 14-point gap now appears at 0.71; the band at 0.58 no longer
separates the populations.” It emits proposals, never decisions. New fields may be adopted
automatically because they add evidence; thresholds may not because they change conclusions.
Unattended threshold changes would break byte reproducibility and auditability.

**Likely follow-up: what about the missing arrival date?** Each run currently discloses that
inventory lacks inbound arrival dates, so dated notes provide inferred credibility. A warehouse
column would make this computed, remove a standing confidence reducer, and require only a loader
change and one policy constant—not new analysis.

**Concession.** Stable segmentation of threads and transcripts is real work, and routing remains
specific to one launch vocabulary.

## 2. Permissions

Permissions are discussion-only and are not implemented.

- Enforce row access by launch **at ingestion**, not by redacting a completed report.
- Treat cost and margin as column-restricted. Because dollar exposure derives from catalog price,
  users without price access receive unit magnitude instead.
- Citations inherit the source access control list (ACL). If filtering removes all evidence for a
  risk, remove the risk and disclose the omission; never show it unsupported.
- Ingestion uses per-source, read-only, least-privilege service accounts. Delivery acts on behalf
  of the reader and reevaluates access at read time so cached reports cannot leak.
- Keep secrets only in environment variables, instance roles, or a secrets manager—never
  configuration, logs, or run metadata.

**Strongest point.** Unit-only exposure already exists as the data-quality fallback when a price
join is unavailable; a missing price removes the dollar figure rather than becoming `$0`.
Permissions can reuse this proven degradation path.

**Likely follow-up: why not redact afterward?** Redaction leaves dangling citations, evidence
counts, and totals derived from removed records. Ingestion filtering keeps every downstream claim
consistent with the reader's access.

**Concession.** Narrower access produces a genuinely different report, so two users may see
different totals for the same launch. Every filtered view must say that it is filtered.

## 3. Observability and evaluation

- Thread one run identifier through structured JavaScript Object Notation (JSON) logs containing
  stage, duration, record counts, and outcome; replace today's human-readable standard-error logs.
- Trace load, extract, analyse, score, and render with timing and input/output cardinality. Existing
  orchestrator boundaries make this instrumentation, not restructuring.
- Diff a frozen golden report on every change and identify moved assertions; this is the primary
  guard against silent ranking changes.
- Monitor theme extraction share, rejection rate, and lexicon-versus-model agreement. Prompt
  versions already stamped in metadata make unexplained drift attributable.
- Record accept, dismiss, and reprioritise feedback against each risk's stable derived identifier.

**Strongest point.** Extracted themes agree with independently human-written return-reason labels
on **18 of 18 returns**. This held-out label costs nothing and should become a continuously
monitored accuracy metric with an alert threshold.

**Second strongest.** Dismissals clustered on one rule are the best evidence that its threshold is
wrong. A threshold proposal should need that evidence before passing the human gate, connecting
observability directly to drift management.

**Likely follow-up: how is the large language model (LLM) evaluated without ground truth?** In
descending strength: return-reason cross-validation, which is genuine ground truth;
lexicon-versus-model agreement, which detects drift but proves neither side correct; and validator
rejection rate, which measures schema compliance rather than accuracy but quickly catches model
or prompt failure.

**Concession.** There is no standalone `evals/` harness. The test suite covers byte-identical
reruns, locator resolution, and pinned relative risk order, and the committed example JSON report
is a golden artifact. The missing piece is a harness that diffs a fresh run against it and names
the assertions that moved.

## 4. Cost and latency

Cost is bounded by a constant rather than record volume.

- Batch into **four calls per run**, one per free-text source, capped by policy rather than record
  count. One call per review would be about 60 calls here and grow linearly.
- Cache by prompt version, model identifier, and prompt text. A source change re-extracts only
  changed content; a prompt-version bump invalidates automatically.
- Use Haiku for short-span classification against a closed vocabulary. Contradiction
  reconciliation or other harder interpretation should be a separate escalated call, not a more
  expensive default extraction tier.
- Make input truncation explicit and counted. Add per-run and per-day token ceilings, with fallback
  to the lexicon.
- Measured cold live run: **4 calls, 4,388 input tokens, 5,140 output tokens, $0.030, and about 27
  seconds**. Offline is well under one second at zero cost.

**Strongest point.** The offline lexicon is a first-class path used by tests and the committed
example report. Budget enforcement can reuse the existing model-failure fallback, adding neither
a failure mode nor an untested path.

**Latency position.** Four independent model calls can run in parallel, and offline is sub-second.
Source freshness is the binding constraint: optimizing a 27-second run over a six-hour-old
inventory snapshot optimizes the wrong number.

**Likely follow-up: what if notes grow 100 times?** The input cap binds, requiring chunking and
locators stable across chunk boundaries. Shifting locators would invalidate citations; this is a
real scaling strain.

**Concession.** Multi-label replies once exceeded a 2,000-token output cap, and truncated JSON was
misdiagnosed as model failure. The cap is now **6,000 tokens**, roughly **3 times headroom**, and
the client checks the stop reason. Cost controls are correctness surfaces as well as spend
controls.

## 5. Debugging and maintenance

- Persist the exact input snapshot with the run identifier. Together with fixed assessment date
  and pinned policy version, a historical report should reproduce byte for byte.
- Optionally dump loaded records, validated extractions, and pre-merge findings at each stage.
- Put prompts in a version-pinned registry: additive changes create a version, old versions remain
  resolvable, and every report traces to its prompt. Prompt version already keys cache and metadata.
- Treat policy as the primary maintenance risk. Named thresholds, rationale, policy version, and
  golden diffs make a moved band reviewable and attributable.

**Strongest point.** Production debugging asks “why is this issue absent?” or “why is it fourth?”,
not merely “why did it crash?” Adjacent artifact dumps show whether the record was loaded, a theme
was extracted, an analyser raised a finding, merging absorbed it, or the display cap hid it. Each
stage implies a different fix.

**Likely follow-up: how do subtle regressions surface?** Use three layers: the **141-test suite**
for behavior, golden-report diffs for content, and policy-version stamps for attribution. Four real
defects passed 114 green tests because the stub returned what its author expected, so at least one
real-model run belongs in the test strategy, not merely the demo.

**Concession.** The ordered note-routing regex list is the least generalisable code. Its test makes
unrouted bullets fail loudly, but real data requires replacing it with something learned.

## Scaling

- **Many launches are fan-out, not redesign.** Enumerate active launches and run one independent
  assessment each; thread a launch identifier through loaders and output paths.
- **Reassess on source changes.** Content-hash caching means an inventory-only change reruns the
  deterministic layer at effectively zero model cost.
- **Alert on transitions, not reports:** Ready with Watch Items to At Risk, a new Critical risk,
  or human review changing to Yes. Byte-reproducible reports make these reliable run-to-run diffs.

The two scaling strains remain prose volume beyond the input cap, which needs chunking with stable
locators, and the launch-specific note-routing table, which should be replaced first.
