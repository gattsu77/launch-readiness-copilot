# Launch Readiness Copilot — Concise Reference

A local Python command-line interface (CLI) that reads six fragmented launch files and answers: **Is the Soft Lounge Spring Drop ready, what are its top risks, and what should the business do next?**

The default path is offline, credential-free, deterministic, and Python-standard-library-only:

```bash
python -m app.cli --data-dir data --out out/report.md
```

It writes Markdown (`out/report.md`) and JavaScript Object Notation (JSON) (`out/report.json`) reports and prints the headline. Committed examples are [`out/report.md`](out/report.md) and [`out/report.json`](out/report.json).

The optional `--llm bedrock` path uses Claude Haiku 4.5 on Amazon Web Services (AWS) Bedrock to interpret only free text: customer reviews, return reasons, launch-note bullets, and campaign notes. For each record, the large language model (LLM) returns:

- a **theme** from a fixed 20-label vocabulary;
- a **polarity**: negative, neutral, or positive; and
- a **verbatim span** from the source.
```bash
python -m app.cli --data-dir data --out out/report.md --llm bedrock
```

The model never counts, sets thresholds, grades severity, ranks risks, decides readiness, or triggers human review. Plain Python does all of that, making identical inputs byte-identical in output. Without Bedrock, a hand-written lexicon answers the same three questions. The lexicon is also the per-source fallback for any Bedrock failure, so every successful run still emits all eight required report fields. Extractors may disagree about themes; the deterministic consequences of those differences are measured below.

## 1. Problem and scope

The launch data is spread across six files owned by five teams, with no shared view and some claims that conflict over time. Four problems drive the design:

1. **Duplicate signals must become one risk.** SL-103 has an incomplete product detail page (PDP), missing description, images, and care instructions, 27 pending-buy inventory rows, unscheduled photography task CMP-02, and a Merch hold discussion. Those are seven signals about one decision.
2. **Important numbers must be derived.** SL-101 extended sizes cover 26% of launch-week demand, worth a $31,044 shortfall, only after joining `inventory.csv` with `price_usd` in `product_catalog.json`.
3. **Contradictions are evidence.** Planning called coverage fine on 2026-02-10, Operations contradicted it on 2026-02-17, and Planning reversed itself on 2026-02-26. Averaging or choosing the first claim would be wrong; the reversal also reduces confidence.
4. **Magnitude alone does not determine priority.** SL-103 exposes $88,416 but depends on an internal, recoverable buy decision. SL-101 exposes $31,044 through a supplier purchase order (PO) with no revised commitment date and no launch-team control, so SL-101 ranks higher.

The core claim is therefore: **the hard part is deterministic, and the LLM's role is narrow.** Python owns counting, banding, corroboration, contradiction resolution, ranking, escalation, and every report sentence. The LLM only maps prose to validated theme, polarity, span, and locator.

This is a single-launch, read-only, offline analysis pipeline with evidence-cited Markdown and JSON output and behavior-focused tests. It is intentionally not a chatbot, natural-language question interface, service, user interface (UI), scheduler, integration, or multi-launch system. Enterprise operation is roadmap-only.

## 2. Explicit assumptions

These are inferences that can make the report wrong if they are wrong:

- **Assessment date:** `2026-03-02`, the latest dated launch note, via `DEFAULT_AS_OF` in [`app/policy.py`](app/policy.py); override with `--as-of`.
- **Comparable-product proxy:** feedback on live styles `SL-BODY-01`, `SL-BRIEF-01`, and `SL-DRESS-01` predicts unlaunched SL-101–SL-104 because fabric and construction are comparable. `COMPARABLE_PRODUCT_PROXY` records this and confidence is always reduced.
- **Backordered inbound credibility:** `units_incoming` may miss launch because inventory has no arrival date and notes report a roughly two-week PO slip with no revised commitment. Both with-incoming and on-hand coverage are computed and disclosed.
- **Blocked work:** a blocked task with no estimated time of arrival (ETA), such as CMP-01, is unrecoverable until an ETA exists.
- **Demand:** `expected_launch_week_demand` is accepted as the business-owned forecast.
- **Day-one assortment:** every catalog style is included because no exclusion field exists; the unresolved SL-103 hold is therefore a risk.
- **Prices:** this dataset has a price for every style. If catalog data is unavailable, exposure is shown in units; `AnalysisContext.price_of` returns `None`, never a misleading `0.0`.

