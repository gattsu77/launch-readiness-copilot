# Production Architecture on Amazon Web Services (AWS)

Live Skims design: AWS and Python, with Snowflake as the software-as-a-service (SaaS) analytical
source and Aurora Postgres for operational state. [`production-considerations.md`](../production-considerations.md)
explains why the design ports; this document specifies the build, data split, code changes, and cost.

## Core decision

**Production is a loader swap plus an orchestration wrapper; the pipeline middle does not move.**

| Layer | Production treatment |
| --- | --- |
| Entry — `app/cli.py` | Replace with a Lambda handler and Step Functions state machine |
| Source resolution — `app/loaders/sources.py` `SOURCE_SPECS` | Replace filename stems with a connector registry |
| Format loaders — `app/loaders/{csv,json,markdown,xlsx}_loader.py` | Mostly delete; warehouse rows arrive typed |
| Typed records — `InventoryRow`, `Product`, `ReturnRecord`, note bullets | **Unchanged contract** |
| Extraction — `app/extraction/*`, `app/llm/*` | Logic unchanged; cache moves to Amazon Simple Storage Service (S3) |
| Analysis and scoring — `app/analysis/*`, `app/scoring.py` | **Unchanged** |
| Policy — `app/policy.py` | Code unchanged; versioned and review-gated |
| Rendering — `app/report/*` | Logic unchanged; output moves from a path to S3 and Aurora |

`InventoryRow` is source-agnostic. Conservatively counting all of `app/cli.py` and `app/loaders/`
as replaced, **1,258 of 6,381 lines change; 5,123, or 80%, do not**. Most of `sources.py` defines
dataclasses that also survive.

## Ingestion and data plane

```mermaid
flowchart TD
    ERP[(ERP and WMS systems)] ==> SNOW
    CAT[(Catalog and PDP CMS)] ==> SNOW
    PROJ[(Jira or Asana)] ==> SNOW
    REV[(Reviews and returns)] ==> SNOW
    DOCS[(Confluence Slack transcripts)] ==> SEG
    SEG{{Segment dated addressable records}} ==> S3RAW
    SNOW[(Snowflake warehouse)] ==>|query pinned by Time Travel| CONN
    S3RAW[(S3 versioned prose snapshots)] ==> CONN
    CONN{{Connectors return typed records}} ==> CORE
    CORE[Unchanged analysis scoring rendering]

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

Blue marks source systems, teal landing stores, orange rewritten components, and purple unchanged
compute. **ERP** is enterprise resource planning; **WMS** is warehouse management system; **PDP**
is product detail page; **CMS** is content management system.

Structured sources flow through Snowflake, not five runtime application programming interfaces
(APIs), to provide one snapshot boundary, one row/column access layer, and one loader query
language. Prose is the exception because it lacks a natural warehouse shape.

## Orchestration and compute

```mermaid
flowchart TD
    SCHED([EventBridge twice daily]) ==> SFN
    CHANGE([EventBridge source change]) ==> SFN
    MANUAL([Launch console on demand]) ==> SFN
    SFN{{Step Functions state machine}} ==> LOAD
    LOAD([Lambda load and snapshot]) ==> EXTRACT
    EXTRACT([Lambda extract and fallback]) ==> ASSESS
    ASSESS([Lambda analyse score render]) ==> WRITE
    WRITE([Lambda persist and notify]) ==> S3OUT
    WRITE ==> PG
    EXTRACT ==>|cache read and write| S3CACHE
    EXTRACT ==>|temperature zero| BR[Bedrock Claude Haiku]
    S3OUT[(S3 markdown and JSON reports)]
    PG[(Aurora Postgres run and risk state)]
    S3CACHE[(S3 cache by content hash)]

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

Blue marks triggers, orange orchestration, purple compute, and teal storage. **JSON** is JavaScript
Object Notation.

