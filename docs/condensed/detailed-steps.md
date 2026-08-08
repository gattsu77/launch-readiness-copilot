# Detailed Steps by Stage

Steps map to the five stages in [`high-level-design.md`](../high-level-design.md); Stage 0 separates
entry, and Stage 5 separates emission because both own failure behavior.

## Stage map

| Stage | Purpose | Steps | Stop behavior |
| --- | --- | --- | --- |
| **0** | Entry and validation | 0.1–0.6 | Bad assessment date exits 2; unusable data directory exits 1 |
| **1** | Load | 1.1–1.10 | Zero usable sources exits 1; partial failure degrades |
| **2** | Extract | 2.1–2.10 | Never stops the run; every failure falls back to the offline lexicon |
| **3** | Analyse | 3.1–3.7 | Never stops the run; domains without records emit no findings |
| **4** | Score | 4.1–4.10 | Never stops the run; functions operate on available findings |
| **5** | Render and emit | 5.1–5.7 | Unwritable output exits 1 |

## Stage 0 — Entry and validation

Converts the command line into validated run configuration and owns exit codes.

| Step | Behavior | Where |
| --- | --- | --- |
| **0.1** | Parse data and output paths, assessment date, extraction backend, model and region overrides, cache bypass, and quiet mode. | `app/cli.py` |
| **0.2** | Log progress to standard error at info level, or error level when quiet, keeping it separate from report output. | `app/cli.py` |
| **0.3** | Strictly parse the International Organization for Standardization (ISO) date; malformed input **exits 2 before opening files**. | `app/cli.py` |
| **0.4** | Build run options; force-offline overrides the backend so offline operation remains reachable. | `app/cli.py` |
| **0.5** | Resolve the data directory to an absolute real path and require an existing directory, rejecting traversal or a symlink to a file before loading. | `app/orchestrator.py` |
| **0.6** | Create the run's sole assessment-date object; no wall clock enters later stages. | `app/orchestrator.py` |

## Stage 1 — Load

Converts bytes into typed, locatable domain records and records source health without judging risk.

| Step | Behavior | Where |
| --- | --- | --- |
| **1.1** | Resolve six logical sources through candidate extensions, allowing formats such as a spreadsheet to replace comma-separated values (CSV) without code changes. | `app/loaders/sources.py` |
| **1.2** | Dispatch through the extension registry; unsupported formats return a failed result naming registered formats, not an exception. | `app/loaders/registry.py` |
| **1.3** | Read with explicit encoding and an 8 MiB cap, replacing undecodable bytes; distinguish missing, empty, and oversized files. | `app/loaders/base.py` |
| **1.4** | Parse CSV with quoted-field support; JavaScript Object Notation (JSON) with path addressing; Markdown into review records and dated bullets; and spreadsheets through an optional dependency whose absence gets actionable guidance. | `app/loaders/csv_loader.py`, `json_loader.py`, `markdown_loader.py`, `xlsx_loader.py` |
| **1.5** | Assign each record a resolvable locator: row and primary key, JSON path, task identifier, or note date and bullet index. | all loaders |
| **1.6** | Join wrapped prose and collapse whitespace, giving later quotation checks exactly the normalized text shown to the model. | `app/loaders/markdown_loader.py` |
| **1.7** | Map format payloads to typed domain records in the repository's only module that knows both filenames and their meaning. | `app/loaders/sources.py` |
| **1.8** | Coerce fields while retaining failures: drop negative counts with warnings; reject negative or non-finite prices; preserve null versus empty-string absence for citations. | `app/loaders/base.py`, `sources.py` |
| **1.9** | Produce each source's ok, degraded, failed, or missing result; fail clean parses with zero usable records; sort by filename for stability. | `app/loaders/sources.py` |
| **1.10** | **Hard gate:** zero usable sources raises and the command-line interface (CLI) exits 1; individual missing or corrupt sources continue as named gaps. | `app/orchestrator.py` |

## Stage 2 — Extract