## 3. Run and test

Requirements: Python 3.12. The default path needs no virtual environment or installation.

```bash
python -m app.cli --data-dir data --out out/report.md

pip install -r requirements-dev.txt
pytest
```

Bedrock is opt-in and uses credentials from the standard `boto3` chain. `boto3` is an optional extra; `requirements.txt` intentionally installs nothing.

```bash
pip install boto3==1.35.49  # or: pip install -e '.[bedrock]'
python -m app.cli --data-dir data --out out/report.md --llm bedrock
```

Useful options:

- `--as-of YYYY-MM-DD`: assessment date; default `2026-03-02`.
- `--no-llm`: force the offline lexicon.
- `--bedrock-model-id` and `--bedrock-region`: override the model or region; environment-variable equivalents are `BEDROCK_MODEL_ID` and `BEDROCK_REGION`.
- `--no-cache`: bypass the LLM response cache.
- `--json-out`: choose a JSON path other than the Markdown-adjacent default.
- `python -m app.cli --help`: all options.

A live run was verified with `us.anthropic.claude-haiku-4-5-20251001-v1:0` in `us-east-1`: 4 calls, 4,388 input tokens, 5,140 output tokens, about $0.030 and 27 seconds per cold run, with 75 accepted and 0 rejected themes. The committed example remains offline because that path is reproducible.

## 4. Architecture and model

The one-way pipeline is:

1. [`app/loaders/`](app/loaders/) reads comma-separated values (CSV), JSON, and Markdown into typed records plus per-source `LoadResult` status and warnings. Loaders decide no risk.
2. [`app/extraction/`](app/extraction/) applies the closed vocabulary and span validator through the default `LexiconExtractor` or optional `BedrockExtractor`; Bedrock falls back per source on any error. Extraction computes no counts or severity.
3. [`app/analysis/`](app/analysis/) evaluates inventory, catalog, campaign, feedback, and notes, emitting evidence-bearing `Finding` objects. It must not import `app.llm`.
4. [`app/scoring.py`](app/scoring.py) merges findings, assigns severity, rank, status, confidence, and escalation, and never reads files. [`app/policy.py`](app/policy.py) holds named thresholds and rationales but no logic.
5. [`app/report/`](app/report/) renders one report object as Markdown and JSON without computing anything.

[`app/orchestrator.py`](app/orchestrator.py) wires stages without thresholds; [`app/cli.py`](app/cli.py) only parses arguments and chooses exit codes; [`app/llm/`](app/llm/) contains the `LLMClient` protocol, Bedrock implementation, versioned prompts, content-addressed cache, and token accounting.

Immutable dataclasses in [`app/models.py`](app/models.py) narrow as:

`LoadResult` → `ThemeExtraction` → `Finding` → `Risk` → `ReadinessReport`

A `Finding` is one module observation; a `Risk` is one underlying problem merged across files. `Finding.problem_key` performs the join: all SL-103 signals use `style-day-one-readiness:SL-103` and become one risk with all evidence groups.

`EvidenceRef(source_file, locator, excerpt, values)` is the universal citation. `values` preserves inputs to derived numbers so readers can check arithmetic.

## 5. Deterministic and LLM boundary

An abstract syntax tree (AST) test proves that neither `app/analysis/` nor `app/scoring.py` can import `app/llm/`.

Deterministic code owns launch metadata; milestones; coverage, unmet units, and dollar exposure; severity, class, and recoverability; ordering; readiness; confidence and reasons; human-review triggers; actions, owners, and urgency; PDP completeness; campaign dates; and every count, share, and percentage.

Only the theme assigned to a review or note can be LLM-influenced. The LLM can therefore move reviews between themes and across the 25% materiality line, but cannot change how shares are calculated or interpreted.

### Live extractor comparison

Across 57 records, Bedrock and the lexicon disagree on 16, giving 72% exact per-record theme-set agreement. Despite that:

- both report `Not Ready`, Medium confidence, and human review required;
- both rank SL-101 shortfall, SL-103 day-one readiness, and launch-date decision as the top three in that order;
- ranks 4–8 contain the same five risks, with three reordered and one exchanged with a watch item;
- both resolve one contradiction and report six confidence reducers.

Two intended differences remain:

