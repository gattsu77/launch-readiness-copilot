# Production Architecture on Amazon Web Services (AWS)

What this pipeline looks like running live at Skims, assuming AWS, Python, and a
software-as-a-service (SaaS) data platform — Snowflake for analytical sources, Aurora Postgres for
operational state.

[`production-considerations.md`](production-considerations.md) is the spoken answer to *why* the
design ports cleanly. This document is the concrete build: named services, the data-layer split,
the code that actually changes, and what it costs.

---

## The thesis, stated once

**Production is a loader swap plus an orchestration wrapper. The middle of the pipeline does not
move.**

| Layer | Modules | In production |
| --- | --- | --- |
| Entry | `app/cli.py` | **Replaced** by a Lambda handler and a Step Functions state machine |
| Source resolution | `app/loaders/sources.py` `SOURCE_SPECS` | **Replaced** — filename stems become a connector registry |
| Format loaders | `app/loaders/{csv,json,markdown,xlsx}_loader.py` | **Mostly deleted** — warehouse rows arrive typed |
| Typed records | `InventoryRow`, `Product`, `ReturnRecord`, note bullets | **Unchanged. This is the contract.** |
| Extraction | `app/extraction/*`, `app/llm/*` | Unchanged logic; cache backend swaps to Amazon Simple Storage Service (S3) |
| Analysis | `app/analysis/*` | **Unchanged** |
| Scoring | `app/scoring.py` | **Unchanged** |
| Policy | `app/policy.py` | Unchanged code, but versioned and gated behind review |
| Rendering | `app/report/*` | Unchanged; output goes to S3 and Aurora rather than a path |

`InventoryRow` has no idea whether it came from `inventory.csv` or a Snowflake result set. That is
the whole portability argument, and it is measurable: counting every line in `app/cli.py` and all
of `app/loaders/` as replaced, **1,258 of 6,381 lines change and 5,123 do not — 80% untouched.**
That is a conservative reading, since most of `sources.py` is the dataclass definitions themselves,
which survive intact.

---

## Diagram 1 — Ingestion and the data plane

```mermaid
flowchart TD
    ERP[(ERP and WMS operational systems)] ==> SNOW
    CAT[(Catalog service and PDP CMS)] ==> SNOW
    PROJ[(Project tool such as Jira or Asana)] ==> SNOW
    REV[(Review and returns platform)] ==> SNOW
    DOCS[(Confluence Slack meeting transcripts)] ==> SEG
    SEG{{Segmentation into dated addressable records}} ==> S3RAW
    SNOW[(Snowflake analytics warehouse)] ==>|scheduled query pinned by Time Travel| CONN
    S3RAW[(S3 raw prose snapshots versioned)] ==> CONN
    CONN{{Source connectors returning typed records}} ==> CORE
    CORE[Analysis scoring rendering unchanged]

    classDef source fill:#4A7FBA,stroke:#3A6A9A,color:#fff
    classDef process fill:#D4813A,stroke:#B06A2A,color:#fff
    classDef compute fill:#7B68B8,stroke:#5A4F98,color:#fff
    classDef storage fill:#3AAF8F,stroke:#2A9070,color:#fff

    class ERP,CAT,PROJ,REV,DOCS source
    class SEG,CONN process
    class CORE compute
    class SNOW,S3RAW storage

    linkStyle default stroke:#1a1a1a,stroke-width:3px,color:#000,font-weight:700
```

Blue is a system of record Skims already runs. Teal is where data lands. Orange is the layer that
gets rewritten. Purple is the layer that does not.

Four abbreviations appear in the node labels, kept short so they render cleanly: **ERP** is
enterprise resource planning, the system of record for purchasing and stock; **WMS** is warehouse
management system, which tracks what is physically in each building; **PDP** is the product detail
page a shopper lands on; and **CMS** is content management system, where that page's copy and
images live.

Everything structured funnels through Snowflake rather than being read from five application
programming interfaces (APIs) at run time.
That is deliberate: it gives one consistent snapshot boundary, one place to enforce row and column
access, and one query language for the loaders. Prose is the exception, because it has no natural
warehouse shape.

---

## Diagram 2 — Run orchestration and compute