Converts free text into validated theme labels. Only this stage can use a language model, and it
cannot stop the run.

| Step | Behavior | Where |
| --- | --- | --- |
| **2.1** | Default to the offline lexicon; construct Bedrock only when opted in and lazily import its optional dependency within that branch. | `app/orchestrator.py` |
| **2.2** | Always build exactly four batched requests—reviews, return detail, note bullets, and campaign notes—with source-specific allowed themes and guidance. | `app/extraction/runner.py` |
| **2.3** | Render a versioned prompt, dropping trailing records at the input-character cap and reporting the truncation count. | `app/llm/prompts.py` |
| **2.4** | Cache by prompt version, model identifier, and exact prompt text, so prompt or data changes miss and unchanged reruns hit. | `app/llm/cache.py` |
| **2.5** | Call at temperature zero under a JSON-only contract and bounded output; retry only transient service errors with exponential backoff. | `app/llm/bedrock.py` |
| **2.6** | Parse replies despite stray fences and distinguish output-cap truncation from malformed model output. | `app/llm/bedrock.py` |
| **2.7** | **Validate every candidate:** required fields; a sent locator; a closed-vocabulary, source-permitted theme; one of three polarities; a literal source-text span; and in-range numeric confidence. Collapse duplicate locator-theme pairs. | `app/extraction/validator.py` |
| **2.8** | Fall back per source after client error, rejection above one third, or an empty result the lexicon can improve; preserve successful sources. | `app/extraction/runner.py` |
| **2.9** | Run affected sources through the lexicon and the same validator used for model output. | `app/extraction/runner.py` |
| **2.10** | Sort by locator then theme; collect accepted and reasoned rejection counts, calls, cache hits, tokens, estimated cost, and grouped fallback causes. | `app/extraction/runner.py` |

## Stage 3 — Analyse

Python computes all domain findings; this stage never contacts a model.

| Step | Behavior | Where |
| --- | --- | --- |
| **3.1** | Build shared context from assessment and launch dates, typed records, source-keyed validated themes, and common date arithmetic. | `app/analysis/context.py` |
| **3.2** | **Inventory:** group below-band rows by style and status; join catalog prices to compute unmet units and exposure; grade by the worst row; classify backorders as unrecoverable supply risks and unconfirmed buys as recoverable decision risks. When inbound stock lacks credibility, also disclose on-hand stock and cite deciding dated notes. Emit above-band, below-full-cover rows separately as watch findings. | `app/analysis/inventory.py` |
| **3.3** | **Catalog:** emit one problem per style whose page cannot publish, but one cross-style problem for a commonly missing field because it has one owner and fix. | `app/analysis/catalog.py` |
| **3.4** | **Campaign:** reconstruct prose dependencies from extracted verbatim spans, resolve referenced task identifiers and threatened milestones through the date graph, and measure slack to the next milestone. Emit overdue incomplete tasks separately; attach on-time incomplete tasks to corroborated problems. | `app/analysis/campaign.py` |
| **3.5** | **Feedback and returns:** count distinct records per negative theme against materiality; grade themes present independently in both files one step harder than single-file themes. Separately measure extraction agreement with the human return category once per return, not per theme. | `app/analysis/feedback.py` |
| **3.6** | **Notes:** route bullets by ordered pattern. Self-sufficient themes raise risks; others support an owned problem. Resolve contradictions as one claim per bullet grouped by problem, requiring positive and disagreeing claims; the latest dated claim wins and is checked against structured data. Reversed team positions reduce confidence. | `app/analysis/notes.py` |
| **3.7** | **Orphan sweep:** turn supporting note evidence with no claimed problem key into a reduced-severity, prose-only finding; normally empty, it preserves signals when a source is lost. | `app/analysis/notes.py` |

## Stage 4 — Score

Deterministic pure functions convert findings to ordered risks without clock, filesystem, or network.

