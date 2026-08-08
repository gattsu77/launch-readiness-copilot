# Launch Readiness Copilot — Implementation Specification
 
Prototype version: `0.1.0`  
Policy version: `2026-03-02.1`  
Default assessment date: `2026-03-02`

## 1. Purpose and source of truth

The product requirement document (PRD) asks for a small, fully local Python command-line interface
(CLI) that reads fragmented launch data and answers:

> Is this launch ready, what are the top risks, and what should the business do next?

The required result is not a general chatbot. It is a repeatable business workflow in which
structured calculations and decisions remain deterministic, while an optional large language model
(LLM) performs only narrow semantic extraction from prose.

## 2. Normative language

`MUST`, `MUST NOT`, `SHOULD`, and `MAY` are requirement words:

- **MUST / MUST NOT** describe behavior required for conformance.
- **SHOULD / SHOULD NOT** describe a preferred behavior that may have a documented exception.
- **MAY** describes optional behavior.

## 3. Goals

The prototype MUST:

1. run locally from a documented command;
2. require only Python 3.11 or newer on its default path;
3. load the six committed launch sources;
4. preserve the distinction between missing, failed, degraded, and clean sources;
5. calculate important signals that no source states directly;
6. extract themes from unstructured text through a controlled contract;
7. collapse matching signals from different files into one underlying risk;
8. preserve record-level evidence for every reported risk;
9. rank risks by an explicit, auditable order rather than an opaque weighted score;
10. resolve dated contradictions by an explicit rule;
11. produce all eight required report fields in Markdown and JavaScript Object Notation (JSON);
12. explain status, confidence, ranking, and human-review decisions;
13. degrade safely when one source or the optional model fails;
14. produce byte-identical output from identical inputs, options, policy, and extraction results.

## 4. Non-goals

The prototype MUST NOT be treated as:

- a natural-language question-answering system;
- a web service, user interface, scheduler, or event-driven application;
- a multi-launch or multi-tenant platform;
- a production integration with Snowflake, enterprise resource planning, warehouse management,
  catalog, project-management, or review systems;
- an authentication, authorization, or secret-management implementation;
- an autonomous policy-learning system;
- a weighted numerical risk-scoring engine;
- a replacement for human launch ownership.

Amazon Web Services (AWS) production architecture is discussed separately in
`docs/production-architecture-aws.md`; it is not implemented by this prototype.

## 5. Users and decisions

### 5.1 Primary reader

The primary reader is a merchandising or launch director who needs:

- one readiness status;
- a short ordered list of risks;
- evidence that can be checked against source records;
- named actions, owners, and urgency;
- a clear statement of uncertainty;
- a clear decision on whether human review is required.

### 5.2 Secondary reader

The secondary reader is an engineer or analyst who needs:

- stable machine-readable output;
- the reason behind every severity and rank;
- source load outcomes and extraction statistics;
- policy and prompt versions;
- reproducible behavior for debugging and regression testing.

## 6. Terminology

- **Finding:** one observation emitted by one analysis module before deduplication.
- **Problem key:** the stable key that says which underlying problem a finding belongs to.
- **Risk:** one deduplicated problem assembled from one or more findings.
- **Evidence reference:** a source filename, record locator, excerpt, and optional computed values.
- **Theme:** one of 20 code-owned labels used to classify customer or operational prose.
- **Polarity:** `negative`, `neutral`, or `positive`.
- **Span:** a literal substring quoted from the exact record sent to the extractor.
- **Lexicon:** the default offline extractor, implemented as hand-written text patterns.
- **Product detail page (PDP):** the shopper-facing page for one product style.
- **Stock keeping unit (SKU):** one product, color, and size inventory record.
- **Estimated time of arrival (ETA):** the expected completion or delivery time.
- **Purchase order (PO):** an order placed with a supplier.
- **Customer experience (CX):** the team handling customer-facing guidance and support.
- **Comma-separated values (CSV):** the tabular format used for inventory and returns.
- **Microsoft Excel Open Extensible Markup Language spreadsheet (XLSX):** the optional spreadsheet
  alternative for CSV sources.

### 6.1 Business assumptions

These assumptions are required to interpret the sample data and MUST remain visible in report
reasoning where they affect a conclusion:

1. The assessment date is `2026-03-02`, the latest dated launch note, unless the operator supplies
   `--as-of`.
2. Feedback from the already-live Soft Lounge line is a useful but imperfect proxy for the four
   unlaunched Spring Drop styles because of shared fabric and comparable construction.
3. Incoming units on a backordered row may miss launch because inventory has no arrival-date
   field and the dated notes report a delayed supplier commitment.
4. A blocked campaign task with no ETA is unrecoverable until a dated commitment exists.
5. `expected_launch_week_demand` is a business-owned forecast and is not independently challenged.
6. Every product in the catalog is intended for day one because no exclusion field exists.
7. A missing catalog price means exposure cannot be valued; it does not mean zero exposure.