- `fit_runs_small` is material under the lexicon—6/20 reviews and 5/18 returns, or 30% and 28%—but not Bedrock—4/20 and 4/18, or 20% and 22%. Three “too snug versus size chart” records receive both labels from the lexicon but only root-cause `fit_sizing_chart_mismatch` from Bedrock. `fit_waistband_rolling` remains stable at 7/20 and 7/18, or 35% and 39%.
- Bedrock promotes one campaign task from watch item to rank 4 by assigning `supply_delay` instead of lower-ranked `absent_update`.

Thus status, confidence, escalation, and the ranking head are stable, while near-threshold themes are extractor-sensitive.

### Four defects found only by the live run

1. **Prompt implied single-label output.** Rewording it to lead with exhaustive multi-label classification raised multi-theme records from 4% to 32%, matching the lexicon and retaining secondary clauses.
2. **Output truncation looked like model failure.** Exhaustive replies exceeded the 2,000-token cap and produced partial JSON. The client now reports `stopReason` and the budget explicitly; the cap is 6,000.
3. **Theme-keyed titles could be false.** Bedrock mapped an influencer-seeding bullet to `supply_delay`, producing the false title “A replenishment PO is late.” Titles now take the entity from the routed problem and condition from the theme: `CMP-05 (influencer seeding shipment): a delay is reported and not resolved`.
4. **Contradictions could disappear.** Detection listened only for `coverage_claim`; Bedrock used `cross_team_conflict`, removing the reversal and its confidence reducer. Any `CONTRADICTION_CLAIM_THEMES` theme can now carry a position; claims are deduplicated per bullet, and a contradiction requires an actual positive claim because two negative reports corroborate rather than conflict.

All runs still produced eight fields: defects 1–2 reduced extraction quality, while 3–4 silently altered report meaning. Stubbed clients could not reveal them.

### Extraction contract and fallback

Every extraction is a frozen `ThemeExtraction` with source file, real locator, vocabulary-bound theme, allowed polarity, source-substring span, and confidence. [`app/extraction/validator.py`](app/extraction/validator.py) rejects and counts:

1. themes outside the 20-value vocabulary in [`app/extraction/schema.py`](app/extraction/schema.py);
2. spans that are not literal substrings of submitted text;
3. locators not included in the request; and
4. responses that do not parse as schema-valid JSON.

If more than 34% of a source is rejected (`LLM_MAX_REJECTION_SHARE`), that entire source uses the lexicon.

Missing `boto3`, expired credentials, client errors, throttling after three bounded retries, and timeouts each log one grouped warning to standard error and fall back per source. Metadata records the reason, confidence becomes Low, and fallback triggers human review. Dependency import is lazy, so offline runs never touch `boto3`; tests verify both its absence from `sys.modules` and operation when import is blocked. Injected clients test hard failure and mostly hallucinated spans through the full pipeline.

## 6. Analysis policy

Every threshold and its observed rationale live in [`app/policy.py`](app/policy.py).

### Inventory coverage

`coverage_with_incoming = (units_available + units_incoming) / expected_launch_week_demand`

The 79 observed rows have a uniquely large 17.4-point gap between 49.26% and 66.67%; the next largest is 6.2 points. All 46 `in_stock` rows are above it and all 33 shortfall rows below it. `COVERAGE_SHORTFALL_MAX = 0.58` lies inside; any boundary from 0.50 through 0.66 classifies all rows identically, as a test proves. On-hand-only coverage destroys this separation, so both measures are computed and on-hand is disclosed when inbound is not credible.

Status distinguishes overlapping coverage ranges:

- `backordered` is an unrecoverable Supply risk because a supplier PO without a revised date is outside launch-team control.
- `pending_buy_confirmation` is a recoverable Decision risk because the team controls it.

Other policies:

- `COVERAGE_SEVERE_MAX = 0.35`: bottom of the observed shortfall range; Critical.
- `THEME_MATERIAL_SHARE = 0.25`: observed themes are bimodal; waistband is 35%/39%, all others at most 15%, and any boundary from 0.16 to 0.33 gives the same answer.
- `CAMPAIGN_DEPENDENCY_SLACK_DAYS = 2`: observed gap between CMP-04 due 3/08 and paid media starting 3/10 leaves no absorbing room.
- `CORROBORATION_ESCALATION_MIN = 3`: three independent agreeing files strengthen a finding; SL-103 has four.
- `CORROBORATION_ESCALATION_CEILING = High`: corroboration alone never creates Critical severity.
- `ACTION_URGENCY_IMMEDIATE_DAYS = 7`: within one working week there is no replanning room.