| Step | Behavior | Where |
| --- | --- | --- |
| **4.1** | Group by problem key; order members by proposed severity then domain precedence so the numeric contributor supplies the representative title. | `app/scoring.py` |
| **4.2** | **Merge each group:** take the hardest severity and promote once, below Critical, when at least three independent files agree; choose magnitude by kind precedence and widest value; union blast radius; mark unrecoverable if any contributor does. | `app/scoring.py` |
| **4.3** | Deduplicate merged evidence by file, locator, and excerpt. | `app/scoring.py` |
| **4.4** | **Rank lexicographically** by severity, recoverability, risk class, magnitude kind, magnitude value, then stable risk identifier for byte-identical ties. | `app/scoring.py` |
| **4.5** | Separate the display list—at most eight top risks above the watch threshold—from watch items, and compute actionable risks independently so page limits never erase required action. | `app/scoring.py` |
| **4.6** | Derive status from severity counts, then downgrade optimistic outcomes when an unreadable source could contain risk; retain pessimistic outcomes supported by found evidence. | `app/scoring.py` |
| **4.7** | Derive confidence from named reducers and raisers at fixed thresholds, preserving what lowered and restored it. | `app/scoring.py` |
| **4.8** | Trigger escalation for open leadership decisions, Critical risks, unresolved contradictions, At Risk or worse status, failed sources, or extraction fallback; report every trigger. | `app/scoring.py` |
| **4.9** | Emit one action per actionable risk in risk order, reusing contributor text and owner; derive urgency from days to the threatened milestone and number only emitted actions without gaps. | `app/scoring.py` |
| **4.10** | Build the executive summary and data gaps from computed launch timing, headline risk and grade rationale, exposure, milestones, extraction agreement, named load warnings, and the structural gap always disclosed. | `app/orchestrator.py` |

## Stage 5 — Render and emit

Serialization only; no new computation.

| Step | Behavior | Where |
| --- | --- | --- |
| **5.1** | Render the eight required headings in order and by name, followed by allowed extras: resolved contradictions, watch items, data gaps, and run metadata. | `app/report/markdown.py` |
| **5.2** | Render each risk's identifier, severity, class, magnitude, blast radius, confirming sources, recoverability, threatened milestone, and one-line ranking derivation. | `app/report/markdown.py` |
| **5.3** | Group evidence by risk; name each file, locator, and excerpt. | `app/report/markdown.py` |
| **5.4** | Render a JSON report with identical content, complete per-risk score breakdowns, and full run metadata for evaluation and dashboards. | `app/report/json_renderer.py` |
| **5.5** | Create parent directories and write both files; an unwritable path gets a generic message and **exits 1**. | `app/cli.py` |
| **5.6** | Print launch name, status, confidence, human-review requirement, risk and watch counts, and both output paths to standard output. | `app/cli.py` |
| **5.7** | Exit 0. | `app/cli.py` |

## Reverse index: where each guarantee is produced

| Guarantee | Produced at |
| --- | --- |
| Byte-identical reruns | 0.3 and 0.6 fix the clock; 1.9, 2.10, 4.1, and 4.4 fix every sort order |
| Every citation resolves to a real record | 1.5 assigns the locator; 2.7 rejects locators never sent; 5.3 prints them |
| No hallucinated quotation reaches the report | 1.6 normalizes text; 2.7 requires a literal substring span |
| One underlying problem is one risk | 3.3–3.6 assign the shared problem key; 4.2 merges on it |
| The model cannot set a number or severity | 2.7 admits only labels, polarities, and spans; Stage 3 computes everything else |
| Losing a source degrades rather than crashes | 1.2, 1.3, and 1.9 retain failures as data; 1.10 is the only hard gate; 3.7 rescues orphaned signals; 4.6 prevents false optimism |
| A model failure costs only sharpness | 2.8 and 2.9 fall back per source; 4.7 and 4.8 record the cost |
| Ranking is auditable | 4.4 applies the factor sequence; 5.2 prints each risk's derivation |
| Cost is bounded by a constant | 2.2 fixes call count; 2.3 caps input; 2.4 makes reruns free |