The `0.58` inventory boundary comes from the only large gap in the committed coverage distribution:
all 33 shortfall rows are at or below `49.26%`, and all 46 in-stock rows begin at `66.67%`. The
`0.25` theme threshold separates recurring complaint themes from background observations in the
committed feedback. These thresholds are versioned policy, not model output.

## 7. System invariants

The following rules define the architecture:

1. Loaders parse and validate data but MUST NOT decide risk.
2. Extractors classify prose but MUST NOT count, score, rank, or write report prose.
3. Analysis modules produce immutable `Finding` objects with evidence.
4. Scoring reads no files and imports no model implementation.
5. The report renderer computes no business decision.
6. Every policy threshold MUST be named in `app/policy.py`.
7. Every risk MUST cite at least one resolvable source record.
8. Matching `problem_key` values MUST produce one risk, not duplicate risks.
9. Missing evidence MUST never make a launch appear safer.
10. The wall clock MUST NOT enter report content.
11. The default execution path MUST make no network call and require no credentials.
12. No unvalidated extraction candidate may reach analysis.

## 8. Architecture

```mermaid
flowchart LR
    Sources[Six local launch sources] ==> Loaders[Format loaders and typed source mapping]
    Loaders ==> Extraction[Validated semantic extraction]
    Loaders ==> Analysis[Five deterministic analysis domains]
    Extraction ==> Analysis
    Analysis ==> Findings[Evidence-carrying findings]
    Findings ==> Scoring[Merge severity rank status confidence escalation]
    Scoring ==> Report[Immutable readiness report]
    Report ==> Markdown[(Markdown report)]
    Report ==> Json[(JSON report)]

    classDef source fill:#4A7FBA,stroke:#3A6A9A,color:#fff
    classDef process fill:#D4813A,stroke:#B06A2A,color:#fff
    classDef compute fill:#7B68B8,stroke:#5A4F98,color:#fff
    classDef storage fill:#3AAF8F,stroke:#2A9070,color:#fff

    class Sources source
    class Loaders,Extraction process
    class Analysis,Findings,Scoring compute
    class Report,Markdown,Json storage

    linkStyle default stroke:#1a1a1a,stroke-width:3px,color:#000,font-weight:700
```

### 8.1 Module boundaries

- `app/cli.py`: arguments, output paths, console summary, and exit codes.
- `app/orchestrator.py`: stage order and extractor selection.
- `app/loaders/`: bounded reads, format parsing, typed coercion, and per-source outcomes.
- `app/extraction/`: vocabulary, request construction, validation, lexicon, and fallback.
- `app/llm/`: optional Bedrock client, prompts, protocol, token accounting, and cache.
- `app/analysis/`: inventory, catalog, campaign, feedback, and notes logic.
- `app/scoring.py`: deduplication, severity resolution, ranking, status, confidence, escalation,
  and actions.
- `app/policy.py`: named constants and their rationale.
- `app/report/`: Markdown and JSON rendering over the same `ReadinessReport`.
- `app/models.py`: immutable domain types and enums.

### 8.2 Domain-model flow

The principal narrowing sequence is:

`LoadResult and typed source records` → `ThemeExtraction` → `Finding` → `Risk` →
`ReadinessReport`

All domain records, findings, risks, actions, assessments, and reports MUST be immutable dataclasses
or enums.

## 9. Command-line contract

### 9.1 Default command

```bash
python -m app.cli --data-dir data --out out/report.md
```

The default command MUST:

- use the lexicon extractor;
- make no network request;
- require no third-party runtime package;
- create the destination directory when needed;
- write `out/report.md`;
- write `out/report.json` beside it;
- print launch name, status, confidence, review requirement, risk counts, and output paths.

### 9.2 Options

- `--data-dir PATH`: input directory; default `data`.
- `--out PATH`: Markdown destination; default `out/report.md`.
- `--json-out PATH`: optional JSON destination override.
- `--as-of YYYY-MM-DD`: fixed assessment date; default `2026-03-02`.
- `--llm none|bedrock`: extraction backend; default `none`.
- `--no-llm`: force the lexicon and override `--llm bedrock`.
- `--bedrock-model-id ID`: model override; environment fallback `BEDROCK_MODEL_ID`.
- `--bedrock-region REGION`: region override; environment fallback `BEDROCK_REGION`, then
  `AWS_REGION`.
- `--no-cache`: bypass the model-response cache.
- `--quiet`: suppress informational and warning logs below the error level.

### 9.3 Exit codes

- `0`: report files written successfully.
- `1`: no usable source exists, the data directory is invalid, or an output file cannot be written.
- `2`: command-line parsing error or invalid `--as-of` date.

An invalid assessment date MUST be rejected before loading or analysis begins.

## 10. Input contract

### 10.1 General loading rules

