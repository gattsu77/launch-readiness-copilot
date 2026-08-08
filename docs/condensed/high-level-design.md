# High-Level Design

The Launch Readiness Copilot turns six fragmented launch files into one evidence-cited verdict:
whether the Soft Lounge Spring Drop is ready, its top risks, and the next actions. For file layout
and run mechanics, see the repository [`README.md`](../../README.md#4-how-to-run).

## 1. Design thesis and stages

> **The hard part is deterministic; the language model's role is narrow.**

Counting, banding, cross-file corroboration, contradiction resolution, ranking, confidence, and
escalation are arithmetic and policy. The model only reads intent from prose: it maps equivalent
phrasing or absence signals to a theme label and polarity, returning the verbatim span and source
locator. It never sees counts, proposes severity, or writes report prose. Python computes every
number from validated records; templates produce every sentence.

Therefore the report is a function of its inputs: identical files produce byte-identical output.
Switching between the default offline lexicon and Claude Haiku on Bedrock may change themes found,
but cannot change a count, threshold, severity, rank, overall status, or escalation decision.

```mermaid
flowchart TD
    OP([Launch manager running the CLI]) ==>|data directory and assessment date| ENTRY
    ENTRY{{Command-line entry point}} ==> PIPE([Pipeline orchestrator])
    FILES[(Six launch files)] ==> LOAD[Load typed records]
    PIPE ==> LOAD
    LOAD ==>|records and source status| EXT[Extract validated themes]
    EXT ==> ANA[Analyse five risk domains]
    ANA ==>|evidenced findings| SCORE[Deduplicate score and rank]
    SCORE ==>|report object| RENDER[Render without computation]
    RENDER ==> MD[(Markdown report)]
    RENDER ==> JSON[(JSON report)]
    RENDER ==> OUT([Terminal headline])

    classDef source fill:#4A7FBA,stroke:#3A6A9A,color:#fff
    classDef process fill:#D4813A,stroke:#B06A2A,color:#fff
    classDef compute fill:#7B68B8,stroke:#5A4F98,color:#fff
    classDef storage fill:#3AAF8F,stroke:#2A9070,color:#fff
    class OP,FILES source
    class ENTRY,PIPE,LOAD,EXT process
    class ANA,SCORE,RENDER compute
    class MD,JSON,OUT storage
    linkStyle default stroke:#1a1a1a,stroke-width:3px,color:#000,font-weight:700
```

Blue is input, orange is orchestration and ingest, purple is computation, and teal is output.
**CLI** means command-line interface; **JSON** means JavaScript Object Notation.

The five stages run only forward; analysers never call each other, and only the orchestrator knows
their order.

| Stage | Responsibility | Invariant |
| --- | --- | --- |
| Load | Parse bytes into typed, locatable records plus per-source status and warnings | Loaders do not decide risk |
| Extract | Map free text to a closed, code-owned theme vocabulary | Validation precedes typed extraction |
| Analyse | Compute domain findings, magnitudes, and evidence | This package cannot import the model client |
| Score | Deduplicate; resolve severity, rank, status, confidence, and escalation | Pure functions return the same risks for the same findings |
| Render | Serialize one report object to Markdown and JSON | Renderers compute nothing |

## 2. Type and evidence flow

Each step narrows what downstream code may believe:

```mermaid
flowchart LR
    RAW[(Raw source record)] ==>|parse and coerce| REC[Typed domain record]
    REC ==>|domain computation| FIND[Finding with evidence]
    FIND ==>|group by problem key| RISK[Resolved ranked risk]
    RISK ==> SENT([Templated summary sentence])
    RISK ==> CITE([Resolvable citation])
    RISK ==> ACT([Action and owner])

    classDef source fill:#4A7FBA,stroke:#3A6A9A,color:#fff
    classDef compute fill:#7B68B8,stroke:#5A4F98,color:#fff
    classDef storage fill:#3AAF8F,stroke:#2A9070,color:#fff
    class RAW source
    class REC,FIND,RISK compute
    class SENT,CITE,ACT storage
    linkStyle default stroke:#1a1a1a,stroke-width:3px,color:#000,font-weight:700
```

Blue is source data, purple is transformation, and teal is reader-visible output.

All load-bearing types are frozen dataclasses in one dependency-free module:

- An **evidence reference** contains source file, locator, verbatim excerpt, and supporting computed
  values. Format-specific locators use a comma-separated values (CSV) row and primary key, JSON
  path, task identifier, or note date and bullet index. Every risk has one or more references; a
  test resolves every emitted reference to a real record.
- A **finding** is one pre-deduplication problem from one analyser and domain. It carries proposed
  severity, natural-unit magnitude, blast radius, recoverability, evidence, and owning-team action.
- A **risk** collapses findings with one problem key, resolves severity, merges and deduplicates
  evidence, and names contributing sources.
- A **readiness report** contains the eight required fields and permitted extras, rendered twice.

The **problem key** enables corroboration. For style SL-103, a draft product page; missing
description, images, and care instructions; 27 inventory rows awaiting a buy decision; unscheduled
photography; and a hold discussion collapse into one higher-confidence risk with seven evidence
groups—not seven risks the reader must join.

## 3. Deterministic boundary and extraction

```mermaid
flowchart TD
    PROSE[(Free-text sources)] ==> EXT[Lexicon or Bedrock extractor]
    EXT ==> VALID{Schema valid}
    VALID ==>|no| DROP([Reject and count])
    VALID ==>|yes| LABEL[Validated label polarity span locator]
    STRUCT[(Structured sources)] ==> CORE
    LABEL ==> CORE[Count threshold and corroborate]
    CORE ==> POLICY[Resolve severity rank verdict confidence escalation]
    POLICY ==> WORDS([Template report prose])

    classDef source fill:#4A7FBA,stroke:#3A6A9A,color:#fff
    classDef process fill:#D4813A,stroke:#B06A2A,color:#fff
    classDef compute fill:#7B68B8,stroke:#5A4F98,color:#fff
    classDef storage fill:#3AAF8F,stroke:#2A9070,color:#fff
    class PROSE,STRUCT source
    class EXT,VALID process
    class LABEL,CORE,POLICY compute
    class DROP,WORDS storage
    linkStyle default stroke:#1a1a1a,stroke-width:3px,color:#000,font-weight:700
```

Blue is untrusted input, orange is the only model-influenced region, purple is deterministic, and
teal leaves the system. Three enforcement points make the boundary executable:

1. Python owns a closed vocabulary of 20 labels: nine customer-voice and 11 operational. Invented
   labels are invalid.
2. Both extractors validate every result: its theme must be allowed for that request, its span must
   literally occur in the submitted text, and its locator must identify a submitted record.
   Failures are dropped and counted. Above one-third rejected candidates, that source entirely
   falls back to the lexicon.
3. An import-graph test forbids the analysis package and scoring module from importing the model
   package.

Both clients implement one protocol and return one shape. The lexicon is therefore the default
and committed-example path, not a degraded mode.

Extraction uses one batched request for each of four free-text sources: four calls per run,
regardless of review or bullet count. Each prompt has a capped, explicitly truncated input.
Responses are cached by a content hash of prompt version, model identifier, and prompt text; data
or prompt changes miss, while an unchanged rerun is free. Run metadata records calls, tokens,
cache hits, and estimated cost; offline extraction is the zero-cost floor.

Failure recovery is per source, not per run. A missing client library, expired token, timeout,
parse failure, throttle after bounded retries, or rejection share above one-third logs one clear
line, uses the lexicon for that source, records the reason, reduces confidence, and triggers human
review. Successful sources remain intact; fallback is never silent.

## 4. Ranking policy

The report's most judgment-like sentence is auditable. Risks use a **lexicographic ordering over
named factors**, not invented weights:

| Order | Factor | Rationale |
| --- | --- | --- |
| 1 | Severity | Domain rules provide the grade and reason |
| 2 | Recoverability | An unfixable problem inside the window moves the launch date; a fixable one moves workload |
| 3 | Risk class | Committed supply failure, operational, unmade decision, unfinished work, content, then product characteristic |
| 4 | Magnitude | Compare only within a kind; declared precedence handles different kinds |
| 5 | Risk identifier | Stable tie-breaker for byte-identical output |

Recoverability above magnitude prevents naive dollar ordering. SL-103 has $88,416 exposure versus
SL-101's $31,044, but SL-103 is contingent on a controllable buy decision the business leans
against; SL-101 is a committed supplier purchase order without a revised date. At equal severity,
SL-101 ranks first, and a test pins that order.

Magnitude stays in natural units: combining dollars and review share would invent precision.
Band boundaries are data-derived: the coverage threshold lies in an observed 17-point empty gap,
while the next-largest gap is six points; any boundary from 0.50 through 0.66 classifies all 79
rows identically.

Each Markdown risk prints severity and reason, magnitude, blast radius, source count,
recoverability, and days to the threatened milestone; JSON carries the full derivation.

## 5. Missing and conflicting data

Only total absence of usable input is a hard failure with exit code 1. A missing file, corrupt
JSON document, or truncated CSV file still yields a report that names the gap, applies a named
confidence reducer, and escalates human review.

An optimistic result has an additional **Insufficient Data** guard: sources capable of carrying a
risk must have been readable. This separates “looked and found none” from “could not look,” which
otherwise both produce zero risks and could turn absent evidence into **Ready**. Pessimistic
results need no such guard—a Critical finding survives partial input because its evidence exists.

Contradictions are resolved, never averaged: the most recent dated statement wins, then is checked
against the structured value. Thus Planning's positive view on 2026-02-10 loses to Operations'
contradiction on 2026-02-17 and Planning's own reversal on 2026-02-26. Averaging invents a claim;
first-read-wins selects stale evidence. A reversal itself applies a named confidence reducer.

## 6. Decisions, tradeoffs, and limitations

| Decision | Rejected alternative | Reason |
| --- | --- | --- |
| Model only extracts; templates write prose | Model-written summary | Uncomputable provenance defeats the design |
| CLI only | Chat interface | Free text invites model answers owned by deterministic policy |
| Lexicographic ranking | Weighted score | Factor order is readable and disputable; weights would be invented |
| One declarative policy module | Inline constants | Policy changes alter one constant, not functions |
| Fixed assessment date derived from data | Wall clock | Daily drift would break comparable reruns |
| Domain-native magnitudes | Normalized score | Cross-unit comparison invents precision |
| Severity from shortfall depth | Dollar exposure | Contingent and committed exposure are different risks |
| Offline lexicon default | Required credentials | The reproducible path must work without cloud access |

Known costs and limitations: the lexicon is weaker on ambiguous reviews; contradiction detection
is heuristic and tuned to this dataset's wording; one launch scenario is hardcoded; spreadsheet
support is an extension point, not a tested path; and using feedback from the live line to predict
unlaunched styles may be wrong. That comparable-product assumption is therefore a standing,
printed confidence reducer on every theme risk.

## 7. Test-enforced invariants

The suite has 141 offline, credential-free tests and runs in under a second.

| Invariant | Enforcement |
| --- | --- |
| Model cannot reach deterministic core | Import-graph assertion for analysis and scoring |
| Every citation resolves | Real-run references are walked back to source records |
| Every excerpt is verbatim | Cited records are reread and checked for the fragment |
| Reruns are byte-identical | Two in-process runs and a subprocess run are compared byte for byte |
| One problem becomes one risk | SL-103 collapse test and uniqueness of every problem key |
| Ranking is stable and defensible | Pinned relative order, total order without ties, and printed derivation |
| Degradation beats crashing | Missing source, corrupt JSON, and truncated CSV cases still render |
| Offline path is complete | Model-off run must contain all eight fields |
| Validator rejects invalid output | Hallucinated span, unknown theme, and unknown locator cases |
