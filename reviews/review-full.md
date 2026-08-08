# Comprehensive Code Review

## Summary

The codebase has unusually clear layer boundaries, deterministic scoring, grounded evidence, and broad tests; all 119 tests pass. Its main risks sit outside the committed happy-path corpus: invalid numeric and date values can produce false launch decisions, partial inputs can still headline `Ready`, contradiction resolution can claim agreement it did not check, and Bedrock input truncation silently loses records. The offline path is fast and maintainable, while the optional Bedrock path needs better completeness metadata, concurrency, and cache granularity before production use.

## Findings

### C1 — Zero or invalid demand can create a Critical `$0` shortfall

- **ID:** C1
- **Title:** Inventory domain values are converted but not validated
- **Priority:** HIGH
- **Category:** Correctness
- **Files:** `app/loaders/base.py:52-68`; `app/loaders/sources.py:52-75,358-393`; `app/analysis/inventory.py:36-43`
- **Description:** Integer and float coercion accepts negative values, zero demand, and non-finite prices. Coverage returns `0.0` whenever demand is non-positive, so a zero-demand SKU enters the shortfall band and becomes Critical even though unmet demand is zero. A reproduced run reported `Not Ready` with `Critical $0 of unmet launch-week demand`. `float("NaN")` can also propagate to non-standard JSON.
- **Suggested Fix:** Add field-specific constraints while mapping: stock and demand must be non-negative, demand must be positive for coverage analysis, and prices must be finite and non-negative. Drop invalid rows with warnings; treat zero demand as not applicable rather than zero coverage. Serialize JSON with `allow_nan=False`.

### C2 — Contradiction resolution can falsely claim structured agreement

- **ID:** C2
- **Title:** Computed coverage is not compared with the surviving claim polarity
- **Priority:** HIGH
- **Category:** Correctness
- **Files:** `app/analysis/notes.py:448-455,514-528`
- **Description:** `_computed_coverage_check` only reports whether shortfall rows exist. The caller then always appends that the computed value agrees with the latest claim. If the latest claim is positive while the CSV still shows a shortfall, the report states agreement where the sources conflict.
- **Suggested Fix:** Return a computed state, compare it with `latest_polarity`, and explicitly mark agreement or unresolved conflict. Add a regression test for a latest positive claim against a computed shortfall.

### C3 — Sparse inputs can headline `Ready` with an invalid date sentence

- **ID:** C3
- **Title:** Source failures do not constrain readiness status
- **Priority:** HIGH
- **Category:** Correctness
- **Files:** `app/orchestrator.py:107-122,143-161,195-219`; `app/scoring.py:242-268`
- **Description:** Any one usable source permits a report, but `overall_status` considers only discovered risks. With only a benign notes or catalog source, the reproduced report said `Ready` while five sources were missing and rendered `0 days from its  launch date`. Escalation is Yes, but the primary readiness headline remains misleading.
- **Suggested Fix:** Introduce an `Insufficient Data` status or conservatively cap readiness when required decision sources fail. Build the executive date sentence only when a valid launch date exists; otherwise state that timing could not be assessed.

### C4 — Medium-or-higher risks beyond rank eight receive no action

- **ID:** C4
- **Title:** Top-risk display cap also caps action generation
- **Priority:** HIGH
- **Category:** Correctness
- **Files:** `app/policy.py:263-267`; `app/scoring.py:233-239,349-387`; `app/orchestrator.py:143-145,177-181`
- **Description:** `split_risks` moves every risk after the first eight into `watch_items`, regardless of severity. Actions are generated only from `top_risks`. In the committed sample, the ninth risk is the Medium, five-days-overdue CMP-05 task; its finding defines an action, but the report omits it.
- **Suggested Fix:** Separate severity-based watch classification from the display limit. Generate actions for every actionable Medium-or-higher risk, even when it is outside the displayed top eight.

### A1 — Bedrock input truncation silently drops records

- **ID:** A1
- **Title:** Prompt input caps produce undisclosed partial extraction
- **Priority:** HIGH
- **Category:** Architecture
- **Files:** `app/llm/prompts.py:54-84`; `app/llm/bedrock.py:101-109`; `app/extraction/runner.py:158-189`; `app/orchestrator.py:266-297`
- **Description:** `build_prompt` stops at the first record that exceeds the character budget and omits all trailing records. A log warning is the only disclosure. If the model returns at least one valid theme, the runner accepts the partial result and the report contains no data gap or confidence penalty, creating silent false negatives at scale.
- **Suggested Fix:** Chunk all records into bounded prompts with stable locators. Until chunking exists, carry `records_sent`, `records_total`, and truncation through `ClientResult` and `ExtractionStats`, lower confidence, add a data gap, and lexicon-fill unsent records.

