# Detailed Steps, Mapped to the High-Level Stages

Every detailed step below is numbered under the high-level stage it belongs to, so `3.4` is the
fourth detailed step of Stage 3. The high-level stages are the same five described in
[`high-level-design.md`](high-level-design.md), with entry and emit broken out because each has
its own failure behaviour.

---

## Stage map

| Stage | High-level step | Detailed steps | How this stage can stop the run |
| --- | --- | --- | --- |
| **0** | Entry and validation | 0.1 – 0.6 | A malformed assessment date exits 2; an unusable data directory exits 1 |
| **1** | Load | 1.1 – 1.10 | Zero usable sources exits 1; anything less degrades |
| **2** | Extract | 2.1 – 2.10 | Cannot stop the run — every failure falls back to the offline lexicon |
| **3** | Analyse | 3.1 – 3.7 | Cannot stop the run — a domain with no records simply emits no findings |
| **4** | Score | 4.1 – 4.10 | Cannot stop the run — pure functions over whatever findings exist |
| **5** | Render and emit | 5.1 – 5.7 | An unwritable output path exits 1 |

```mermaid
flowchart TD
    S0([Stage 0 Entry and validation]) ==>|validated options and assessment date| S1
    S1([Stage 1 Load]) ==>|typed records and per-source load status| S2
    S2([Stage 2 Extract]) ==>|validated theme labels| S3
    S3([Stage 3 Analyse]) ==>|findings with evidence| S4
    S4([Stage 4 Score]) ==>|ranked risks status confidence escalation| S5
    S5([Stage 5 Render and emit]) ==> OUT[(Two report files and a terminal headline)]

    S0 ==>|bad date exits 2| STOP
    S1 ==>|no usable input exits 1| STOP[(Hard failure)]
    S5 ==>|unwritable path exits 1| STOP

    classDef process fill:#D4813A,stroke:#B06A2A,color:#fff
    classDef compute fill:#7B68B8,stroke:#5A4F98,color:#fff
    classDef storage fill:#3AAF8F,stroke:#2A9070,color:#fff

    class S0,S1,S2 process
    class S3,S4,S5 compute
    class OUT,STOP storage
```

Orange is ingest and preparation, purple is computation, teal is a terminal outcome.

---

## Stage 0 — Entry and validation

Turns a command line into a validated run configuration. Owns exit codes and nothing else.

| Step | What happens | Where |
| --- | --- | --- |
| **0.1** | Parse arguments: data directory, output paths, assessment date, extraction backend, model and region overrides, cache bypass, quiet mode | `app/cli.py` |
| **0.2** | Configure logging to standard error at INFO, or ERROR under quiet mode, so report content never mixes with progress output | `app/cli.py` |
| **0.3** | Validate the assessment date with strict ISO parsing. A malformed date **exits 2 before any file is opened** | `app/cli.py` |
| **0.4** | Build the run options object. The force-offline flag overrides the backend choice here, so the offline path is always reachable | `app/cli.py` |
| **0.5** | Resolve the data directory to an absolute real path and require it to be an existing directory, rejecting a traversal string or a symlink to a file before any loader sees it | `app/orchestrator.py` |
| **0.6** | Parse the assessment date into the single date object the whole run uses. No wall clock enters the pipeline after this point | `app/orchestrator.py` |

---

## Stage 1 — Load

Turns bytes into typed domain records addressable by locator, and records how well each source
loaded. This stage decides nothing about risk.