```mermaid
flowchart TD
    SCHED([EventBridge schedule twice daily]) ==> SFN
    CHANGE([EventBridge event on source change]) ==> SFN
    MANUAL([On-demand run from the launch console]) ==> SFN
    SFN{{Step Functions readiness state machine}} ==> LOAD
    LOAD([Lambda load and snapshot]) ==> EXTRACT
    EXTRACT([Lambda extract with Bedrock and fallback]) ==> ASSESS
    ASSESS([Lambda analyse score render]) ==> WRITE
    WRITE([Lambda persist and notify]) ==> S3OUT
    WRITE ==> PG
    EXTRACT ==>|cache read and write| S3CACHE
    EXTRACT ==>|converse at temperature zero| BR[Amazon Bedrock Claude Haiku]
    S3OUT[(S3 report artifacts markdown and JSON)]
    PG[(Aurora Postgres run and risk state)]
    S3CACHE[(S3 extraction cache keyed by content hash)]

    classDef source fill:#4A7FBA,stroke:#3A6A9A,color:#fff
    classDef process fill:#D4813A,stroke:#B06A2A,color:#fff
    classDef compute fill:#7B68B8,stroke:#5A4F98,color:#fff
    classDef storage fill:#3AAF8F,stroke:#2A9070,color:#fff

    class SCHED,CHANGE,MANUAL source
    class SFN process
    class LOAD,EXTRACT,ASSESS,WRITE,BR compute
    class S3OUT,PG,S3CACHE storage

    linkStyle default stroke:#1a1a1a,stroke-width:3px,color:#000,font-weight:700
```

**JSON** in the artifact node is JavaScript Object Notation, the machine-readable form of the
report.

The four Lambdas map exactly onto the stage boundaries that already exist in `app/orchestrator.py`.
Splitting them across Step Functions tasks is what buys per-stage retry, per-stage timing, and the
artifact dumps that make "why is my team's issue missing" answerable by diffing two adjacent
stages.

**Sizing.** A measured cold live run is about 27 seconds with four Bedrock calls; offline is under
a second. That fits Lambda comfortably at 1 GB with a 5-minute timeout. Fargate becomes the right
answer only when the notes corpus grows past the point where extraction needs chunking — a
capacity question, not an architecture change, since the handler is the same Python.

---

## Where Snowflake ends and Aurora Postgres begins

These are not alternatives. They hold different things, and conflating them is the most common way
this kind of system gets built badly.

| | Snowflake | Aurora Postgres |
| --- | --- | --- |
| **Holds** | Source data the pipeline *reads* | State the pipeline *produces* |
| **Tables** | Inventory snapshots, catalog dimensions, returns, reviews, campaign tasks | Runs, reports, risks, evidence, human feedback, policy versions, review queue |
| **Access pattern** | Few large analytical reads per run | Many small transactional reads and writes from the console |
| **Why there** | Already the join point for ERP, WMS, and commerce; column masking and row access policies live here | Sub-100ms reads for a user interface (UI), foreign keys, and per-user writes that a warehouse handles badly |
| **Consistency need** | A pinned snapshot per run | Strong, transactional |

**The single best reason to read sources from Snowflake: Time Travel is the production equivalent
of the committed `data/` directory.** Byte-reproducibility currently holds because the inputs are
files in git. In a live warehouse the inputs move under you — so the run pins a query timestamp,
stores it in run metadata beside the existing `as_of` and policy version, and re-runs read
`AT (TIMESTAMP => ...)`. A report from six weeks ago reproduces exactly, which is what every other
promise in this system depends on.

A minimal Aurora schema:

```sql
CREATE TABLE readiness_run (
    run_id            uuid PRIMARY KEY,
    launch_id         text NOT NULL,
    as_of             date NOT NULL,
    snapshot_ts       timestamptz NOT NULL,   -- Snowflake Time Travel pin
    policy_version    text NOT NULL,
    prompt_version    text NOT NULL,
    model_id          text,
    extraction_path   text NOT NULL,          -- 'model', 'lexicon', or 'mixed'
    status            text NOT NULL,
    confidence        text NOT NULL,
    human_review      boolean NOT NULL,
    report_s3_uri     text NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE readiness_risk (
    run_id            uuid NOT NULL REFERENCES readiness_run(run_id),
    risk_id           text NOT NULL,          -- stable across runs, e.g. RISK-INVENTORY-SHORTFALL-SL-101
    problem_key       text NOT NULL,
    rank              int  NOT NULL,
    severity          text NOT NULL,
    magnitude_value   numeric,
    magnitude_kind    text,
    PRIMARY KEY (run_id, risk_id)
);

CREATE TABLE risk_feedback (
    risk_id           text NOT NULL,          -- deliberately not run-scoped
    launch_id         text NOT NULL,
    actor             text NOT NULL,
    action            text NOT NULL,          -- accepted | dismissed | reprioritised
    rationale         text,
    created_at        timestamptz NOT NULL DEFAULT now()
);
```