Ranking is lexicographic—not weighted—by severity, recoverability, risk class, magnitude, then risk identifier (ID). This avoids unsupported weights. Recoverability intentionally precedes magnitude, so unrecoverable SL-101 at $31,044 outranks recoverable SL-103 at $88,416. Tests pin that order and ensure the total key has no ties. Markdown shows a rationale and JSON a full `score_breakdown`.

CMP-04’s timing risk is not hardcoded: its prose dependency on CMP-01 becomes a `task_dependency` theme and is cross-referenced with CMP-01’s blocked status and paid-media date. The tension among those facts creates the risk.

## 7. Evidence, incomplete data, and conflict

Every risk has a resolvable `EvidenceRef`. Locator forms are CSV row plus primary key, catalog JSON path, campaign task ID, Markdown review ID, or note date plus bullet index. Tests independently reread all six files, resolve every emitted locator, verify row keys, and require quoted fragments to be literal source substrings.

Derived citations include their operands—for example, SL-101 carries available 17, incoming 6, expected 87, unmet 64, and exposure $4,992—so arithmetic can be checked without rerunning.

Each source loads independently. Missing, empty, or malformed input degrades rather than aborts: Data Gaps names it, confidence falls, and human review escalates. Only no usable input is fatal: exit `1` and no report.

Verified degradation:

- deleting returns preserves risks from five sources and keeps waistband evidence only from reviews;
- corrupting campaign data removes its citations while notes retain CMP-01 at Medium, explicitly single-source;
- deleting catalog reports shortfall in units, not a false $0;
- a malformed CSV row is dropped with a warning while 78 valid rows remain; and
- empty or nonexistent `--data-dir` exits `1`.

Nothing is silently dropped. Notes normally attach to a structured-source finding; if that source cannot load, `orphaned_signal_findings` in [`app/analysis/notes.py`](app/analysis/notes.py) emits a lower-severity, lower-confidence standalone risk. It emits nothing on a clean run.

Conflicts use: **the newest dated statement wins, then is checked against structured computation; claims are never averaged or resolved first-read-wins.** For SL-101, the negative 2026-02-26 position supersedes 2026-02-10 positive and 2026-02-17 negative claims, then agrees with inventory: 6 of 27 stock keeping units (SKUs) are below band, worst `SL-101-SAB-2X` at 26%. A team reversing itself lowers confidence, and superseded claims remain visible with date and polarity.

Uncertainty rules:

- Unquantified impact—such as Louisville warehouse management system (WMS) capacity “up to 30%” pending third-party logistics provider (3PL) confirmation—keeps full severity but reduced confidence.
- A repeatedly slipped ETA, such as “early next week” for two updates, is not evidence of progress.

## 8. Human review, status, and confidence

Pure function `determine_escalation` independently triggers review for:

- `leadership_decision_open`;
- any `critical_risk`;
- an `unresolved_contradiction`;
- overall `status_at_risk_or_worse`;
- `data_source_failure`; or
- `extraction_fallback`.

The report names fired triggers; three fire on sample data, and each is tested alone and end to end.

Confidence uses itemized reducers and raisers, not a numeric score. Low is reserved for a compromised evidence base, such as a failed source or an uncheckable fallback. With all files loaded and extracted return themes matching the independent human category on 18/18 returns, forecast uncertainty still yields Medium rather than Low.

## 9. Evaluation

`pytest` runs **141 tests offline, without credentials or `boto3`, in under one second**. Temporary malformed fixtures use `tmp_path`; `data/` is never modified.

Coverage includes:

- loaders: quoted CSV commas, Markdown segmentation, JSON paths, missing and malformed files, optional Excel workbook (XLSX) dependency behavior, invalid numeric values, and zero-demand SKUs;
- extraction: schema and span rejection, deterministic/free lexicon, four-call bound, fallback completeness, valid no-theme results, mute-client fallback, truncation diagnostics, and multi-label prompt requirements;
- analysis: expected computed risks, inert coverage gap, contradiction handling across labels and against numbers, correctly routed titles, once-per-return agreement, complete note routing, and the no-LLM-import boundary;
- scoring: SL-103 deduplication, High-but-not-Critical corroboration, required relative ranking, tie-free ordering, status/confidence/escalation ladders, pessimism under unreadable sources, and actions beyond the display cap;
- evidence and escalation: every locator and quotation resolves, and high risk names review triggers;
- CLI: all eight fields, byte-identical reruns across different `PYTHONHASHSEED` values, no sockets or `boto3`, all degradation cases, `Insufficient Data` for sparse benign input, no wall-clock substitution, and operation under `python -S`.