| Step | What happens | Where |
| --- | --- | --- |
| **1.1** | Resolve each of the six logical sources to a real path through a list of candidate extensions, so an inventory spreadsheet could replace the inventory CSV with no code change | `app/loaders/sources.py` |
| **1.2** | Dispatch by extension through the loader registry. An unregistered extension produces a failed load result with a message naming the registered formats — never an exception | `app/loaders/registry.py` |
| **1.3** | Read with an explicit encoding, an 8 MiB cap, and undecodable bytes replaced rather than fatal. A missing file, an empty file, and an oversized file each produce a distinct message | `app/loaders/base.py` |
| **1.4** | Parse per format: the CSV module so quoted commas inside a field survive, JSON with path addressing, markdown segmented into review records and dated note bullets, spreadsheets through an optional dependency with an actionable error when absent | `app/loaders/csv_loader.py`, `json_loader.py`, `markdown_loader.py`, `xlsx_loader.py` |
| **1.5** | Assign each record its locator: a row number plus primary key, a JSON path, a task ID, or a note date plus bullet index. This is what makes every later citation resolvable | all loaders |
| **1.6** | Normalise prose: wrapped lines joined, whitespace collapsed. This is also what makes the later substring check on model output meaningful, because the model is shown exactly the normalised text its quotation must match | `app/loaders/markdown_loader.py` |
| **1.7** | Map format payloads onto typed domain records. This is the only module in the repo that knows both a filename and what it means | `app/loaders/sources.py` |
| **1.8** | Coerce every field with the failure kept rather than raised: counts below zero are corrupt records and are dropped with a warning, prices that are negative or non-finite are rejected, and the *kind* of absence is preserved so a citation can say null where the value was null and empty string where it was empty | `app/loaders/base.py`, `sources.py` |
| **1.9** | Compose one load result per source — ok, degraded, failed, or missing — and downgrade to failed any source that parsed cleanly but yielded zero usable records. Sort the results by filename so output ordering is stable | `app/loaders/sources.py` |
| **1.10** | **Hard-failure gate.** Zero usable sources raises and the CLI exits 1. One missing or corrupt source does not — it flows on as a named gap | `app/orchestrator.py` |

---

## Stage 2 — Extract

Turns free text into validated theme labels. This is the only stage a language model can
influence, and it cannot stop the run.

| Step | What happens | Where |
| --- | --- | --- |
| **2.1** | Select the extraction client. The offline lexicon is the default; the Bedrock client is constructed only under the opt-in flag, with its optional dependency imported lazily inside that branch so the default path never touches it | `app/orchestrator.py` |
| **2.2** | Build **four batched requests, fixed** — reviews, return detail text, note bullets, and campaign task notes — regardless of how many records each holds. Each request carries the theme list permitted for that source and a short guidance line | `app/extraction/runner.py` |
| **2.3** | Render the prompt against a versioned template, dropping trailing records once the input character cap is reached. Truncation is counted and reported, never silent | `app/llm/prompts.py` |
| **2.4** | Look the request up in the content-addressed cache, keyed on prompt version, model identifier, and the exact prompt text, so a prompt edit or a data change misses while a plain rerun hits | `app/llm/cache.py` |
| **2.5** | Call the model at temperature zero with a JSON-only contract and a bounded output budget. Retry with exponential backoff on transient service errors only; everything else fails straight through rather than burning latency | `app/llm/bedrock.py` |
| **2.6** | Parse the reply, tolerating stray fences. An output-cap truncation is named separately from a malformed reply, because one is a budget problem and the other is a model problem | `app/llm/bedrock.py` |
| **2.7** | **Validate every candidate.** Required fields present; the locator names a record actually sent; the theme is in the closed vocabulary *and* permitted for this source; the polarity is one of three values; the span is a literal substring of the text that was sent; the confidence is a number in range. Then collapse duplicate locator-and-theme pairs so a verbose reply cannot inflate a downstream count | `app/extraction/validator.py` |
| **2.8** | Decide fallback **per source**: a client error, a rejection share above one third, or an empty result the lexicon can beat. One misbehaving prompt does not discard the three that worked | `app/extraction/runner.py` |
| **2.9** | Re-run the affected source through the lexicon and validate it identically, so a fallback is held to the same contract as a model call | `app/extraction/runner.py` |
| **2.10** | Sort accepted extractions by locator then theme, and accumulate run statistics: accepted, rejected with reasons, calls, cache hits, tokens, estimated cost, and fallback causes grouped so one credential failure is reported once rather than four times | `app/extraction/runner.py` |