The four Lambdas map exactly to `app/orchestrator.py` stage boundaries. Separate Step Functions
tasks provide per-stage retry and timing plus intermediate artifacts for diffing adjacent stages
when evidence disappears. A measured cold live run takes about 27 seconds with four Bedrock calls;
offline takes under one second. Lambda at 1 GB with a five-minute timeout is ample. Fargate becomes
appropriate only when prose requires chunked extraction; that is a capacity change using the same
Python handler, not an architecture change.

## Snowflake–Aurora data split

These services are complementary:

| | Snowflake | Aurora Postgres |
| --- | --- | --- |
| Holds | Inputs the pipeline reads | State it produces |
| Data | Inventory snapshots, catalog dimensions, returns, reviews, campaign tasks | Runs, reports, risks, evidence, feedback, policy versions, review queue |
| Pattern | Few large analytical reads per run | Many small transactional console reads/writes |
| Reason | Existing ERP/WMS/commerce join point; masking and row policies | Sub-100ms user interface (UI) reads, foreign keys, per-user writes |
| Consistency | One pinned snapshot per run | Strong and transactional |

**Snowflake Time Travel replaces the committed `data/` directory as the reproducibility boundary.**
Each run stores a query timestamp beside `as_of` and policy version; reruns query
`AT (TIMESTAMP => ...)`. Thus a six-week-old report can be exactly reproduced despite live source
changes.

Minimal Aurora shape:

```sql
CREATE TABLE readiness_run (
  run_id uuid PRIMARY KEY, launch_id text NOT NULL, as_of date NOT NULL,
  snapshot_ts timestamptz NOT NULL, policy_version text NOT NULL,
  prompt_version text NOT NULL, model_id text,
  extraction_path text NOT NULL, status text NOT NULL, confidence text NOT NULL,
  human_review boolean NOT NULL, report_s3_uri text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE readiness_risk (
  run_id uuid NOT NULL REFERENCES readiness_run(run_id), risk_id text NOT NULL,
  problem_key text NOT NULL, rank int NOT NULL, severity text NOT NULL,
  magnitude_value numeric, magnitude_kind text, PRIMARY KEY (run_id, risk_id)
);
CREATE TABLE risk_feedback (
  risk_id text NOT NULL, launch_id text NOT NULL, actor text NOT NULL,
  action text NOT NULL, rationale text,
  created_at timestamptz NOT NULL DEFAULT now()
);
```

`extraction_path` is `model`, `lexicon`, or `mixed`; feedback actions are `accepted`, `dismissed`,
or `reprioritised`. `risk_id` is deliberately derived from `problem_key`, not rank or run, so
Monday's feedback still joins Friday's differently ranked risk. Existing `_risk_id()` already
provides this stable join key.

## Per-source ingestion

| Source | Origin and pattern | Core effect |
| --- | --- | --- |
| Inventory | ERP/WMS in Snowflake; pinned scheduled query, optionally change data capture (CDC) for near-real-time coverage | None; improves because a real WMS supplies the inbound date missing from the comma-separated values (CSV) file, retiring a confidence reducer and computing an inferred judgment |
| Catalog and PDP | Catalog mirror in Snowflake; per-run query and EventBridge webhook on publish change | None; webhook triggers an off-schedule run |
| Campaign checklist | Jira/Asana sync to Snowflake; incremental by task update | Simplifies: structured dependencies delete prose recovery |
| Returns | Warehouse table; incremental by return date and queried per run | None |
| Customer feedback | Append-only Snowflake review table; extract each new review once and cache by content hash | None |
| Launch notes | Confluence, Slack, or transcripts to S3; segment first into dated, addressable records | Hard case: emit stable locators and replace note routing |

Every structured source is a structured query language (SQL) query mapped to a dataclass. Notes
must define a stable, citable “bullet” in mutable threads; shifting locators invalidate citations.

## Loader rewrite

The filename registry at `app/loaders/sources.py` becomes a registry with the same logical keys
(`catalog`, `inventory`, `feedback`, `returns`, `campaign`, `notes`) whose connectors return the
existing typed records. A shortened inventory connector illustrates the contract and controls:

```python
import os
from datetime import datetime
import boto3
import snowflake.connector
from app.loaders.sources import InventoryRow

# SECURITY-REVIEW: Retrieve the private key per cold start from Secrets Manager.
# Its execution role can read only this Amazon Resource Name (ARN); never log it.
def _connect() -> snowflake.connector.SnowflakeConnection:
    secret = boto3.client("secretsmanager").get_secret_value(
        SecretId=os.environ["SNOWFLAKE_SECRET_ARN"]
    )
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        private_key=secret["SecretBinary"],
        role=os.environ["SNOWFLAKE_ROLE"],  # Read-only, least privilege.
        warehouse=os.environ["SNOWFLAKE_WAREHOUSE"],
        session_parameters={"QUERY_TAG": "launch-readiness"},
    )

_INVENTORY_SQL = """
SELECT sku, product_id, color, size, warehouse, units_available, units_incoming,
       expected_launch_week_demand, status
FROM analytics.launch.inventory_position AT (TIMESTAMP => %(snapshot_ts)s)
WHERE launch_id = %(launch_id)s ORDER BY sku
"""

def load_inventory(launch_id: str, snapshot_ts: datetime) -> tuple[InventoryRow, ...]:
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(_INVENTORY_SQL, {"launch_id": launch_id, "snapshot_ts": snapshot_ts})
        return tuple(InventoryRow(i, *row) for i, row in enumerate(cur, 1))
```

The query remains parameterized for caller-supplied input; credentials stay out of code, config,
logs, and run metadata. The connector returns exactly the CSV loader's typed object, so
`coverage_with_incoming`, `unmet_units_with_incoming`, the 0.58 band, price join, and
`problem_key` merge remain source-blind.

Locators do require redesign: replace `row 17, SKU SL-101-SAB-2X`—where **SKU** means stock keeping
unit—with the more durable business key and snapshot pin, such as
`SKU SL-101-SAB-2X as of 2026-03-02T06:00Z`. Parsing coercions such as `coerce_int` mostly
disappear, but validation must still reject negative counts/demand and non-finite or negative
prices because typed warehouse data can still be invalid.

## Bedrock production controls

The client already targets Amazon Bedrock and has run live in `us-east-1` against
`us.anthropic.claude-haiku-4-5-20251001-v1:0`.

- Keep the current `us.` cross-region inference profile for failover and throughput headroom.
- Do not buy provisioned throughput: four calls per run at plausible cadence fit on-demand limits;
  bounded exponential backoff already handles `ThrottlingException`.
- Apply Bedrock Guardrails. Reviews may contain personally identifiable information (PII), and the
  closed-vocabulary output makes embedded prompt-injection detection inexpensive.
- Replace local `ResponseCache` storage with S3. Its frozen-dataclass `key`, `get`, and `put`
  interface needs no caller changes; existing secure hash algorithm 256-bit (SHA-256) content keys
  are valid object keys and share results across Lambda invocations.
- Use virtual private cloud (VPC) endpoints for Bedrock, S3, and Secrets Manager so traffic stays
  inside the VPC.

All Bedrock failures—missing library, expired credentials, `ClientError`, exhausted throttling
retries, timeout, unparseable output, or output-cap truncation—already return a result object and
fall back to the lexicon with a recorded reason. An outage therefore degrades a report; it neither
fails the run nor pages at 3 a.m.

## Permissions and security

The conceptual model is in [`production-considerations.md`](../production-considerations.md) §2.

| Control | Implementation |
| --- | --- |
| Launch visibility | Snowflake row access policy on `launch_id`, filtering at ingestion so downstream totals remain consistent |
| Cost/margin | Snowflake masking policy nulls `price_usd` |
| Pipeline identity | Identity and access management (IAM) role per Lambda, read-only Snowflake role, one secret ARN per stage; no shared stage account |
| Secrets | Secrets Manager rotation; no environment files or logs; consistent with `BedrockExtractor` and the boto3 chain |
| Delivery | API Gateway with Cognito or corporate identity provider (IdP); authorize on behalf of the requesting user at read time so cached reports cannot leak |
| Artifacts | S3 server-side encryption with Key Management Service (SSE-KMS), bucket denial of non-Transport Layer Security (TLS) traffic, Object Lock on audit copies |
| Audit | CloudTrail for Bedrock/Secrets Manager and Snowflake `ACCESS_HISTORY`, recording who read each launch's evidence |