`risk_id` being derived from the problem key rather than from run position is what makes
`risk_feedback` work across runs — dismissing a risk on Monday still refers to the same risk on
Friday, even if it ranked differently. That property already exists in `_risk_id()` and was built
for readability; it turns out to be the join key a feedback loop needs.

---

## Per-source ingestion

| Source | Production origin | Pattern | Effect on the core |
| --- | --- | --- | --- |
| Inventory | ERP or WMS landed in Snowflake | Scheduled query at a pinned timestamp; change data capture (CDC) if near-real-time coverage is wanted | None. **Improves** — a real WMS supplies the inbound arrival date the comma-separated values (CSV) file lacks, which retires a standing confidence reducer and converts an inferred judgement into a computed one |
| Product catalog and PDP | Catalog service, mirrored to Snowflake, plus an EventBridge webhook on publish-state change | Query per run; webhook triggers an off-schedule run | None |
| Campaign checklist | Jira or Asana via a sync into Snowflake | Incremental by task update time | **Simplifies** — the dependency is a structured field, so prose recovery is deleted rather than ported |
| Returns | Warehouse table, incremental by return date | Query per run | None |
| Customer feedback | Review platform to an append-only Snowflake table | Extraction runs once per new review, cached by content hash | None |
| Launch notes | Confluence, Slack, or transcripts to S3 | **The hard one.** Segment into dated, addressable records before extraction | Loader must emit stable locators; the note routing table needs replacing |

The notes row is the honest exception and worth naming before anyone asks. Every other source is a
structured query language (SQL) query returning columns that map onto a dataclass. Notes require deciding what a "bullet" is in
a Slack thread and producing a locator stable enough to cite twice — and a locator that shifts
between runs breaks every citation pointing at it.

---

## What the loader rewrite actually looks like

The current source resolution is filename-based:

```24:31:app/loaders/sources.py
SOURCE_SPECS: dict[str, tuple[str, tuple[str, ...]]] = {
    "catalog": ("product_catalog", (".json",)),
    "inventory": ("inventory", (".csv", ".xlsx")),
    "feedback": ("customer_feedback", (".md",)),
    "returns": ("returns_data", (".csv", ".xlsx")),
    "campaign": ("campaign_checklist", (".json",)),
    "notes": ("launch_notes", (".md",)),
}
```

That dict becomes a connector registry keyed by the same logical names, and each connector returns
the same typed records the file loaders return today:

```python
# app/loaders/warehouse.py

import os
from datetime import datetime

import boto3
import snowflake.connector

from app.loaders.sources import InventoryRow

# SECURITY-REVIEW: credential retrieval. The private key never appears in code,
# config, logs, or run metadata; it is fetched per cold start from Secrets Manager
# under an execution role scoped to this one secret Amazon Resource Name (ARN).
def _connect() -> snowflake.connector.SnowflakeConnection:
    secret_arn = os.environ["SNOWFLAKE_SECRET_ARN"]
    secret = boto3.client("secretsmanager").get_secret_value(SecretId=secret_arn)
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        private_key=secret["SecretBinary"],
        role=os.environ["SNOWFLAKE_ROLE"],          # read-only, least privilege
        warehouse=os.environ["SNOWFLAKE_WAREHOUSE"],
        session_parameters={"QUERY_TAG": "launch-readiness"},
    )


_INVENTORY_SQL = """
    SELECT sku, product_id, color, size, warehouse,
           units_available, units_incoming, expected_launch_week_demand, status
    FROM analytics.launch.inventory_position
      AT (TIMESTAMP => %(snapshot_ts)s)
    WHERE launch_id = %(launch_id)s
    ORDER BY sku
"""


def load_inventory(launch_id: str, snapshot_ts: datetime) -> tuple[InventoryRow, ...]:
    """Returns exactly what the CSV loader returns, so nothing downstream changes."""
    with _connect() as conn, conn.cursor() as cur:
        # Parameterised, never interpolated: launch_id is caller-supplied.
        cur.execute(_INVENTORY_SQL, {"launch_id": launch_id, "snapshot_ts": snapshot_ts})
        return tuple(
            InventoryRow(
                row_number=index,
                sku=row[0],
                product_id=row[1],
                color=row[2],
                size=row[3],
                warehouse=row[4],
                units_available=row[5],
                units_incoming=row[6],
                expected_launch_week_demand=row[7],
                status=row[8],
            )
            for index, row in enumerate(cur, start=1)
        )
```

Three things to notice, because they are the reason this is a small change rather than a rewrite:

**The typed record is byte-for-byte the same object.** `coverage_with_incoming`,
`unmet_units_with_incoming`, the 0.58 band, the price join, the merge on `problem_key` — none of it
knows the source changed.

