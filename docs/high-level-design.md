# High-Level Design

The Launch Readiness Copilot turns six fragmented launch files into one evidence-cited verdict:
is the Soft Lounge Spring Drop ready, what are the top risks, and what should the business do
next. This document describes the shape of the system and the reasoning behind that shape. For
the file-by-file layout and run mechanics, see the repository
[`README.md`](../README.md#4-how-to-run).

---

## 1. The design thesis

Everything else follows from one claim:

> **The hard part is deterministic, and the language model's part is narrow.**

Counting, banding, corroborating across files, resolving contradictions, ranking, grading
confidence, and deciding escalation are all arithmetic and policy. The only genuinely hard
language problem in this data is reading intent out of prose — recognising that "the elastic at
the top rolls" and "the waistband rolls down" are one complaint, or that a bullet saying an
update has not arrived is a signal of absence. That is the model's entire job.

So the model returns a theme label, a polarity, and the verbatim span it read, tied to a source
locator. It never sees a count, never proposes a severity, and never writes a sentence that
reaches the report. Every number in the output is computed in Python from validated records, and
every sentence is templated from those numbers.

The practical consequence: **the report is a function of its inputs**. Two runs on the same files
produce byte-identical output, and switching the extractor between the offline lexicon and
Claude Haiku on Bedrock can change which themes are found, but cannot change a count, a
threshold, a severity, a ranking, the overall status, or the escalation decision.

---

## 2. System overview

```mermaid
flowchart TD
    OPERATOR([Launch manager running the CLI]) ==>|data directory and assessment date| ENTRY
    ENTRY{{Command line entry point}} ==> PIPELINE
    FILES[(Six fragmented launch files)] ==> LOADERS
    PIPELINE([Pipeline orchestrator]) ==> LOADERS
    LOADERS[Source loaders and typed record mapping] ==>|typed records and per-source load status| THEMES
    THEMES[Theme extraction and schema validation] ==>|validated theme labels with verbatim spans| DOMAIN
    DOMAIN[Five domain risk analysers] ==>|findings carrying their own evidence| POLICY
    POLICY[Deduplication severity ranking and verdict] ==>|ranked risks status confidence escalation| RENDER
    RENDER[Report renderers] ==> MD[(Markdown readiness report)]
    RENDER ==> JSON[(JSON readiness report)]
    RENDER ==> STDOUT([Headline printed to the terminal])

    classDef source fill:#4A7FBA,stroke:#3A6A9A,color:#fff
    classDef process fill:#D4813A,stroke:#B06A2A,color:#fff
    classDef compute fill:#7B68B8,stroke:#5A4F98,color:#fff
    classDef storage fill:#3AAF8F,stroke:#2A9070,color:#fff

    class OPERATOR,FILES source
    class ENTRY,PIPELINE,LOADERS,THEMES process
    class DOMAIN,POLICY,RENDER compute
    class MD,JSON,STDOUT storage
```

Blue is input, orange is orchestration and ingest, purple is computation, teal is output.

Five stages, each with one job, in one direction. No stage calls backwards, no analyser calls
another analyser, and the orchestrator is the only component that knows the order.

| Stage | Responsibility | Key invariant |
| --- | --- | --- |
| **Load** | Turn bytes into typed domain records addressable by locator, with a per-source status and warning list | A loader never decides whether something is a risk |
| **Extract** | Turn free text into validated theme labels from a closed, code-owned vocabulary | Nothing becomes a typed extraction until it passes the validator |
| **Analyse** | Detect problems per domain, each carrying its own evidence and computed magnitude | This layer cannot import the model client at all |
| **Score** | Deduplicate, resolve severity, rank, decide status, confidence, and escalation | Every function is pure — same findings in, same risks out |
| **Render** | Serialise one report object into markdown and JSON | Renderers compute nothing |

---

## 3. How a fact becomes a report sentence

The single most useful thing to understand about this system is the type ladder. Each step
narrows what downstream code is allowed to believe.

```mermaid
flowchart LR
    RAW[(Row 16 of the inventory file)] ==>|parsed and type-coerced| REC
    REC[Typed inventory record] ==>|coverage computed against demand| FIND
    FIND[Finding with proposed severity and evidence] ==>|grouped by problem key| RISK
    RISK[Deduplicated severity-resolved ranked risk] ==> SENT([Sentence in the executive summary])
    RISK ==> CITE([Citation naming the file and the record])
    RISK ==> ACT([Recommended action with a named owner])

    classDef source fill:#4A7FBA,stroke:#3A6A9A,color:#fff
    classDef compute fill:#7B68B8,stroke:#5A4F98,color:#fff
    classDef storage fill:#3AAF8F,stroke:#2A9070,color:#fff

    class RAW source
    class REC,FIND,RISK compute
    class SENT,CITE,ACT storage
```

Blue is the raw source, purple is the transformation chain, teal is what a reader finally sees.

The load-bearing types, all frozen dataclasses in one dependency-free module:

- **Evidence reference** — a source file, a locator, a verbatim excerpt, and the computed values
  behind it. The locator grammar is per-format: a CSV row number plus primary key, a JSON path, a
  task ID, or a note date plus bullet index. No risk may exist without at least one, and a test
  walks every reference a real run emits and resolves it back to a real record.
- **Finding** — one problem, seen by one analyser, in one domain, pre-deduplication. Carries a
  *proposed* severity, a computed magnitude in its own natural unit, a blast radius, a
  recoverability judgement, and the action its owning team would take.
- **Risk** — findings sharing a problem key collapsed into one, with severity resolved, evidence
  merged and deduplicated, and the contributing sources named.
- **Readiness report** — the eight required fields plus the permitted extras, rendered twice.

The **problem key** is the mechanism behind cross-file corroboration. SL-103 produces seven
separate signals — a draft product page, an empty description, empty images, null care
instructions, twenty-seven inventory rows awaiting a buy decision, an unscheduled photography
task, and a hold discussion in the notes. They share a problem key, so they become **one** risk
carrying seven evidence groups and a higher confidence, rather than seven risks that make a
reader do the joining themselves.

---

## 4. The deterministic boundary

```mermaid
flowchart TD
    PROSE[(Free text reviews note bullets and return details)] ==> EXTRACT
    EXTRACT[Theme extractor either offline lexicon or Bedrock] ==> VALID
    VALID{Schema validator}
    VALID ==>|rejected and counted| DROP([Dropped and disclosed in run metadata])
    VALID ==>|accepted| LABELS[Validated theme labels with verbatim spans]
    STRUCT[(Structured records from the catalog inventory and checklist)] ==> COUNT
    LABELS ==> COUNT[Counting share thresholds and corroboration]
    COUNT ==> RANK[Severity ranking status confidence and escalation]
    RANK ==> WORDS([Report prose templated from computed values])

    classDef source fill:#4A7FBA,stroke:#3A6A9A,color:#fff
    classDef process fill:#D4813A,stroke:#B06A2A,color:#fff
    classDef compute fill:#7B68B8,stroke:#5A4F98,color:#fff
    classDef storage fill:#3AAF8F,stroke:#2A9070,color:#fff

    class PROSE,STRUCT source
    class EXTRACT,VALID process
    class LABELS,COUNT,RANK compute
    class DROP,WORDS storage
```

Blue is untrusted input, orange is the only model-influenced region, purple is the deterministic
core, teal is what leaves the system.

Three enforcement points make this a property of the code rather than a claim in a README:

1. **A closed vocabulary owned by Python.** Twenty theme labels, nine customer-voice and eleven
   operational, defined in the extraction schema. A label the model invents is not a label.
2. **Validation after every call, for both clients.** The theme must be in the vocabulary for
   that request, the span must be a literal substring of the text that was sent, and the locator
   must name a record actually passed in. Failures are dropped and counted; if more than a third
   of one source's candidates fail, that source falls back to the lexicon entirely.
3. **An import rule with a test behind it.** Nothing under the analysis package or the scoring
   module may import the model package. A test asserts the import graph stays that way, so the
   boundary is checkable by inspection instead of by trust.

The offline lexicon and the Bedrock client satisfy the same protocol and return the same shape,
which is why the offline path is not a degraded mode — it is the default, and the committed
example run.

---

## 5. Ranking: the most opinion-shaped sentence, made auditable

"The most significant risks are…" is the one line in the report that looks like a judgement call,
so the ordering behind it is deliberately the most defensible thing in the codebase. Ordering is
**lexicographic over named factors**, not a weighted sum — any set of weights would be invented
rather than observed.

| Order | Factor | Why here |
| --- | --- | --- |
| 1 | Severity | Graded by domain rules with a stated reason |
| 2 | Recoverability | A problem nobody can fix inside the window moves the launch date; one that can only moves a workload |
| 3 | Risk class | Committed supply failure above operational above unmade decision above unfinished work above content above product characteristic |
| 4 | Magnitude | Compared only within a kind; across kinds a declared precedence decides |
| 5 | Risk identifier | Stability only, so reruns are byte-identical |

Recoverability sitting above magnitude is the rule that produces the answer a naive dollar
ranking gets backwards. SL-103 carries $88,416 of exposure against SL-101's $31,044, but
SL-103's shortfall is contingent on a buy decision the business itself controls and is leaning
against, while SL-101's is a supplier purchase order with no revised commit date. At equal
severity the committed one ranks first, and a test pins that relative order so a change to the
policy shows up as a regression rather than a surprise.

Two supporting decisions worth naming. **Magnitude is never normalised into a single score** —
comparing $88,416 of unmet demand against a 0.35 share of reviews on one axis would invent
precision the data cannot support. And **every band boundary is derived, not chosen**: the
coverage threshold sits inside a 17-point empty gap in the observed distribution, where the
next-largest gap anywhere is 6 points, so any boundary between 0.50 and 0.66 classifies all
seventy-nine rows identically.

Every ranked risk prints its own derivation — severity and why, magnitude, blast radius, how many
sources confirm it, recoverability, days to the threatened milestone — as one line in the
markdown and a full breakdown in the JSON. Someone in a launch meeting whose issue placed fourth
can see the five factors that put it there.

---

## 6. Incomplete and conflicting data as a feature

Bad input is the normal case here, not the exception, so degradation is designed rather than
caught.

```mermaid
flowchart TD
    START{{Run starts}} ==> DIR{Data directory resolves to a real directory}
    DIR ==>|no| HARD([Hard failure with exit code 1])
    DIR ==>|yes| LOAD{At least one source usable}
    LOAD ==>|no| HARD
    LOAD ==>|yes| PER{Every source usable}
    PER ==>|no| DEGRADE[Name the gap lower the confidence escalate for review]
    PER ==>|yes| CLEAN[Full evidence base]
    DEGRADE ==> GUARD
    CLEAN ==> GUARD{Would the verdict be optimistic}
    GUARD ==>|yes but sources were unreadable| INSUF([Insufficient Data])
    GUARD ==>|no| LADDER([Ready through Not Ready ladder])

    classDef process fill:#D4813A,stroke:#B06A2A,color:#fff
    classDef compute fill:#7B68B8,stroke:#5A4F98,color:#fff
    classDef storage fill:#3AAF8F,stroke:#2A9070,color:#fff

    class START,DIR,LOAD,PER process
    class DEGRADE,CLEAN,GUARD compute
    class HARD,INSUF,LADDER storage
```

Orange is ingest gating, purple is the decision path, teal is a terminal outcome.

The only hard failure is a total absence of usable input. One missing file, one corrupt JSON
document, one truncated CSV — each degrades the report: the source is named under data gaps,
confidence drops by a named reducer, and human review escalates.

The subtle part is the **Insufficient Data** guard. Risk counts alone cannot distinguish "we
looked and found nothing" from "we could not look", and both produce an empty risk list. Without
that guard, a run whose risk-bearing sources all failed to load reported **Ready** on the
strength of finding no risk, turning absent evidence into a launch signal. So an optimistic
verdict has to clear a second bar: the sources that would have carried a risk were actually
readable. A pessimistic verdict does not — a Critical finding survives a partial read, because
the evidence for it was found.

**Contradictions are resolved, never averaged.** Planning said coverage looked fine on
2026-02-10, Ops contradicted that on 2026-02-17, and Planning walked its own assessment back on
2026-02-26. The rule is: most recent dated statement wins, corroborated against the value
computed from the structured file. Averaging produces a number nobody said; first-read-wins
produces the wrong answer. And the fact that a team reversed itself becomes a named confidence
reducer in its own right, because a reversal is a reason to trust the current position less.

---

## 7. Extraction failure handling

```mermaid
flowchart TD
    REQ{{One batched request per free-text source}} ==> CALL{Model call succeeds within bounded retries}
    CALL ==>|no| FALL
    CALL ==>|yes| VAL{Rejection share under the ceiling}
    VAL ==>|no| FALL[Fall back to the offline lexicon for this source only]
    VAL ==>|yes| KEEP([Accepted themes for this source])
    FALL ==> KEEP
    FALL ==> META[(Fallback reason recorded in run metadata)]
    META ==> CONF([Confidence reducer and escalation trigger fire])

    classDef process fill:#D4813A,stroke:#B06A2A,color:#fff
    classDef compute fill:#7B68B8,stroke:#5A4F98,color:#fff
    classDef storage fill:#3AAF8F,stroke:#2A9070,color:#fff

    class REQ,CALL,VAL process
    class FALL compute
    class KEEP,META,CONF storage
```

Orange is the call and its gates, purple is the recovery path, teal is the recorded outcome.

**Fallback is per source, not per run.** One prompt that misbehaves does not discard the three
that worked. A missing client library, an expired token, a throttle after bounded retries, a
timeout, a reply that fails to parse, or a rejection share above a third — each logs one clear
line, reverts that source to the lexicon, and records the reason. A fallback is never silent: it
costs confidence and it fires a human-review trigger.

Cost control is structural rather than advisory. Extraction is **four batched calls per run,
fixed**, regardless of how many reviews or bullets exist — one per free-text source. Input is
capped and explicitly truncated per prompt, responses are cached on a content hash covering the
prompt version, the model identifier, and the prompt text, and the run records call count,
tokens, cache hits, and estimated cost. A prompt edit or a data change misses the cache; a plain
rerun is free. The offline path is the zero-cost floor.

---

## 8. Design decisions and what they cost

| Decision | Alternative rejected | Why |
| --- | --- | --- |
| Model restricted to extraction; all prose templated | Let the model write the executive summary | A confident sentence with no computable provenance is the exact failure this design exists to prevent |
| CLI, no natural-language question interface | A chatbot front door | A free-text entry point invites the model to answer questions the deterministic layer should own |
| Lexicographic ranking over named factors | Weighted score | Weights would be invented; a factor sequence can be read and disputed line by line |
| Every threshold in one declarative policy module | Constants inline at their use sites | A reviewer who disagrees with a number changes one constant, not a function |
| Assessment date fixed and derived from the data | Wall clock | Output would change daily and reruns would not be comparable |
| Magnitude kept in natural units per domain | One normalised score | Comparing dollars against share-of-reviews on one axis invents precision |
| Severity from shortfall depth, not dollar size | Rank by exposure | A large contingent exposure is a different problem from a small committed one |
| Offline lexicon as the default extractor | Require credentials | The default path must work on a machine with no cloud access, and it is the reproducible one |

The honest costs: the lexicon is genuinely weaker than the model on ambiguous reviews;
contradiction detection is heuristic and tuned to this data's phrasing; the launch scenario is
single and hardcoded; spreadsheet support exists as an extension point rather than a tested path;
and the comparable-product assumption — using feedback about the already-live line to predict the
unlaunched styles — is an inference that could be wrong, which is why it is a standing confidence
reducer printed wherever a theme risk is cited.

---

## 9. Where the invariants live

The design is only as real as what enforces it. 141 tests, offline, no credentials, under a
second:

| Invariant | Enforced by |
| --- | --- |
| The model cannot reach the deterministic core | An import-graph assertion over the analysis and scoring modules |
| Every citation resolves to a real record | A test that walks every reference from a real run back into the source file |
| Every excerpt is verbatim | A test that re-reads the cited record and checks the quoted fragment appears in it |
| Reruns are byte-identical | Two in-process runs compared byte for byte, plus a subprocess run compared against an in-process one |
| One problem is one risk | The SL-103 collapse test, plus an assertion that no problem key appears twice |
| Ranking is stable and defensible | A pinned relative order, a total-order-with-no-ties assertion, and a printed-derivation check |
| Degradation beats crashing | Missing source, corrupt JSON, and truncated CSV tests that assert a report still renders |
| The offline path is complete | An eight-field assertion on a run with the model forced off |
| The validator rejects what it must | Hallucinated span, out-of-vocabulary theme, and unknown locator cases |