Existing `app/analysis/context.py::price_of()` returns `None` when `price_usd` is absent rather than
misrepresenting it as zero. Masking therefore changes “398 units and $31,044” to “398 units”
without changing severity or rank and without post-render redaction: a data-quality degradation
path directly implements least-privilege output.

## Observability

Emit per-stage CloudWatch Embedded Metric Format (EMF):

| Metric | Alarm | Purpose |
| --- | --- | --- |
| `theme_agreement_rate` | Below 0.90 | Ground truth against human `return_reason_category`; currently 18/18 and free each run |
| `extraction_rejection_rate` | Above 0.05 | Detect prompt/model schema-compliance regression, not accuracy |
| `lexicon_fallback_count` | Sustained above 0 | Surface Bedrock degradation hidden by successful fallback |
| `sources_loaded` | Below 6 | Catch missing inputs that dangerously increase apparent confidence |
| `no_usable_input` | Any | Only hard failure; page differently from degraded reports |
| `run_duration_ms` by stage | 99th-percentile (p99) regression | Use existing orchestrator boundaries |
| `bedrock_cost_usd` | Daily budget | On cap, reuse lexicon fallback |

Alert on reproducible **status transitions**, not report creation: Ready to At Risk, a new Critical,
or human review changing to Yes. Query S3 JSON history through Athena or a Snowflake external table
to measure risk lifetime, recurring problem keys, and dismissals concentrated on a rule. That last
signal is the strongest evidence that a threshold is wrong and should be mandatory at its policy
review gate.

## Cost

From a measured cold run—four calls, 4,388 input tokens, 5,140 output tokens, **$0.030**:

| Component | Assumption | Monthly |
| --- | --- | --- |
| Bedrock | 20 active launches, two runs/day, about 40% cache hit | About $22 |
| Lambda | 1,200 runs, 30 seconds, 1 GB | Under $1 |
| Step Functions | 1,200 executions, five states | Under $1 |
| S3 | Reports, snapshots, extraction cache | A few dollars |
| Aurora Serverless v2 | 0.5–2 Aurora Capacity Units (ACU), near-zero off-hours | About $45–90 |
| Snowflake | Extra-small (XS) warehouse, minutes per run | Small, usage-dependent |

Aurora, not Bedrock, drives cost. Large language model (LLM) extraction is bounded at four calls
per run rather than by record count; a naive per-review design would make roughly 60 calls on this
dataset and grow linearly with the review corpus.

## Three-phase migration

1. **Lift unchanged.** Package the existing command-line interface (CLI) as Lambda; read the same
   six files from S3 and write reports there. Byte-identical local/cloud output verifies packaging,
   IAM, and Bedrock in a real account.
2. **Swap structured sources.** Add Snowflake connectors for inventory, catalog, returns, and
   campaign; Aurora run state; and business-key-plus-snapshot locators. Golden-report diffs guard
   every swap because identical data must produce identical deterministic findings.
3. **Address the hard cases.** Ingest Confluence/Slack notes, replace hand-written note routing
   with a learned approach, and connect human feedback to the console.

Phases 1–2 are mechanical and low-risk; phase 3 deliberately isolates both genuine design strains.

## Known limits

- **Note routing:** the ordered regular-expression list is hand-written for one launch's vocabulary
  and is the repository's least generalizable code. A test loudly rejects every unrouted bullet,
  but routing must change before real notes arrive.
- **Prose scale and locator stability:** 100-times more notes exceed the input cap and require
  chunking. Locators must survive chunk boundaries or every citation can shift.
- **Threshold drift:** the 0.58 coverage band came from a 17.4-point discontinuity in this dataset;
  live data will move it. Profiling may emit a **proposal, never a decision**. New fields may be
  auto-adopted because they add evidence; thresholds may not because they alter conclusions.
  Unattended band movement breaks reproducibility and auditability together.