**The locator has to be rethought, not just ported.** `row 17, SKU SL-101-SAB-2X` — a row number
plus a stock keeping unit (SKU) — is meaningful because the CSV has a fixed row order. A warehouse query has no rows-in-a-file, so the locator
becomes the stable business key plus the snapshot pin — `SKU SL-101-SAB-2X as of 2026-03-02T06:00Z`
— which is *more* durable than a row number, not less. This is the one place where a mechanical
port produces something subtly wrong, so it needs deciding on purpose.

**The coercion layer mostly disappears, and that is a small loss.** Warehouse columns arrive typed,
so `coerce_int` and friends have less to do. But the *validation* they perform — rejecting negative
counts, non-finite prices, negative demand — must survive the move, because a warehouse will
happily hand you a negative unit count from a bad adjustment posting. Keep the checks even when the
parsing is gone.

---

## Bedrock in production

The extraction client already targets Bedrock and has been run live against
`us.anthropic.claude-haiku-4-5-20251001-v1:0` in `us-east-1`. What changes:

- **Cross-region inference profile** rather than a single-region model ID, for throughput headroom
  and failover. The `us.` prefix on the current model ID already is one.
- **Provisioned throughput is not warranted.** Four calls per run at any plausible launch cadence
  stays far inside on-demand limits, and the existing bounded retry with exponential backoff on
  `ThrottlingException` already handles the burst case.
- **Bedrock Guardrails** on the extraction call. The input is customer review text, which can
  contain personally identifiable information (PII), and the output contract is a closed
  vocabulary — so a guardrail here is cheap and catches prompt injection attempts embedded in a
  review.
- **The cache moves from local disk to S3.** `ResponseCache` is a frozen dataclass with three
  methods — `key`, `get`, `put` — so an S3-backed implementation satisfies the same interface with
  no caller changes. Keys are already secure hash algorithm (SHA-256) content hashes, which makes
  them safe S3 object keys and gives cross-invocation sharing that a Lambda ephemeral filesystem
  cannot.
- **Virtual private cloud (VPC) endpoints** for Bedrock, S3, and Secrets Manager so no traffic
  leaves the VPC.

**The fallback path is what makes all of this safe to operate.** Every Bedrock failure mode —
missing library, expired credentials, `ClientError`, throttle surviving retries, timeout,
unparseable response, output-cap truncation — already returns a result object rather than raising,
and the source reverts to the lexicon with the reason recorded. In production that means a Bedrock
outage degrades a report; it does not fail a run or page anyone at 3am.

---

## Permissions, concretely

The conceptual position is in [`production-considerations.md`](production-considerations.md) §2.
The AWS and Snowflake implementation of it:

| Control | Mechanism | Note |
| --- | --- | --- |
| Row-level: which launches you can see | Snowflake **row access policy** on `launch_id`, enforced at query time | Filtering at ingestion, not at render, so downstream totals stay internally consistent |
| Column-level: cost and margin | Snowflake **masking policy** on `price_usd` | Maps directly onto an existing code path — see below |
| Pipeline identity | Identity and access management (IAM) execution role per Lambda, read-only Snowflake role, one secret ARN each | No shared service account across stages |
| Secrets | Secrets Manager with rotation; never in env files or logs | Matches what `BedrockExtractor` already does with the boto3 chain |
| Report delivery | API Gateway with Cognito or the corporate identity provider (IdP), authorised **on behalf of** the requesting user at read time | A cached report cannot leak to a later reader with narrower access |
| Artifacts | S3 with server-side encryption via Key Management Service (SSE-KMS), bucket policy denying non-Transport Layer Security (TLS) traffic, Object Lock on the audit copy | Reports are evidence about launches that have not been announced |
| Audit | CloudTrail on Bedrock and Secrets Manager; Snowflake `ACCESS_HISTORY` | Answers who read which launch's evidence |

**The column-masking row is the one worth dwelling on**, because the code already handles it for an
unrelated reason:

```36:43:app/analysis/context.py
    def price_of(self, product_id: str) -> float | None:
        """Unit price, or ``None`` when the catalog could not supply one.

        ``None`` rather than ``0.0``: a missing price has to make the dollar
        figure disappear, because a $0 exposure reads as no exposure at all.
        """
        product = self.product(product_id)
        return product.price_usd if product and product.price_usd is not None else None
```

A Snowflake masking policy that nulls `price_usd` for a user without margin access produces exactly
the input this function was written to handle. The report degrades from "398 units and $31,044" to
"398 units", the risk keeps its severity and its rank, and nothing is redacted after the fact. A
degradation path built for data quality turns out to be the permissions model — which is a decent
sign the layering is right rather than a lucky coincidence.