- Each input file MUST be read as Unicode Transformation Format 8-bit (UTF-8) text.
- A read MUST be bounded to 8 MiB per file.
- Undecodable bytes MUST be replaced rather than crashing the entire source.
- A missing file MUST produce `LoadStatus.MISSING`.
- An unreadable, empty, unsupported, or unparseable file MUST produce `LoadStatus.FAILED`.
- A file with usable records and warnings MUST produce `LoadStatus.DEGRADED`.
- A clean file with usable records MUST produce `LoadStatus.OK`.
- A parsed source that maps to zero usable typed records MUST be marked failed.
- Source failures MUST be disclosed in the report.
- The run MUST continue while at least one source is usable.
- The run MUST fail loudly when no source is usable.

### 10.2 Source resolution

The six logical sources are fixed:

1. `product_catalog.json`
2. `inventory.csv`, with `inventory.xlsx` as the lower-priority alternative
3. `customer_feedback.md`
4. `returns_data.csv`, with `returns_data.xlsx` as the lower-priority alternative
5. `campaign_checklist.json`
6. `launch_notes.md`

When both CSV and XLSX variants exist, CSV MUST win.

### 10.3 Product catalog

The catalog MUST be a JSON object with a `products` list. Each usable product requires
`product_id`. Supported fields are:

- `product_id`
- `name`
- `category`
- `colors`
- `sizes`
- `price_usd`
- `description`
- `care_instructions`
- `primary_fabric`
- `image_urls`
- `pdp_status`
- `last_updated`

`price_usd` MUST be finite and non-negative when supplied. Null, empty-string, and empty-list
absence MUST remain distinguishable for evidence wording.

Catalog evidence locators MUST use a JSON path such as `products[2].pdp_status`.

### 10.4 Inventory

Each usable inventory row requires:

- `sku`
- `product_id`
- `color`
- `size`
- `warehouse`
- `units_available`
- `units_incoming`
- `expected_launch_week_demand`
- `status`

The three numeric fields MUST be integers greater than or equal to zero. A row with invalid required
counts MUST be dropped with a warning.

Coverage MUST be computed, never read:

```text
coverage_on_hand = units_available / expected_launch_week_demand
coverage_with_incoming = (units_available + units_incoming) / expected_launch_week_demand
unmet_units_with_incoming =
    max(0, expected_launch_week_demand - units_available - units_incoming)
```

A row with zero expected demand MUST have no coverage question and MUST NOT become a shortfall.

Inventory locators MUST use data-row ordinal plus SKU, for example
`row 16, SKU SL-101-SAB-2X`.

### 10.5 Returns

Each usable return requires `return_id`. Supported fields are:

- `return_id`
- `product_id`
- `product_name`
- `sku`
- `color`
- `size`
- `return_reason_category`
- `return_reason_detail`
- `days_to_return`
- `return_date`

The CSV parser MUST honor quoted commas. `RTN-8806` and `RTN-8815` are explicit regression cases.
Return locators MUST use row ordinal plus return identifier.

### 10.6 Campaign checklist

The campaign source MAY provide:

- `launch_id`
- `launch_name`
- `launch_date`
- `paid_media_start_date`
- `email_send_date`
- `influencer_seeding_date`
- `campaign_tasks`

Each usable task requires `task_id`; supported task fields are `task_name`, `owner_team`, `status`,
`due_date`, and `notes`.

Missing milestone dates MUST generate warnings and skip checks that depend on them. Task locators
MUST use `task TASK-ID`.

### 10.7 Customer feedback

Reviews MUST be segmented from headings shaped like `**Review #NNNN**`. The loader SHOULD parse
product name, size, star rating, review date, verified-purchase flag, and blockquoted body.

Wrapped review lines MUST be normalized into one whitespace-collapsed record. A review with no body
MUST generate a warning. The locator MUST be `Review #NNNN`.

### 10.8 Launch notes

Notes MUST be segmented from dated headings shaped like `## YYYY-MM-DD` followed by bullets.
Wrapped bullet lines MUST be normalized into one record. Locators MUST use date plus one-based
bullet index, such as `2026-02-26 bullet 2`.

## 11. Extraction contract

### 11.1 Scope

Only four text-source groups enter extraction:

1. customer review bodies;
2. return-reason details;
3. dated launch-note bullets;
4. campaign-task notes.

One batched request MUST be built per non-empty source group. Therefore a run makes at most four
client extraction requests regardless of record count. Transient-error retries may increase the
number of provider attempts beyond four.

### 11.2 Closed vocabulary

Customer themes:

- `fit_waistband_rolling`
- `fit_runs_small`
- `fit_sizing_chart_mismatch`
- `fit_true_to_size`
- `quality_pilling`
- `quality_seam_failure`
- `quality_fabric_positive`
- `wrong_item_shipped`
- `changed_mind`

Operational themes:

- `coverage_claim`
- `supply_delay`
- `unresolved_decision`
- `leadership_decision_pending`
- `unquantified_operational_impact`
- `absent_update`
- `hedged_or_slipped_eta`
- `cross_team_conflict`
- `legal_hold`
- `task_dependency`
- `content_incomplete`