The strongest erosion guards are the AST import check, locator-resolution walk, and cross-process byte identity. Determinism is structural: explicit total sort keys, no `datetime.now()` in report content, a data-derived default date, and risk ID as final tiebreaker.

Offline stubs missed all four live-run defects because they return expected labels. Five regressions now pin those consequences and were verified to fail against pre-fix code.

### Six off-happy-path defects found by review

Each required inputs absent from the clean corpus, was reproduced, and now has a regression test:

1. **Absent data could report `Ready`.** One benign source plus five missing sources yielded `Ready`. `Insufficient Data` now sits between optimistic and pessimistic statuses; unreadable inputs can worsen but never improve a verdict, so found Critical evidence still means `Not Ready`.
2. **Computed contradiction checks claimed agreement unconditionally.** The check now returns supported polarity and compares it with the surviving claim; disagreement is stated and reduces confidence.
3. **Theme agreement counted labels instead of returns.** Multi-label data produced impossible “18 of 19” over 18 returns; it is now 18/18.
4. **Zero demand became zero coverage.** A divide-by-zero guard returned worst-case `0.0`; zero demand is now unassessable. Loaders also reject negative counts/prices and non-finite prices.
5. **The lexicon could “fall back” to itself.** Empty extraction is now valid. A non-lexicon client returning nothing gets a lexicon second look, counted as fallback only if the lexicon finds something.
6. **The eight-risk display cap also capped actions.** Actions now cover every risk at or above `ACTION_SEVERITY_FLOOR`; the sample has nine.

Defects 1–3 produced false reader-facing statements, 4 and 6 changed content, and 5 misreported pipeline health. All were confident-output failures, not crashes.

## 10. Design tradeoffs

- **Deterministic prose, LLM extraction only:** prose is more uniform, but every sentence is traceable and byte-reproducible; no uncomputed number or hallucinated risk can enter.
- **Lexicographic rather than weighted ranking:** less smooth, but fully auditable and free of invented weights. Time pressure and blast radius are printed but do not sort because top risks share a milestone.
- **String problem keys:** module conventions could diverge; a registry would prevent that, while a test currently guarantees all SL-103 findings merge.
- **Regular-expression note routing:** [`app/analysis/notes.py`](app/analysis/notes.py) uses an ordered table that will not generalize; tests make any unrouted bullet loud.
- **One validator for both extractors:** redundant for lexicon spans, but exercises validation on every offline run.
- **Watch items:** keep Top Risks capped at eight; JSON retains everything.

## 11. Known limitations

- One hardcoded launch context; multi-launch needs an ID through every layer.
- Heuristic contradiction detection groups selected themes by routed topic and polarity. It can miss non-polar or cross-topic disagreement. `resolved_position` is always nonempty, so `unresolved_contradiction` cannot currently fire; the model needs `resolved: bool`.
- The lexicon misses ambiguous wording that Bedrock can understand.
- XLSX support is a thin optional `openpyxl` wrapper without a real sample workbook.
- Comparable-product mapping is unvalidated; notes explicitly show unanswered questions about changed waistband construction.
- Authentication, authorization, and secret management are not implemented.
- Near-threshold themes are extractor-sensitive without disclosure; near misses should become fragility-labeled watch items.
- The vocabulary cannot represent a human claim that other themes are prevalent. A `theme_prevalence_claim` label would let notes corroborate computed shares.
- No full golden-report diff exists, only value-specific regressions.
- Prompt input truncation is only logged. `build_prompt` drops records after its character budget without a data gap or confidence penalty. Current maximum is 4,147 of 24,000 characters, but stable-locator chunking is needed for scale and finer caching.
- Unknown inventory statuses default to recoverable Supply, and duplicate product/task/return/SKU IDs are accepted; allowlists and uniqueness checks are needed.
- Malformed nonempty dates remain “usable” before later parsing silently removes timing analysis; dates should validate during mapping.
- Untrusted source text is not Markdown-escaped. Operator-owned inputs limit exposure today, but public publishing requires centralized escaping.
- Markdown and JSON writes are sequential, not atomic; interruption can leave mismatched versions.
- Policy declarations can drift: `ORDERING_FACTORS` documents rather than drives sorting, and `LLM_MAX_CALLS_PER_RUN` is declared but unenforced. They should become executable inputs or be removed.