---

## Observability

Emit CloudWatch metrics from each stage in **Embedded Metric Format (EMF)** so they are queryable
without a log-parsing layer:

| Metric | Alarm on | Why |
| --- | --- | --- |
| `theme_agreement_rate` | Below 0.90 | The one real ground-truth signal — extracted themes against the human-written `return_reason_category`, currently 18 of 18. Free on every run |
| `extraction_rejection_rate` | Above 0.05 | Schema compliance, not accuracy; catches a bad prompt or model deploy fast |
| `lexicon_fallback_count` | Above 0 sustained | Bedrock degradation that would otherwise be invisible, because the run still succeeds |
| `sources_loaded` | Below 6 | A silently missing source makes the report *more* confident, which is the dangerous direction |
| `no_usable_input` | Any | The only hard failure; distinguish "no report" from "degraded report" in paging policy |
| `run_duration_ms` per stage | 99th-percentile (p99) regression | Stage boundaries already exist in the orchestrator |
| `bedrock_cost_usd` | Daily budget | Cap fails over to the lexicon, reusing the existing fallback |

Two more pieces:

**Status transitions, not reports, are the alertable event.** Because reports are byte-reproducible,
a transition is a reliable diff between two runs rather than something inferred. Alert on Ready
becoming At Risk, a new Critical appearing, or human review flipping to Yes — not on the existence
of a report.

**Athena or a Snowflake external table over the S3 JSON reports** turns the whole history into a
queryable dataset: how long risks stay open, which problem keys recur across launches, whether
dismissals concentrate on one rule. That last one is the strongest available evidence that a
threshold is wrong, and it is exactly what a policy change should be required to show before
passing its review gate.

---

## Cost

Extrapolating from a measured cold run — 4 calls, 4,388 input and 5,140 output tokens, $0.030:

| Component | Assumption | Monthly |
| --- | --- | --- |
| Bedrock | 20 active launches, 2 runs/day, ~40% cache hit | ~$22 |
| Lambda | 1,200 runs at 30s and 1 GB | under $1 |
| Step Functions | 1,200 executions, 5 states | under $1 |
| S3 | Reports, snapshots, extraction cache | a few dollars |
| Aurora Serverless v2 | 0.5–2 Aurora Capacity Units (ACU), scales to near-zero off-hours | ~$45–90 |
| Snowflake | Extra-small (XS) warehouse, a few minutes per run | usage-dependent, small |

**Bedrock is not the cost driver — the always-on Aurora instance is.** That is worth saying out
loud, because it inverts the usual assumption about large language model (LLM) pipelines and it
follows directly from a design choice: extraction cost is bounded by a constant, four calls per
run, not by record count.
The naive one-call-per-review design would be roughly 60 calls on this data and would grow linearly
with the review corpus.

---

## Migration in three phases

**Phase 1 — lift, unchanged.** Package the existing command-line interface (CLI) as a Lambda, read
the same six files from S3, write reports to S3. No connector work. Proves the packaging, the IAM, and the Bedrock path in
a real account, and produces byte-identical output to the local run — which is a genuine
verification step, not a formality.

**Phase 2 — swap the structured sources.** Snowflake connectors for inventory, catalog, returns,
and campaign. Aurora for run state. Locator grammar revised to business key plus snapshot pin. The
golden-report diff against the committed example is the regression guard for every one of these
swaps, since the deterministic layer should produce identical findings from identical data
regardless of where it was read.

**Phase 3 — the hard one.** Notes ingestion from Confluence and Slack, note-routing replaced with
something learned rather than hand-written, and the human-feedback loop wired into the console.

The ordering is deliberate: phases 1 and 2 are mechanical and low-risk, and phase 3 contains both
of the places this design genuinely strains.

---

## Where it strains — named before being asked

**The note routing table.** An ordered regex list, hand-written for one launch's vocabulary, the
least generalisable code in the repo. Its only safety net is a test asserting no bullet falls
through unrouted, so the failure is loud rather than silent — but it needs replacing before a real
notes corpus hits it.

**Prose volume and locator stability.** A hundred-fold larger notes corpus exceeds the input cap
and requires chunking. Chunking requires locators that survive a chunk boundary, because a locator
that shifts breaks every citation pointing at it.

**Threshold drift.** The 0.58 coverage band was derived from a 17.4-point discontinuity in *this*
data. On live warehouse data that gap moves. The tractable answer is a profiling step that emits a
**proposal, not a decision** — but the line has to stay precise: new fields can be adopted
automatically because they only add evidence; new thresholds cannot, because they change
conclusions. If bands move unattended, both reproducibility and auditability break at once.