Only the five negative customer themes may become feedback risks:
`fit_waistband_rolling`, `fit_runs_small`, `fit_sizing_chart_mismatch`, `quality_pilling`, and
`quality_seam_failure`.

### 11.3 Candidate schema

Every extraction candidate MUST contain:

- `locator`
- `theme`
- `polarity`
- `span`
- `confidence`

The validator MUST reject a candidate when:

- it is not a JSON object;
- a required field is absent;
- its locator was not in the request;
- its theme is outside the closed vocabulary;
- its theme is not allowed for that source type;
- polarity is not negative, neutral, or positive;
- span is empty or not a literal substring of the source record;
- confidence is not numeric or falls outside `0.0` through `1.0`;
- the same locator-theme pair already appeared.

Accepted extractions MUST sort by locator and theme.

### 11.4 Lexicon mode

The lexicon MUST be:

- the default extraction path;
- deterministic;
- offline;
- free;
- subject to the same validator as model output;
- the fallback for each failed model source.

### 11.5 Bedrock mode

Bedrock mode MAY be enabled with `--llm bedrock`.

The default model is `us.anthropic.claude-haiku-4-5-20251001-v1:0` in `us-east-1`.
Calls MUST use temperature `0.0` and a maximum output of 6,000 tokens.

The client MUST:

- use the standard `boto3` credential chain;
- never log or write credentials;
- retry only transient service errors;
- attempt no more than three calls per source;
- use exponential delays beginning at 0.5 seconds;
- identify output-cap truncation separately from malformed model output;
- return errors as data instead of raising them into the pipeline.

### 11.6 Prompt and cache controls

- Input per model call MUST stop at 24,000 characters.
- Prompt version MUST be recorded in run metadata.
- The local cache key MUST cover prompt version, model identifier, system prompt, and exact user
  prompt.
- Cache keys MUST be secure hash algorithm 256-bit (SHA-256) digests.
- A corrupt cache entry MUST behave as a cache miss.
- A cache-write failure MUST degrade performance only, not correctness.

### 11.7 Per-source fallback

A model source MUST fall back to the lexicon when:

- the client returns an error;
- more than 34% of candidates fail validation;
- the model returns no usable theme but the lexicon finds one.

An empty result is valid when the lexicon also finds nothing. Fallback MUST be per source, not per
run. The cause and affected sources MUST appear in metadata and logs.

## 12. Analysis requirements

### 12.1 Shared context

Analysis receives only:

- the fixed assessment date;
- launch dates and identity;
- typed source records;
- validated extractions.

Date arithmetic MUST return unknown rather than inventing zero when a date is missing or malformed.
Catalog prices MUST resolve by `product_id`; a missing price MUST return unknown, never `$0`.

### 12.2 Inventory analysis

Inventory rows below `0.58` coverage with incoming MUST be grouped by product and inventory status.

Severity MUST use the worst row in a group:

- below `0.35`: Critical;
- at least `0.35` and below `0.58`: High.

Rows at least `0.58` and below `0.85` MUST produce one Low watch finding.

Risk class and recoverability MUST depend on status:

- `backordered`: Supply, unrecoverable;
- `pending_buy_confirmation`: Decision, recoverable;
- `in_stock`: Supply, recoverable.

For `pending_buy_confirmation`, the problem key MUST merge into
`style-day-one-readiness:PRODUCT-ID`. Other shortfalls MUST use
`inventory-shortfall:PRODUCT-ID`.

Magnitude MUST be unmet units multiplied by catalog price when a price exists. Without a price,
the same risk MUST remain and report units only.

For `backordered` rows, both with-incoming and on-hand shortfalls MUST be disclosed, supported by
dated note evidence about inbound credibility.

At most the three worst-covered inventory rows per group SHOULD appear as direct row evidence.

### 12.3 Catalog analysis

A style-level PDP finding MUST be produced when:

- `pdp_status` is `draft`;
- `description` is absent;
- `image_urls` is absent.

These gaps MUST share `style-day-one-readiness:PRODUCT-ID` so they can merge with inventory,
campaign, and note signals about the same style.

`care_instructions` MUST be analyzed across the catalog, not repeated once per style. All affected
styles MUST produce one `pdp-field:care_instructions` finding because the gap has one owner and one
fix.

Missing description or imagery and draft status are High. Missing care instructions starts Medium
and may be promoted through corroboration.

### 12.4 Campaign analysis

Task dependency edges MUST be recovered from validated `task_dependency` spans by extracting known
`CMP-NNN` identifiers. A task MUST NOT depend on itself or an unknown task.

A dependency risk MUST be created when the upstream task is incomplete. Its severity is High. Its
reason MUST disclose when:

- the downstream task has two days or less between its due date and the next milestone;
- the upstream task is blocked with no ETA.

The risk MUST use `campaign-dependency:UPSTREAM-ID`, cite both tasks, calculate the threatened
milestone from dates, and list both owner teams.