### C5 — Malformed dates silently disable timing analysis

- **ID:** C5
- **Title:** Non-empty invalid dates are treated as present
- **Priority:** MEDIUM
- **Category:** Correctness
- **Files:** `app/loaders/sources.py:299-355`; `app/analysis/context.py:45-87`
- **Description:** Campaign mapping warns only when date fields are empty. Values such as `2026-99-99` remain in a source marked usable, then `parse_date` returns `None` and timing checks disappear without a warning. Invalid task due dates similarly avoid overdue analysis.
- **Suggested Fix:** Parse every date during mapping, emit row/field warnings for invalid values, and mark the source degraded. Preserve the raw value only for evidence.

### C6 — A valid empty extraction is treated as an extractor failure

- **ID:** C6
- **Title:** No matching themes triggers a false fallback
- **Priority:** MEDIUM
- **Category:** Correctness
- **Files:** `app/llm/prompts.py:34-41`; `app/extraction/runner.py:165-197`
- **Description:** The extraction contract explicitly allows records with no applicable theme, but an empty accepted set triggers fallback. This also happens when the active client is already the lexicon, causing a redundant lexicon run plus false fallback metadata, confidence reduction, and escalation.
- **Suggested Fix:** Accept an empty candidate list as a valid result. Represent client/schema failure explicitly rather than inferring it from semantic emptiness. Add a source-with-no-themes test.

### C7 — Theme agreement reports assignments as returns

- **ID:** C7
- **Title:** Agreement denominator counts extracted labels, not unique records
- **Priority:** MEDIUM
- **Category:** Correctness
- **Files:** `app/analysis/feedback.py:91-108`; `app/orchestrator.py:255-260`
- **Description:** Multi-label extractions increment `compared` once per theme. The sample contains 18 returns but the report says agreement on 18 of 19 returns, an impossible record count. This can also distort the confidence raiser threshold.
- **Suggested Fix:** Define record-level agreement explicitly, group mapped themes by return ID, and compare once per return. If label-level agreement is desired, rename the metric and report it as theme assignments.

### C8 — XLSX blank header cells shift subsequent data

- **ID:** C8
- **Title:** Spreadsheet header compaction breaks positional mapping
- **Priority:** MEDIUM
- **Category:** Correctness
- **Files:** `app/loaders/xlsx_loader.py:50-70`
- **Description:** The loader removes `None` header cells, then enumerates the compacted names against original row positions. A header such as `sku, [blank], product_id` maps `product_id` to the blank column's value.
- **Suggested Fix:** Preserve original column indices in `(index, field_name)` pairs. Validate duplicate/blank required headers and add a real workbook alignment test.

### C9 — Unknown statuses and duplicate identifiers are not rejected

- **ID:** C9
- **Title:** Typed mapping lacks key domain invariants
- **Priority:** MEDIUM
- **Category:** Correctness
- **Files:** `app/loaders/sources.py:239-355,361-425`; `app/analysis/inventory.py:69-72`; `app/analysis/context.py:30-43`
- **Description:** Unknown inventory statuses default to recoverable Supply, while duplicate product, task, return, or SKU identifiers are accepted. Later dict construction or first-match lookup then chooses records inconsistently, which can change pricing, dependencies, and agreement counts.
- **Suggested Fix:** Validate statuses against an allowlist and enforce identifier uniqueness per source. Mark affected sources degraded and skip ambiguous records.

### A2 — The unresolved-contradiction escalation path is unreachable

- **ID:** A2
- **Title:** Documented escalation policy has no representable unresolved state
- **Priority:** MEDIUM
- **Category:** Architecture
- **Files:** `app/models.py:245-257`; `app/analysis/notes.py:457-485`; `app/scoring.py:319-346`; `app/policy.py:340-347`
- **Description:** Escalation checks for an empty `resolved_position`, but every constructed contradiction has a non-empty position. The documented trigger can never fire.
- **Suggested Fix:** Add an explicit `resolved: bool` and `unresolved_reason`, set it from polarity/computed-state reconciliation, and test escalation independently.

### A3 — Report and cache writes are not atomic