---

## Stage 3 — Analyse

Detects problems per domain. Every number is computed here in Python; nothing in this stage can
reach a model client.

| Step | What happens | Where |
| --- | --- | --- |
| **3.1** | Build the analysis context — assessment date, launch dates, typed records, and validated themes keyed by source — plus the shared date arithmetic every domain uses | `app/analysis/context.py` |
| **3.2** | **Inventory.** Group every row below the coverage band by style and status. Compute unmet units and dollar exposure by joining unit price from the catalog, grade severity by the depth of the worst row, and classify by status so a backorder becomes an unrecoverable supply risk while an unconfirmed buy becomes a recoverable decision risk. Where inbound stock is not credible, compute and disclose the on-hand figure too and cite the dated notes that decide it. Rows above the band but under full cover become a separate watch finding, so a reader can see the band did not swallow everything marginal | `app/analysis/inventory.py` |
| **3.3** | **Catalog.** Two shapes of gap, deliberately separated. A style whose own page cannot publish is one problem per style. A field missing across several styles is one problem spanning them, because it has one owner and one fix | `app/analysis/catalog.py` |
| **3.4** | **Campaign.** Recover the dependency graph, which exists only in prose: take the dependency theme the extraction stage found, pattern-match the referenced task identifier out of its verbatim span, and resolve the threatened milestone from the campaign date graph. Slack is measured against the next milestone. Overdue incomplete tasks become their own finding; on-time incomplete tasks are routed onto the problem they corroborate rather than added as separate rows | `app/analysis/campaign.py` |
| **3.5** | **Feedback and returns.** Count distinct records per negative theme and test the share against the materiality line. A theme clearing it in both files independently grades one step harder than one seen in a single place. Separately, measure agreement between the extracted themes and the human-written return category — counted once per return, not once per theme — which is the accuracy check on the extraction stage itself | `app/analysis/feedback.py` |
| **3.6** | **Notes.** Route each bullet to a problem key by ordered pattern. Themes that can raise a risk on their own do; every other theme becomes supporting evidence attached to a problem another module owns. Then resolve contradictions: one claim per bullet, grouped by problem, requiring both a positive claim and a disagreeing one, with the latest dated statement winning and the computed value from the structured source checked against it. A team reversing its own earlier position becomes a named confidence reducer | `app/analysis/notes.py` |
| **3.7** | **Orphan sweep.** Any supporting note evidence whose problem key no other module claimed becomes its own finding at reduced severity, saying plainly that it rests on prose alone. Empty on a clean run; it exists so losing a source narrows what the report can say rather than what it reports | `app/analysis/notes.py` |

---

## Stage 4 — Score

Pure functions over the findings. Same findings in, same risks out, in the same order, with no
clock, no filesystem, and no network.