An incomplete task with a due date before the assessment date MUST produce a Medium overdue
finding unless it is already represented as the upstream head of a dependency chain.

An on-time incomplete task MUST be emitted only when its note links it to a known PDP field or one
style. It MUST merge into that underlying problem instead of becoming a duplicate campaign risk.

### 12.5 Feedback and returns analysis

For each negative customer theme, analysis MUST calculate:

```text
review_share = distinct matching review locators / total reviews
return_share = distinct matching return locators / total returns
```

A theme is material when either share is at least `0.25`.

- Material in both independent sources: High.
- Material in only one source: Medium.
- Material in neither source: no finding.

The finding MUST state that the data describes an already-live comparable line, not the unlaunched
styles. It MUST carry the comparable-product assumption as a confidence reducer.

Theme agreement MUST compare extracted return themes with the human-written
`return_reason_category`. A return counts once and agrees when any mapped extracted theme matches
its category. Unmapped themes are excluded from the comparison.

### 12.6 Notes analysis

Every note extraction MUST be routed to a named problem key using the ordered topic routes in
`app/analysis/notes.py`. Route order matters and first match wins.

Notes may create their own findings for:

- leadership decision pending;
- unquantified operational impact;
- cross-team conflict;
- hedged or repeatedly slipped ETA;
- supply delay;
- unresolved decision.

Other note themes MUST become supporting evidence on the structured finding with the same problem
key.

If supporting note evidence has no structured finding because its source is unavailable, it MUST
survive as a Medium orphaned-signal finding with reduced confidence.

Leadership decisions MUST be Critical. Unquantified operational impact and cross-team conflict MUST
be High. Slipped ETA MUST start Medium.

### 12.7 Contradiction resolution

Claims with themes `coverage_claim`, `supply_delay`, or `cross_team_conflict` MAY participate in a
contradiction.

Claims MUST be grouped by routed topic and ordered by date. A contradiction requires at least one
positive claim and at least one opposing claim; multiple teams agreeing that something is broken
are corroboration, not contradiction.

Resolution MUST:

1. choose the most recent dated position;
2. never average claims;
3. never use first-read-wins;
4. compare the surviving claim with the computed structured value when available;
5. disclose whether the computed value confirms or refutes the surviving claim;
6. list all superseded claims and their evidence;
7. reduce confidence when the same team reverses its own position.

## 13. Risk assembly and ranking

### 13.1 Deduplication

Findings MUST group by exact `problem_key`. Each group becomes one risk.

Within a merged group:

- the lead title MUST come from the hardest severity, then domain precedence, then stable finding
  identifier;
- evidence MUST deduplicate by filename, locator, and excerpt;
- corroborating sources MUST be the distinct filenames in evidence;
- base severity MUST be the hardest proposed severity;
- magnitude MUST use magnitude-kind precedence, then the larger value;
- any unrecoverable contributor MUST make the risk unrecoverable;
- the earliest threatened milestone MUST win;
- contributing finding identifiers MUST be retained.

### 13.2 Corroboration promotion

Three or more independent source files confirming one problem MUST promote severity by one step,
but never above High. Corroboration alone MUST NOT create a Critical risk.

### 13.3 Stable risk identifiers

Risk identifiers MUST derive from the uppercased problem key, with non-alphanumeric runs converted
to one hyphen and the prefix `RISK-`.

Example:

`campaign-task:CMP-05` → `RISK-CAMPAIGN-TASK-CMP-05`

The identifier MUST remain stable when rank position changes.

### 13.4 Ranking order

Risks MUST sort lexicographically by:

1. severity: Critical, High, Medium, Low;
2. recoverability: unrecoverable before recoverable;
3. risk class: Supply, Operational, Decision, Execution, Content, Quality;
4. magnitude kind:
   - unmet demand in United States dollars;
   - unmet units;
   - styles blocked;
   - tasks blocked;
   - share of reviews;
   - signal count;
5. descending magnitude value;
6. stable risk identifier.

No weighted sum may replace this order.

### 13.5 Display and action boundaries

- Top Risks MUST exclude Low risks and contain at most eight entries.
- Everything outside that displayed list MUST appear under Watch Items.
- Every Medium-or-worse risk with a defined action MUST receive an action even when it falls beyond
  the eight-risk display limit.
- Low risks MUST NOT generate pre-launch actions.

## 14. Overall status

Status MUST follow the worst applicable rule:

1. one or more Critical risks → **Not Ready**;
2. otherwise, one or more High risks → **At Risk**;
3. otherwise, any missing or failed source → **Insufficient Data**;
4. otherwise, one or more Medium risks → **Ready with Watch Items**;
5. otherwise → **Ready**.

Missing sources MAY worsen an optimistic result but MUST NOT improve an already pessimistic result.
A degraded source with usable records does not by itself force Insufficient Data.

## 15. Confidence