- **ID:** A3
- **Title:** Concurrent or partial writes can leave inconsistent artifacts
- **Priority:** MEDIUM
- **Category:** Architecture
- **Files:** `app/llm/cache.py:33-56`; `app/cli.py:122-135`
- **Description:** Cache entries and the markdown/JSON report pair are written directly. Concurrent cache writers can create partial entries and trigger duplicate calls. If JSON writing fails after markdown succeeds, consumers can observe a new markdown report beside stale JSON.
- **Suggested Fix:** Write temporary files in the destination directory, flush, and replace atomically. Stage both report formats before replacing either; add a lock only if multiple writers must share one output path.

### A4 — Untrusted source text is rendered into Markdown without escaping

- **ID:** A4
- **Title:** Generated Markdown can preserve active markup from input files
- **Priority:** MEDIUM
- **Category:** Architecture
- **Files:** `app/report/markdown.py:16-117,120-157`; source-derived titles/details across `app/analysis/*.py`
- **Description:** Product names, team names, note excerpts, and other operator-supplied values flow into headings and Markdown body text. Renderers that allow raw HTML can interpret injected markup when a report is opened or published.
- **Suggested Fix:** Centralize Markdown escaping for all untrusted scalar text and render evidence in fenced or escaped blocks. Document the trust boundary for report publication.

### P1 — Independent Bedrock requests run serially

- **ID:** P1
- **Title:** Optional LLM latency is the sum of all source calls
- **Priority:** MEDIUM
- **Category:** Performance
- **Files:** `app/extraction/runner.py:158-163`; `app/llm/bedrock.py:165-192`; `README.md:501-509`
- **Description:** Four independent source requests execute in a sequential loop, including blocking retry sleeps. The README calls them parallelizable, but the implementation incurs roughly four network round trips in series.
- **Suggested Fix:** Use bounded concurrency for Bedrock mode while preserving deterministic merge order and per-source fallback. Confirm boto3 client thread-safety or create one client per worker.

### P2 — Cache invalidation is source-wide rather than incremental

- **ID:** P2
- **Title:** One changed record invalidates every record in its source batch
- **Priority:** MEDIUM
- **Category:** Performance
- **Files:** `app/llm/cache.py:26-31`; `app/llm/prompts.py:54-84`; `app/llm/bedrock.py:111-121`
- **Description:** The cache key hashes the complete source prompt. Editing one review or note forces the whole source through Bedrock again, conflicting with the documented incremental reassessment goal.
- **Suggested Fix:** Chunk by stable locator and cache per chunk or record, then merge validated results deterministically.

### Q1 — Public report-field naming is misleading

- **ID:** Q1
- **Title:** `REQUIRED_FIELDS` refers to two different shapes
- **Priority:** MEDIUM
- **Category:** Code Quality
- **Files:** `app/report/fields.py:10-22`; `app/report/markdown.py:11`; `app/report/__init__.py:3-6`
- **Description:** The canonical `REQUIRED_FIELDS` is a tuple of heading/key pairs, while the package exports a markdown alias named `REQUIRED_FIELDS` containing headings only. External consumers receive a different shape than the canonical name implies.
- **Suggested Fix:** Export `REQUIRED_FIELD_PAIRS`, `HEADINGS`, and `KEYS` under distinct names; remove the alias.

### Q2 — Extractor and data-gap boundaries discard static typing

- **ID:** Q2
- **Title:** Core extension points use `object` and type ignores
- **Priority:** MEDIUM
- **Category:** Code Quality
- **Files:** `app/orchestrator.py:57-68,86-99,266-297`; `app/extraction/runner.py:139-159`; `app/llm/client.py:17-28`
- **Description:** Although `LLMClient`, `LoadedSources`, and `ExtractionBundle` exist, the orchestrator and runner annotate them as `object` and suppress attribute errors. Contract violations therefore surface only at runtime.
- **Suggested Fix:** Type against `LLMClient`, `LoadedSources`, and `ExtractionBundle`; use `TYPE_CHECKING` if import direction is a concern.

### P3 — Repeated linear scans will amplify with corpus size

- **ID:** P3
- **Title:** Context lookups and validation rebuild indexes repeatedly
- **Priority:** LOW
- **Category:** Performance
- **Files:** `app/extraction/schema.py:132-140`; `app/analysis/context.py:24-43,45-78`; `app/analysis/feedback.py:128`; `app/analysis/campaign.py:374-415`
- **Description:** Candidate validation rebuilds locator sets and linearly finds source text; product, theme, milestone, and note lookups are repeatedly scanned. This is negligible on the sample but grows as records and findings increase.
- **Suggested Fix:** Precompute locator/text, product, theme, milestone, and note indexes once per run. Compute `theme_agreement` once and pass it through.