| Step | What happens | Where |
| --- | --- | --- |
| **4.1** | Group findings by problem key and order the members of each group by proposed severity, then by domain precedence, so the representative title comes from the contributor carrying the numbers | `app/scoring.py` |
| **4.2** | **Merge each group into one risk.** The hardest proposed severity wins, then promotes one step — capped below Critical — when three or more independent files confirm the same problem. Magnitude takes the widest by kind precedence, blast radius is the union, and the risk is unrecoverable if any contributor says so, because the hardest constraint governs rather than the average | `app/scoring.py` |
| **4.3** | Deduplicate evidence within the merged risk by file, locator, and excerpt, so a note bullet cited by three different signals prints once | `app/scoring.py` |
| **4.4** | **Rank lexicographically** over severity, recoverability, risk class, magnitude kind, magnitude value, and finally the stable risk identifier as a tie-break so reruns are byte-identical | `app/scoring.py` |
| **4.5** | Split the display list — top risks capped at eight and above the watch threshold — from watch items, and compute the actionable set **separately**, because being pushed off a list of eight is a statement about page length, not about whether anyone needs to act | `app/scoring.py` |
| **4.6** | Determine overall status from severity counts, then apply the **insufficient-data guard**: an optimistic verdict is downgraded when a source that would have carried a risk could not be read. A pessimistic verdict is not, because the evidence for it was found | `app/scoring.py` |
| **4.7** | Derive confidence as the net of named reducers against named raisers, stepping down at fixed thresholds, so the report can print exactly what cost confidence and what earned it back | `app/scoring.py` |
| **4.8** | Fire escalation triggers: an open leadership decision, any Critical risk, an unresolved contradiction, a status of At Risk or worse, a failed source, or an extraction fallback. The report names which ones fired | `app/scoring.py` |
| **4.9** | Generate one action per actionable risk, in risk order, taking the action text and the owner from the contributing finding rather than inventing them, with urgency derived from days to the threatened milestone and identifiers numbered over emitted actions so there are no gaps | `app/scoring.py` |
| **4.10** | Assemble the executive summary and the data-gap list from computed values — days to launch, the headline risk and why it grades where it does, total exposure, upcoming milestones, the extraction agreement rate, every load warning by name, and the one structural gap disclosed on every run | `app/orchestrator.py` |

---

## Stage 5 — Render and emit

Serialisation only. Nothing here computes.

| Step | What happens | Where |
| --- | --- | --- |
| **5.1** | Render the eight required headings in order and by name, then the permitted extras — contradictions resolved, watch items, data gaps, run metadata — after them | `app/report/markdown.py` |
| **5.2** | Render each risk block with its identifier, severity and class, magnitude, blast radius, confirming sources, recoverability, threatened milestone, and the one-line derivation explaining its placement | `app/report/markdown.py` |
| **5.3** | Render the evidence section grouped by risk, each line naming the file, the locator, and the excerpt | `app/report/markdown.py` |
| **5.4** | Render the JSON report with identical content plus the full score breakdown per risk and complete run metadata, for downstream evaluation and dashboards | `app/report/json_renderer.py` |
| **5.5** | Write both files, creating parent directories. An unwritable path reports a generic message and **exits 1** | `app/cli.py` |
| **5.6** | Print the headline to standard output: launch name and status, confidence, whether human review is required, risk and watch-item counts, and both output paths | `app/cli.py` |
| **5.7** | Exit 0 | `app/cli.py` |

---

## Reverse index: where each guarantee is produced

Useful when someone asks "which step makes that true".

| Guarantee | Produced at |
| --- | --- |
| Byte-identical reruns | 0.3 and 0.6 fix the clock; 1.9, 2.10, 4.1 and 4.4 fix every sort order |
| Every citation resolves to a real record | 1.5 assigns the locator; 2.7 rejects a locator that was never sent; 5.3 prints it |
| No hallucinated quotation reaches the report | 1.6 normalises the text; 2.7 requires the span to be a literal substring of it |
| One underlying problem is one risk | 3.3 through 3.6 assign the shared problem key; 4.2 merges on it |
| The model cannot set a number or a severity | 2.7 admits only labels, polarities, and spans; Stage 3 computes everything else |
| Losing a source degrades rather than crashes | 1.2, 1.3, and 1.9 keep failures as data; 1.10 is the only hard gate; 3.7 rescues orphaned signals; 4.6 blocks a falsely optimistic verdict |
| A model failure costs nothing but sharpness | 2.8 and 2.9 fall back per source; 4.7 and 4.8 record the cost |
| Ranking is auditable | 4.4 applies the factor sequence; 5.2 prints the derivation for each risk |
| Cost is bounded by a constant | 2.2 fixes the call count; 2.3 caps input; 2.4 makes reruns free |