Confidence begins High. It steps down based on:

```text
net = number of distinct reducers - number of distinct raisers
net <= 0  -> High
net 1..3  -> Medium
net >= 4  -> Low
```

Supported reducers are:

- a team reversed its assessment;
- an impact is an unconfirmed range;
- an ETA was restated;
- inbound arrival dates are missing;
- feedback uses a comparable-product proxy;
- a note signal cannot be checked against its missing structured source;
- the latest claim contradicts the computed value;
- a source has failed or warned;
- extraction fell back;
- a launch-date decision remains open.

Supported raisers are:

- all six sources loaded cleanly;
- a High or Critical risk is corroborated by at least three sources;
- extracted return themes agree with structured categories at a rate of at least `0.80`.

The report MUST print every reducer and raiser by name. Confidence MUST describe the evidence base,
not duplicate severity.

## 16. Human review

Human Review Required MUST be `Yes` when any of these triggers fires:

- a launch-date decision awaits leadership;
- at least one Critical risk exists;
- a contradiction has no resolved position;
- status is At Risk or Not Ready;
- any source is unusable;
- extraction fell back.

The report MUST list the trigger text. It MUST NOT expose a bare Boolean without explanation.

Current limitation: contradiction objects always receive a non-empty resolved position, so the
unresolved-contradiction trigger is present but cannot fire with the current model.

## 17. Recommended actions

Actions MUST be deterministic templates attached to findings, not model-generated advice.

For each actionable risk:

- choose the highest-precedence finding with a non-empty action;
- emit at most one action for identical action text;
- assign sequential identifiers `ACT-01`, `ACT-02`, and so on without gaps;
- carry a named owner, defaulting to `Unassigned`;
- cite the risk identifier and severity reason in the rationale.

Urgency MUST be:

- `immediate` at seven days or fewer to the threatened milestone;
- `this week` at eight through fourteen days;
- `before launch` when more than fourteen days remain or timing is unknown.

## 18. Evidence and traceability

Every `EvidenceRef` MUST contain:

- `source_file`;
- `locator`;
- non-empty `excerpt`;
- `values`, when computed inputs or useful structured fields exist.

Evidence MUST satisfy:

1. every locator resolves to a real record;
2. every Markdown span is a literal substring of its normalized record;
3. every quoted fragment exists in the cited source;
4. every risk has at least one citation;
5. every source claimed as corroboration has corresponding evidence;
6. computed evidence carries enough inputs to re-create the calculation;
7. JSON preserves every citation rendered in Markdown.

Run metadata MUST record:

- assessment date;
- resolved data directory;
- policy version;
- prompt version;
- extraction mode and model identifier;
- accepted and rejected theme counts;
- rejection reasons;
- fallback state and cause;
- model-call and cache-hit counts;
- input and output tokens;
- estimated model cost;
- per-source status, usable-record count, and warning count.

## 19. Output contract

### 19.1 Required fields

Both formats MUST provide these eight fields in this order:

1. Launch Name
2. Overall Readiness Status
3. Executive Summary
4. Top Risks
5. Evidence / Citations
6. Recommended Actions
7. Confidence Level
8. Human Review Required (Yes/No)

Allowed additional sections are:

- Contradictions Resolved
- Watch Items
- Data Gaps and Caveats
- Run Metadata

### 19.2 Executive summary

The executive summary MUST be assembled from deterministic templates. It SHOULD include:

- assessment date, launch identity, days to launch, and status reason;
- highest-ranked risk and severity reason;
- total inventory exposure in dollars or units;
- upcoming milestones;
- extraction agreement against structured return categories.

No model-generated summary may replace it.

### 19.3 Markdown

Markdown MUST:

- use the eight required headings exactly;
- show each risk's identifier, severity, class, magnitude, blast radius, sources, recoverability,
  threatened milestone, and printed rank derivation;
- group citations by risk;
- show action owner, urgency, rationale, and addressed risk;
- list confidence reducers and raisers;
- list human-review triggers;
- end with run metadata.

### 19.4 JSON

JSON MUST:

- be valid standards-compliant JSON with no `NaN` or infinity token;
- be UTF-8 and end with a newline;
- keep a stable key order;
- include `required_fields`;
- include all risk details, score breakdowns, contributing findings, evidence, actions, confidence,
  escalation, watch items, contradictions, data gaps, and run metadata.

## 20. Determinism

For fixed inputs and options:

- the assessment date MUST come from `--as-of`, not the wall clock;
- records, themes, findings, risks, evidence, actions, warnings, and metadata MUST use stable
  ordering;
- model temperature MUST be zero;
- cache identity MUST include model and prompt versions;
- JSON key order MUST be stable;
- a second in-process run MUST be byte-identical;
- a subprocess run MUST match an in-process run.

The only accepted differences between lexicon and Bedrock modes are those caused by different
validated theme assignments and their deterministic downstream consequences.

## 21. Failure and degradation behavior