### Q3 — Policy declarations and comments can drift from behavior

- **ID:** Q3
- **Title:** Several constants are unused or contradict implementation
- **Priority:** LOW
- **Category:** Code Quality
- **Files:** `app/policy.py:205-230,273-277,353-356`; `app/scoring.py:205-213`; `app/extraction/runner.py:56-119`
- **Description:** `ORDERING_FACTORS` documents a hardcoded rank key but is unused; `LLM_MAX_CALLS_PER_RUN` is not enforced; the status comment says two High risks are required while the constant is one.
- **Suggested Fix:** Make constants executable inputs or remove them. Add assertions for call ceilings and align comments with tested behavior.

### Q4 — Corpus-specific domain knowledge is duplicated

- **ID:** Q4
- **Title:** PDP fields, routing phrases, and confidence mappings have multiple owners
- **Priority:** LOW
- **Category:** Code Quality
- **Files:** `app/policy.py:90-101`; `app/analysis/catalog.py:18-24`; `app/analysis/campaign.py:34-40,338-365`; `app/analysis/notes.py:47-95,131-136,247-253`; `app/extraction/lexicon.py:90-186`
- **Description:** The same concepts are represented in policy tuples, route regexes, task heuristics, and lexicon patterns. Changes require coordinated edits and can silently stop cross-file deduplication.
- **Suggested Fix:** Keep extraction semantics separate, but centralize problem-key routing metadata and theme-to-confidence mappings. Derive catalog field partitions from one tagged policy structure.

## Prioritized Action Plan

1. **Protect decision correctness at ingestion.**
   - Update `app/loaders/base.py` and `app/loaders/sources.py` with non-negative, finite, positive-demand, date, status, and uniqueness validation.
   - Update `app/analysis/inventory.py` so zero demand is not a shortfall.
   - Add boundary fixtures in `tests/test_loaders.py` and `tests/test_analysis.py`.

2. **Make degraded reports incapable of claiming readiness.**
   - Update `app/scoring.py` and `app/orchestrator.py` with an insufficient-data rule and safe missing-date summary text.
   - Extend `tests/test_cli.py` for one-source and missing-campaign runs.

3. **Repair contradiction semantics and escalation.**
   - Update `app/models.py`, `app/analysis/notes.py`, and `app/scoring.py` with explicit computed-state comparison and unresolved status.
   - Add positive-latest-versus-negative-CSV tests.

4. **Separate display limits from action completeness.**
   - Update `app/scoring.py` and `app/orchestrator.py` so every Medium-or-higher risk with an action receives one.
   - Assert CMP-05 appears in actions in `tests/test_scoring.py`.

5. **Eliminate silent extraction loss.**
   - Update `app/llm/prompts.py`, `app/llm/bedrock.py`, `app/extraction/schema.py`, and `app/extraction/runner.py` to chunk or lexicon-fill unsent records and expose completeness metadata.
   - Treat valid empty extraction as success.
   - Add input-cap and no-theme tests in `tests/test_extraction.py`.

6. **Correct measurement and format edge cases.**
   - Make `theme_agreement` record-level in `app/analysis/feedback.py`.
   - Preserve XLSX column indexes and guarantee workbook closure in `app/loaders/xlsx_loader.py`.

7. **Harden output and shared state.**
   - Add centralized Markdown escaping in `app/report/markdown.py`.
   - Make cache and report writes atomic in `app/llm/cache.py` and `app/cli.py`.

8. **Optimize the Bedrock and analysis paths.**
   - Add bounded parallel calls and stable per-record/chunk cache keys.
   - Precompute per-run indexes in `AnalysisContext` and `ExtractionRequest`.

9. **Tighten maintainability contracts.**
   - Replace `object` annotations with existing protocols/types.
   - Clarify report field exports, enforce documented call ceilings, and consolidate duplicated routing/configuration.

## Verification

- `python -m pytest`: **119 passed**
- Additional reproductions:
  - A zero-demand inventory row produced `Not Ready` and a Critical `$0` shortfall.
  - A report with only one benign usable source produced `Ready`, required human review, and rendered a blank launch date as zero days away.
