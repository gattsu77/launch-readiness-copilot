# Lexicon versus Bedrock: A Measured Comparison

The same six source files were run through both extractors, with every disagreement
adjudicated against source text. Neither wins outright: the large language model (LLM) is
more accurate on customer text with an independent human label; the lexicon is more
accurate on one operational note where a defensible model label conflicts with narrower
policy semantics. Both are threshold failures, not crashes, as the design predicts.

Here, **lexicon** means hand-written word and phrase matching rules that assign themes
without a model, network, or cost. **Bedrock** is the Amazon Web Services (AWS) service
used to run the Claude LLM, which interprets each passage and returns a theme, polarity,
and verbatim supporting span.

This tests the boundary described in [repository overview §6](../../README.md#6-the-deterministic--llm-boundary).
It also resolves one deliberately even-handed claim there: in one case, one reading is
objectively correct.

## 1. Method and run facts

Both runs used committed sample data, the same fixed assessment date and policy version;
only the extractor changed.

```bash
python3 -m app.cli --data-dir data --out /tmp/cmp/lex.md
python3 -m app.cli --data-dir data --llm bedrock --out /tmp/cmp/llm.md
```

Bedrock replayed four cached responses from a prior live call to
`us.anthropic.claude-haiku-4-5-20251001-v1:0`: 4 hits, 0 live calls, no fallback and 75
accepted themes. These match the recorded live run exactly (repository overview §4), so
the output is genuine, not a stub. Cache keys include prompt version, model identifier and
prompt text. Two consecutive runs per path produced byte-identical reports.

| Property | Lexicon | Bedrock |
| --- | --- | --- |
| Live calls | 0 | 0 (4 cache hits) |
| Themes accepted / rejected | 77 / 0 | 75 / 0 |
| Lexicon fallback | No | No |
| This-run cost | $0.00 | $0.00 |
| Cold live-run cost and time | $0.00 | $0.030, about 27 seconds |
| Byte-identical reruns | Yes | Yes |

## 2. Report-level effect

Seven of twelve top-level sections are byte-identical.

| Identical | Different |
| --- | --- |
| Launch name | Top risks |
| Overall readiness status | Evidence citations |
| Executive summary | Recommended actions |
| Confidence level | Watch items |
| Human review required | Contradictions resolved |
| Data gaps | |
| Required fields | |

All headline judgments survive:

| Judgment | Lexicon | Bedrock |
| --- | --- | --- |
| Status and reason | Not Ready; 3 Critical risks open | Identical |
| Confidence | Medium | Medium |
| Human review | Yes; 3 triggers | Same 3 |
| Top 3 risks, ordered | SL-101 shortfall; SL-103 day-one; launch-date decision | Identical |
| Contradictions resolved | 1 | 1; same outcome |

The contradiction section changes only quoted words. Topic, surviving position, two
superseded claims and corroborating computed value are the same because matching uses a
theme set, not one label.

Below rank 3:

| Rank | Lexicon | Bedrock |
| --- | --- | --- |
| 4 | Distribution centre migration capacity | **CMP-05 influencer seeding** |
| 5 | Campaign dependency CMP-01 | Distribution centre migration capacity |
| 6 | Waistband rolling | Campaign dependency CMP-01 |
| 7 | **Runs small** | Waistband rolling |
| 8 | Care-instructions product detail page field | Same |

Bedrock adds CMP-05 and drops runs-small; displacement reorders the other five. Both
changes come from one label each and point in opposite accuracy directions.

## 3. Extraction agreement

Among 57 records carrying a theme from either path:

| Lens | Agree | Differ |
| --- | --- | --- |
| Theme set | 41/57 (72%) | 16 |
| Theme set and polarity | 38/57 (67%) | 19 |

The three additional differences are polarity-only: lexicon marks `task_dependency` and
`unresolved_decision` negative; Bedrock marks them neutral. A pending decision is arguably
neutral, so Bedrock has the better argument, but all three are report-invisible. Polarity
is not generally inert: it is recorded on feedback evidence and, in
`app/analysis/notes.py`, determines whether a note asserts a positive or negative position
for contradiction detection. That logic only considers `coverage_claim`, `supply_delay`
and `cross_team_conflict`; none of the flipped labels qualify. On 2026-03-02 bullet 2, both
mark `cross_team_conflict` negative and differ only on accompanying
`unresolved_decision`. Severity uses theme and structured record, never polarity.

Neither path is silent where the other speaks. Both assign at least two themes to 32% of
records. Theme shares feeding the 25% materiality threshold are:

| Theme | Lexicon reviews | Bedrock reviews | Lexicon returns | Bedrock returns |
| --- | --- | --- | --- | --- |
| `fit_waistband_rolling` | 7/20 (35%) | 7/20 (35%) | 7/18 (39%) | 7/18 (39%) |
| **`fit_runs_small`** | **6/20 (30%)** | **4/20 (20%)** | **5/18 (28%)** | **4/18 (22%)** |
| `fit_true_to_size` | 5/20 (25%) | 5/20 (25%) | 0/18 | 0/18 |
| `quality_fabric_positive` | 6/20 (30%) | 6/20 (30%) | 0/18 | 0/18 |
| `quality_pilling` | 2/20 (10%) | 2/20 (10%) | 2/18 (11%) | 2/18 (11%) |
| `fit_sizing_chart_mismatch` | 1/20 (5%) | 1/20 (5%) | 1/18 (6%) | 1/18 (6%) |
| `quality_seam_failure` | 0/20 | 0/20 | 1/18 (6%) | 1/18 (6%) |
| `wrong_item_shipped` | 0/20 | 0/20 | 1/18 (6%) | 1/18 (6%) |
| `changed_mind` | 0/20 | 0/20 | 2/18 (11%) | 2/18 (11%) |

Only `fit_runs_small` moves. `fit_waistband_rolling` is the control: identical at 35% and
39%, safely above the threshold.

## 4. Runs-small: Bedrock is objectively right

Returns include a human-written `return_reason_category`, independent of extractor input.
Using the repository's `THEME_TO_RETURN_CATEGORY` mapping as adjudicator:

| Measure | Lexicon | Bedrock | Human column |
| --- | --- | --- | --- |
| Exact matches | 17/18 | **18/18** | — |
| False positives / negatives | 1 / 0 | **0 / 0** | — |
| `fit_runs_small` share | 5/18 (28%) | **4/18 (22%)** | **4/18 (22%)** |
| Above 25%? | **Yes** | No | No |

Bedrock exactly reproduces the human categories. Lexicon's sole error is:

> **RTN-8808** — human: `Fit - Sizing Chart Mismatch`; detail: `Too snug in bust
> vs size chart`; lexicon: `fit_sizing_chart_mismatch` and `fit_runs_small`; Bedrock:
> `fit_sizing_chart_mismatch`.

The lexicon matches snugness and chart mismatch, double-counting one complaint; the human
records only the root cause. Reviews without human labels show analogous behavior:

| Review | Text | Lexicon | Bedrock | Human-labelled return analogue |
| --- | --- | --- | --- | --- |
| #4471 | `waistband rolls down ... Might size up next time` | rolling and runs-small | rolling | RTN-8801 `Waistband rolls down during wear` → `Fit - Waistband` |
| #4615 | `Sizing chart didn't match ... too snug in the bust` | chart and runs-small | chart | RTN-8808 → `Fit - Sizing Chart Mismatch` |

The analogous human labels choose one root cause. In #4471, “might size up” is a coping
strategy, not an undersizing claim; token matching cannot distinguish remedy from defect.

One false positive raises the returns share from 22% to 28%, crosses 25%, and publishes a
High-severity risk, *“Runs small is the dominant complaint on the comparable Soft Lounge
line.”* Human-labelled data does not support it.

### 4.1 Why the built-in metric misses it

Both reports' `theme_agreement` in `app/analysis/feedback.py` says:

> extracted themes agree with the human-written return category on **18 of 18 returns**

The documented metric is any-match: a return agrees if any mapped theme matches the human
category; unmapped records are excluded. Thus lexicon's
`{fit_sizing_chart_mismatch, fit_runs_small}` receives credit because it contains the human
label. It measures recall and cannot penalize extra labels; precision is absent.

That omission is load-bearing. Extra themes increment numerators and can manufacture
threshold risks; missing themes cannot manufacture one. Exact-match agreement, 17/18
versus 18/18, would expose the defect. Therefore, on customer free text, **Bedrock is more
accurate and the difference changes the published risk.**

## 5. CMP-05: Bedrock is confidently wrong

Two records describe one event:

- Campaign CMP-05: `Sample units not yet pulled from warehouse. Seeding date has already passed.`
- Note 2026-02-26 bullet 1: `Influencer seeding shipment was supposed to go out 2/25; samples have not been pulled from the warehouse yet.`

| Record | Lexicon | Bedrock |
| --- | --- | --- |
| CMP-05 | `absent_update` | `supply_delay`, `unquantified_operational_impact` |
| Note bullet | `absent_update`, `unresolved_decision` | `supply_delay`, `unresolved_decision` |

Bedrock's consistent `supply_delay` supplies two-file corroboration, promoting CMP-05 from
watch item to rank 4. Calling an unshipped shipment delayed is semantically defensible, but
`app/analysis/notes.py` gives `supply_delay` external-supplier policy semantics: High,
Supply, unrecoverable by the launch team, Planning-owned, with supplier escalation,
committed arrival date and size-level fallback.

All are false here. Samples are in Skims' warehouse awaiting an internal pull; there is no
supplier, purchase order (PO), arrival commitment or size fallback.

| Output | Lexicon watch item | Bedrock rank-4 risk |
| --- | --- | --- |
| Severity / class | Medium / Execution | High / Supply |
| Recoverable | **true**; re-plan or drop | **false**; supplier-dependent |
| Owner | Marketing | Planning |
| Action | Marketing commits a new date or drops CMP-05 | Escalate supplier; get arrival date; decide size fallback |
| Blast radius | 1 team (Marketing) | 1 team (Marketing) |

Bedrock is internally inconsistent—Planning action but Marketing blast radius—and
unexecutable. Lexicon is correct on team, action and recoverability. Promotion also evicts
the correct Marketing action rather than merely adding a wrong line.

CMP-05 is genuinely five days overdue and `not_started`, arguably warranting more than a
watch item. That comes deterministically from due-date arithmetic in
`app/analysis/campaign.py`; both reports surface it and differ only in rank and framing.
Bedrock is right that it matters but wrong why: a dangerous, plausible, specific error with
a real citation.

Repository overview §6 already records this class as defect 3: `supply_delay` once produced
*“A replenishment PO is late”* despite no PO. Deriving the entity from the problem key fixed
the title only; owner, recoverability and action remain theme-keyed. The instance was fixed,
not the class.

## 6. Failure modes and mitigations

**Lexicon: co-occurrence.** Surface patterns assign every matching theme without
understanding remedy versus defect or root cause versus symptom. False positives
systematically accumulate on multi-concept problem records, inflate shares and cross
thresholds. Tighten patterns—for example, do not treat `size up` as runs-small within a
clause already claimed by rolling or chart mismatch.

**Model: plausible generalization.** Sentence meaning may be right while the selected label
has narrower downstream semantics. English `supply_delay` is broader than policy's
“external supplier missed a commitment,” which controls severity, owner, recoverability
and action. The model was not told that meaning. The result is local, fluent and confident.
Rename or split policy-bearing vocabulary, for example `external_supplier_delay` and
`internal_fulfilment_delay`; CMP-05 clearly matches the latter.

## 7. Verdict

- **Customer free text: Bedrock wins decisively.** It matches human categories 18/18 versus
  17/18, with zero false positives. That one record prevents a phantom High risk; all other
  customer-theme shares are identical, and the sole difference is near a threshold.
- **Operational text here: lexicon wins shallowly.** Its vague `absent_update` happened to
  route generically; Bedrock's more precise label routed specifically and wrongly. This is
  not dependable—unusual wording of a true supplier delay could reverse the result.
- **Practically, extractor choice barely changes this sample; measurement matters more.**
  Status, confidence, escalation, top three risks, contradiction and data gaps are
  identical. Decisions about launch are the same. Differences are one manufactured
  lexicon risk and one Bedrock-misattributed real risk at ranks 4–7, requiring comparable
  reviewer attention.

If forced to choose: **run Bedrock and treat CMP-05 as a known vocabulary defect, not a
finding.** Its wrong explanation concerns a real problem; lexicon invents a problem with a
percentage and citation. A reviewer can more readily correct the former.

## 8. Design implications

- **The deterministic core absorbed disagreement.** Seven of twelve sections remain
  byte-identical despite theme-set-and-polarity disagreement on 19/57 records. Coverage,
  dollar exposure, product-detail completeness, campaign arithmetic, severity, ranking,
  status and escalation triggers derive from structured data and do not move. Only
  permitted theme assignment moves.
- **Threshold fragility is measurable.** Runs-small is within three points of 25%, so one
  record flips it; rolling is 10–14 points above and cannot be flipped by observed
  disagreement. Repository overview §13 already notes this. Flagging shares within one
  record of a threshold as extraction-sensitive would catch runs-small under either path.
- **Policy-bearing labels need policy-bearing names.** CMP-05 is chiefly vocabulary-design,
  not model, failure: plain-English meaning exceeds encoded consequences. Any literal
  extractor could err; lexicon escaped by being less precise.
- **Cross-file corroboration amplifies truth and error.** It promotes both CMP-05's wrong
  framing and the credible SL-101 shortfall, so agreement across files cannot replace a
  tight vocabulary.
- **The human column is the sample's key asset.** It is the only independent judgment over
  matching records in six files, turning section 4 from opinion into measurement.
- **Measure precision and recall.** Any-match rewards finding the human label but ignores
  rejected extras; both paths score 18/18 despite the threshold-sensitive error. Production
  should track exact match and flag themes within one record of their threshold.

## 9. Reproduction

From the repository root:

```bash
python3 -m app.cli --data-dir data --out /tmp/cmp/lex.md
python3 -m app.cli --data-dir data --llm bedrock --out /tmp/cmp/llm.md
python3 -c "import json; print(json.load(open('/tmp/cmp/llm.json'))['run_metadata']['extraction'])"
```

Bedrock requires valid Amazon Web Services (AWS) credentials or all four committed
`.cache/llm/` entries. Otherwise it falls back per source to lexicon and records
`run_metadata.extraction.fallback_reason`; the reports then match and comparison is
vacuous. Verify `mode` is `bedrock` and `fell_back` is `false` before trusting a diff.

Section 4 scoring compares each return's themes with `return_reason_category` through
`app/extraction/schema.py`'s mapping. Section 5 adjudication inspects the `supply_delay`
branch in `app/analysis/notes.py` and due-date arithmetic in
`app/analysis/campaign.py`.