## 12. Intentionally excluded

- Natural-language `--question`, because it invites untraceable answers and requires unsupported dispatch.
- Weighted ranking, because data does not justify weights.
- Separate `evals/` golden-report harness at prototype scope; tests pin critical values more diagnostically.
- Full XLSX parsing; no workbook is provided.
- Code-level cost modeling; batching, caching, input caps, and run accounting are implemented while production cost is documented.
- Multi-launch/multi-tenant operation.
- Retry/replay CLI; deterministic rerun is recovery.

## 13. Production roadmap

### Enterprise sources and policy

Replace loaders while preserving typed contracts and deterministic analysis:

- inventory: Snowflake query or change data capture (CDC) from enterprise resource planning (ERP), producing `InventoryRow`;
- catalog/PDP: catalog representational state transfer (REST) application programming interface (API), entity-tag (ETag) polling, and publish webhooks;
- campaign: Asana, Jira, or Airtable incremental API sync; structured dependencies replace prose extraction;
- feedback: paginated review API into append-only storage, extracted once and content-hash cached;
- returns: warehouse increments by `return_date`;
- notes: segment Confluence, Slack, or transcripts into dated, stable locators.

Only note routing and `COMPARABLE_PRODUCT_PROXY` should be replaced beyond loaders; the proxy should come from the merchandising system of record.

An agentic profiling step may sample changing schemas, infer types/cardinality, detect distribution gaps, and propose a candidate policy diff. It must never edit `app/policy.py` unattended. New evidence fields may be automatic; threshold changes alter conclusions and require human approval, `POLICY_VERSION` increment, and report diff.

### Permissions and secrets

Not implemented:

- Filter at ingestion by launch-level row access; post-report redaction would break totals and citations.
- Treat cost and margin as column-restricted. Users without price access receive unit exposure through the existing missing-price path.
- Citations inherit source access-control lists (ACLs). A risk with all evidence filtered must be removed with disclosure, never shown unsupported.
- Use least-privilege read-only service accounts for ingestion and on-behalf-of authorization at report read time, preventing cached-report leaks.
- Keep secrets only in environment variables, instance roles, or a secrets manager—never configuration, logs, or metadata. Raw model responses are not logged because they contain source text.

### Observability and evaluation

- Add run IDs and structured JSON-lines logs with stage, duration, cardinality, and outcome.
- Trace load, extract, analyze, score, and render at existing stage boundaries.
- Add golden-report diffs per fixture.
- Monitor per-theme share, rejection rate, and lexicon/model agreement against prompt versions.
- Promote 18/18 agreement with human return categories into a monitored accuracy metric.
- Record accept, dismiss, and reprioritize feedback against stable `risk_id`; clustered dismissals should justify policy review.

### Cost and latency

- Batch four text-source calls rather than roughly 60 record calls.
- Cache by record text plus prompt version; prompt bumps invalidate automatically.
- Keep Haiku for closed-vocabulary span extraction; harder reasoning should use a separate escalated call.
- Enforce and disclose `LLM_MAX_INPUT_CHARS_PER_CALL`.
- Preserve `--no-llm` as a complete zero-cost path and budget-cap fallback.
- Add per-run/per-day token ceilings using the same lexicon fallback.
- Offline latency is under one second; four Bedrock calls can run independently. Source freshness, not latency, is the constraint.

### Debugging, maintenance, and scale

- Persist exact input snapshots with run ID, `--as-of`, and `POLICY_VERSION` for byte-replayable history.
- Optionally dump loaded records, validated extractions, and pre-merge findings for adjacent-stage diffs.
- Keep old `PROMPT_VERSION` entries resolvable in a versioned registry; prompt version already keys cache and metadata.
- Pair centralized policy rationales with versioning and golden reports so threshold changes are owned and visible.
- Scale by enumerating launches and independently fan-out the pure pipeline; thread launch ID through loaders and output paths.
- Trigger reassessment on source change. Inventory-only changes skip cached LLM work.
- Alert on transitions, such as `Ready with Watch Items` → `At Risk`, new Critical risks, or human review changing to Yes.
- First replace two scale limits: source-batch truncation with stable-locator chunking, and the single-launch hand-written note-routing vocabulary with a learned approach.