- One malformed row MUST warn and be skipped without dropping usable sibling rows.
- A truncated CSV row MUST retain rows parsed before it where possible.
- A missing or corrupt source MUST become a named data gap, not an unhandled exception.
- A missing catalog price MUST remove dollar valuation but preserve unmet units and severity.
- A missing campaign source MUST not erase note-only signals about campaign problems.
- A Bedrock failure MUST fall back for that source and still produce all eight fields.
- A source-level rejection share above 34% MUST discard all model output for that source.
- No usable source MUST terminate with exit code `1`.
- Invalid output paths MUST terminate with exit code `1`.
- Invalid dates MUST not be treated as “today.”

## 22. Security and privacy

The prototype MUST:

- resolve the supplied data directory to an absolute existing directory;
- bound input reads;
- use actual CSV and JSON parsers rather than string splitting or evaluation;
- reject impossible numeric values before business logic;
- never use `eval`, `exec`, or shell execution on source content;
- obtain Bedrock credentials only through the standard AWS client chain;
- never log credentials or raw model responses;
- keep cache filenames derived from locally computed SHA-256 digests;
- reject fabricated model locators and quotations;
- avoid exposing stack traces through normal CLI error handling.

Known boundary: source text is operator supplied, and the Markdown renderer does not escape raw
HyperText Markup Language (HTML). Reports MUST NOT be published to an untrusted rendering surface
without centralized escaping.

## 23. Dependencies and performance

Runtime requirements:

- Python `>=3.11`;
- no default third-party dependency;
- optional `boto3==1.35.49` for Bedrock;
- optional `openpyxl==3.1.5` for XLSX;
- `pytest==8.3.3` for development tests.

Observed committed-data performance:

- offline run: under one second, zero network calls, zero model cost;
- cold live Bedrock run: four calls, 4,388 input tokens, 5,140 output tokens, approximately
  `$0.030`, approximately 27 seconds;
- cached Bedrock replay: four cache hits and no model call.

The prototype optimizes for correctness and auditability before throughput.

## 24. Current observability

The report itself is the primary audit artifact. It records score breakdowns, contributing
findings, evidence, extraction statistics, versions, and source outcomes.

Runtime logging is intentionally limited to:

- Bedrock selection and failures;
- retries and throttling;
- input truncation;
- candidate rejection counts;
- per-source fallback;
- unreadable or unwritable cache entries.

The current prototype does not emit stage timings, run identifiers, pre-merge finding dumps, or
structured traces. Therefore it explains why a reported risk ranked where it did, but not always
which stage dropped a signal that never reached the report.

## 25. Acceptance baseline for committed sample data

Running the default command over committed `data/` MUST produce:

- launch name: `Soft Lounge Spring Drop`;
- 13 days between the assessment date and launch date;
- status: **Not Ready**;
- status reason: three Critical risks independently gate launch;
- confidence: **Medium**;
- human review: **Yes**;
- eight Top Risks;
- two Watch Items;
- nine Recommended Actions;
- one resolved contradiction about SL-101 inventory coverage;
- one structural data gap for the missing inbound arrival date;
- `$119,460` aggregate unmet-demand exposure across the two dollar-valued risks;
- 47 risk citations spanning all six sources;
- 77 accepted lexicon themes and zero rejected themes;
- agreement with the human return category on 18 of 18 compared returns.

All six source results MUST be clean, with these usable-record counts:

- four products;
- 79 inventory rows;
- 20 reviews;
- 18 returns;
- eight campaign tasks;
- 16 launch-note bullets.

`docs/example-report.md` and `docs/example-report.json` are the canonical committed artifacts for
this baseline. Files under `out/` are working outputs and MUST NOT be treated as reference artifacts;
they may represent a different extraction mode or an older run.

Top Risks MUST appear in this order:

1. `RISK-INVENTORY-SHORTFALL-SL-101` — Critical Supply —
   `$31,044` and 398 unmet units.
2. `RISK-STYLE-DAY-ONE-READINESS-SL-103` — Critical Decision —
   `$88,416` and 1,842 unmet units.
3. `RISK-LAUNCH-DATE-DECISION` — Critical Decision.
4. `RISK-DC-MIGRATION-CAPACITY` — High Operational.
5. `RISK-CAMPAIGN-DEPENDENCY-CMP-01` — High Execution.
6. `RISK-THEME-FIT-WAISTBAND-ROLLING` — High Quality —
   7 of 20 reviews and 7 of 18 returns.
7. `RISK-THEME-FIT-RUNS-SMALL` — High Quality —
   6 of 20 reviews and 5 of 18 returns.
8. `RISK-PDP-FIELD-CARE-INSTRUCTIONS` — High Content —
   three affected styles.

Watch Items MUST contain:

- `RISK-CAMPAIGN-TASK-CMP-05` — Medium Execution;
- `RISK-INVENTORY-THIN-COVER` — Low Supply, seven SKUs.

The three human-review triggers MUST be:

- unresolved decision awaiting leadership;
- at least one Critical risk;
- overall status At Risk or worse.

### 25.1 Measured Bedrock characterization

The following is a measured comparison, not a stable conformance baseline for a hosted model. With
prompt version `v2` and the recorded Claude Haiku 4.5 responses:

- status remains Not Ready;
- confidence remains Medium with the same reducers and raisers;
- human review remains Yes with the same triggers;
- the executive summary and three Critical risks remain unchanged;
- 75 themes are accepted and none rejected;
- `RISK-CAMPAIGN-TASK-CMP-05` moves from a Medium watch item to High rank 4 because the model reads
  its note as a supply delay;
- `RISK-THEME-FIT-RUNS-SMALL` disappears because its shares fall below the 25% materiality line;
- the result contains eight Top Risks and one Watch Item.

These differences are allowed because extraction mode may change validated theme assignments.
All downstream calculations and decisions still follow the deterministic rules in this
specification.

## 26. Automated verification

The complete suite MUST pass:

```bash
pytest
```

The current suite contains 141 tests and covers:

- format parsing and typed validation;
- quoted CSV commas and stable locator grammar;
- missing, malformed, empty, and partially usable inputs;
- impossible counts, non-finite prices, and zero demand;
- extraction schema, closed vocabulary, exact spans, deduplication, batching, and fallback;
- offline determinism and zero-network operation;
- live-model regressions encoded as offline tests;
- all five analysis domains;
- temporal contradiction behavior;
- cross-file merge and evidence deduplication;
- ranking total order and printed derivation;
- status, confidence, escalation, actions, and urgency;
- all eight report fields in both formats;
- locator resolution, verbatim evidence, and computed inputs;
- byte identity in-process and across a subprocess.

Changes to policy, analysis, scoring, extraction, or rendering MUST add or update tests that pin the
intended report consequence.

## 27. Known limitations

These are implementation facts, not future requirements:

1. Exactly one launch is supported.
2. Note routing is an ordered, scenario-specific regular-expression table.
3. Contradiction detection is heuristic and cannot represent an unresolved contradiction.
4. The comparable-product mapping is hand-written and unverified.
5. The lexicon misses ambiguous paraphrases that a model may understand.
6. Themes near the 25% threshold can appear in one extraction mode and disappear in another.
7. The vocabulary cannot represent a note that summarizes the prevalence of other themes.
8. XLSX support has no committed sample workbook.
9. Prompt truncation appears only in logs and does not lower confidence or create a data gap.
10. Duplicate business identifiers and unknown inventory statuses are not rejected.
11. Malformed non-empty date strings may suppress timing logic without degrading the source.
12. Markdown does not escape untrusted source text.
13. Markdown and JSON writes are sequential rather than atomic.
14. `ORDERING_FACTORS` documents but does not execute the rank key.
15. `LLM_MAX_CALLS_PER_RUN` is declared but not enforced directly.
16. No golden full-report diff harness exists.
17. No authentication, authorization, service application programming interface (API), scheduler,
    or production secret manager exists.

## 28. Production evolution constraints

A future production implementation SHOULD preserve:

- typed source records as the boundary between ingestion and analysis;
- immutable, addressable evidence;
- deterministic analysis, scoring, and rendering;
- policy and prompt versioning;
- per-source model fallback;
- stable risk identifiers;
- report completeness under partial failure.

Production ingestion MAY replace local files with warehouse queries or service APIs. It MUST NOT
silently change thresholds or conclusions. New thresholds require human review, a policy-version
bump, regression evidence, and a documented rationale.

## 29. PRD traceability

- Local Python CLI → sections 3, 9, and 23.
- Six mock files → sections 10 and 25.
- Exactly eight report fields → section 19.
- Record-level citations → sections 10, 18, and 19.
- Deterministic workflow → sections 7, 13 through 17, and 20.
- Narrow LLM role → sections 7 and 11.
- No required credentials → sections 9 and 11.
- Separation of loading, analysis, orchestration, and rendering → section 8.
- Expected risks, evidence, and human review tests → sections 25 and 26.
- Reliability and failure handling → sections 15, 16, and 21.
- Traceability and evidence grounding → sections 13, 18, and 24.
- Cost-aware design → sections 11 and 23.
- Security and permissions discussion → sections 22 and 28.
- Known limitations and intentionally omitted scope → sections 4 and 27.

## 30. Change control

Any behavior-changing update MUST answer:

1. Which requirement in this specification changes?
2. Which policy or prompt version changes?
3. Which tests demonstrate the intended consequence?
4. Does the committed sample baseline change?
5. Can old reports still be explained from their metadata?
6. Does missing or conflicting evidence still fail in the conservative direction?

Policy changes MUST update `POLICY_VERSION`. Prompt changes MUST update `PROMPT_VERSION`. A change
that moves an expected risk, status, confidence level, or escalation trigger MUST update this
specification and the corresponding acceptance tests in the same review.
