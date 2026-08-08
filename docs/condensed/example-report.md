# Launch Readiness Report

Terminology: identifier (ID); stock keeping unit (SKU); operations (Ops); purchase order (PO); product detail page (PDP); distribution center (DC); third-party logistics provider (3PL); warehouse management system (WMS); customer experience (CX); frequently asked questions (FAQ); quality assurance (QA); estimated time of arrival (ETA); large language model (LLM).

## Launch Name
Soft Lounge Spring Drop

## Overall Readiness Status
**Not Ready** — three open Critical risks each independently gate launch.

## Executive Summary
As of 2026-03-02, Soft Lounge Spring Drop (LNCH-2026-0315-SL) is 13 days from its 2026-03-15 launch. The leading risk, RISK-INVENTORY-SHORTFALL-SL-101, is Critical because the worst Soft Lounge Long Slip Dress (SL-101) row covers 26% of launch-week demand, below the 35% severe-shortfall line. Across two ranked inventory risks, computed exposure is $119,460 of unmet launch-week demand, derived by joining `inventory.csv` to `price_usd` in `product_catalog.json`, not reported by a source. Milestones are `paid_media_start_date` on 2026-03-10 (8 days), `email_send_date` on 2026-03-14 (12 days), and `launch_date` on 2026-03-15 (13 days). Free-text theme extraction agreed with the independent human-written `return_reason_category` on all 18 returns.

## Top Risks

### 1. SL-101 launch-week coverage shortfall in XL, 2X, 3X
**RISK-INVENTORY-SHORTFALL-SL-101 — Critical, Supply.** Magnitude: 398 units and $31,044 unmet; blast radius: 6 SKUs, 1 style, 2 colors (Onyx, Sable), and 2 teams (Ops, Planning); confirmed by `inventory.csv` and `launch_notes.md`; threatens `paid_media_start_date` in 8 days. It ranks first because the worst row covers 26%, below the 35% severe-shortfall line, and is not recoverable by the launch team inside the window: supplier commitment is outside its control.

The six affected SKUs cover 26%–32% even with inbound stock; excluding inbound, the gap is 446 units and $34,788. Their `backordered` status means inbound is not delivered, `inventory.csv` has no arrival date, and dated notes provide no revised commitment. Notes corroborate an unresolved delay.

### 2. SL-103 has no confirmed buy and cannot cover launch week
**RISK-STYLE-DAY-ONE-READINESS-SL-103 — Critical, Decision.** Magnitude: 1,842 units and $88,416 unmet; blast radius: 27 SKUs, 1 style, 3 colors (Bone, Onyx, Sable), and 5 teams (Creative, E-commerce, Marketing, Merch, Merchandising); confirmed by `campaign_checklist.json`, `inventory.csv`, `launch_notes.md`, and `product_catalog.json`; threatens `paid_media_start_date` in 8 days. It ranks second because the worst row covers 31%, below 35%. It is recoverable through an internal decision, but only before campaign assets and email copy are committed.

All 27 SKUs are `pending_buy_confirmation`, have zero inbound units, and cover only 31%–49%. This is an unplaced-buy decision, not a shipment chase. Corroboration: SL-103 has no publishable PDP; teams have incompatible assumptions; CMP-02 photography remains `in_progress`; and the day-one decision has no owner or date.

### 3. Launch date awaits leadership sign-off with no owner
**RISK-LAUNCH-DATE-DECISION — Critical, Decision.** Magnitude: 1 note signal; blast radius: not quantified; confirmed by `launch_notes.md`; threatens `paid_media_start_date` in 8 days. It ranks third because the most recent statement, 2026-02-26 bullet 3, records a decision awaiting leadership. It is recoverable only by a decision required before the week of 3/9.

That note says “Question raised for leadership” with no answer. Every other risk assumes a 2026-03-15 date the team has not committed to; the decision also lacks an owner and date.

### 4. DC-Louisville launch-week outbound capacity is unconfirmed
**RISK-DC-MIGRATION-CAPACITY — High, Operational.** Magnitude: 1 note signal with unquantified impact; blast radius: Fulfillment and Ops; confirmed by `launch_notes.md`; threatens `paid_media_start_date` in 8 days. It ranks fourth because the most recent topic statement, 2026-02-17 bullet 2, reports an unquantified operational impact. It is not recoverable by the launch team because the migration window and 3PL capacity are external and unconfirmed.

The note says capacity “could be reduced by up to 30% that week; still confirming with the 3PL.” The report keeps full severity but reduces confidence rather than selecting either end of an unsupported range.

### 5. Blocked CMP-01 gates CMP-04
**RISK-CAMPAIGN-DEPENDENCY-CMP-01 — High, Execution.** Magnitude: 2 tasks (CMP-01, CMP-04); blast radius: Creative and Marketing; confirmed by `campaign_checklist.json` and `launch_notes.md`; threatens `paid_media_start_date` in 8 days. It ranks fifth because CMP-04 cannot start until blocked CMP-01 clears, its due date has only 2 days of slack before paid media (at or below the 2-day floor), and no blocker ETA exists. It is therefore not recoverable on a known launch-window schedule.

CMP-04 (Paid social ad creative, Marketing, due 2026-03-08) depends on blocked CMP-01 (Finalize hero campaign video asset, Creative); any slip directly threatens 2026-03-10.

### 6. Waistband rolling dominates comparable-line complaints
**RISK-THEME-FIT-WAISTBAND-ROLLING — High, Quality.** Magnitude: 7/20 reviews (35%) and 7/18 returns (39%); blast radius: SL-101, SL-102, SL-103 and CX, Merchandising; confirmed by `customer_feedback.md`, `launch_notes.md`, and `returns_data.csv`; threatens `launch_date` in 13 days. It ranks sixth because 39% of records in both independent sources carry the theme, above the 25% materiality line, and extraction agrees with all 18 human-written return categories. Construction is already made, so the risk is not recoverable before launch; only sizing guidance, PDP copy, and CX readiness are controllable.

Reviews have no theme column, so the sources are not duplicating one annotation. They concern the live Soft Lounge line, not the four Spring Drop styles, making this a comparable-product inference based on shared modal/spandex fabric, comparable construction, and Merchandising’s existing practice; SL-101/102/103 are the closest mapped styles.

### 7. Runs small dominates comparable-line complaints
**RISK-THEME-FIT-RUNS-SMALL — High, Quality.** Magnitude: 6/20 reviews (30%) and 5/18 returns (28%); blast radius: SL-101, SL-102, SL-103 and CX, Merchandising; confirmed by `customer_feedback.md` and `returns_data.csv`; threatens `launch_date` in 13 days. It ranks seventh because 30% of records in both independent sources carry the theme, above the 25% materiality line, and extraction agrees with all 18 return categories. Construction is already made, so the risk is not recoverable before launch; only sizing guidance, PDP copy, and CX readiness are controllable.

As above, the review source has no theme column, and this is a comparable-product inference from the live line’s shared fabric, comparable construction, and Merchandising’s practice, mapped most closely to SL-101/102/103.

### 8. `care_instructions` is missing on 3 of 4 styles
**RISK-PDP-FIELD-CARE-INSTRUCTIONS — High, Content.** Magnitude: 3 styles; blast radius: SL-102, SL-103, SL-104 and Legal, Merch, Merchandising; confirmed by `campaign_checklist.json`, `launch_notes.md`, and `product_catalog.json`; threatens `paid_media_start_date` in 8 days. It ranks eighth because the absent compliance copy affects three styles and three independent files, promoting it from Medium although pages render. It is recoverable in one day once Legal signs off because the copy is written.

The three values are null, creating legal rather than cosmetic exposure. CMP-06 is `in_progress` on the same gap, while notes show the date has been restated without evidence of progress.

## Evidence / Citations

### RISK-INVENTORY-SHORTFALL-SL-101
- `inventory.csv`, row 16, SKU SL-101-SAB-2X: 17 available + 6 incoming vs 87 demand (26% with incoming, 20% on hand, `backordered`, DC-LOUISVILLE).
- `inventory.csv`, row 15, SKU SL-101-SAB-XL: 27 + 6 vs 119 (28%, 23%, `backordered`, DC-LOUISVILLE).
- `inventory.csv`, row 8, SKU SL-101-ONY-3X: 14 + 4 vs 63 (29%, 22%, `backordered`, DC-LOUISVILLE).
- `launch_notes.md`, 2026-02-17 bullet 1: supplier delayed the SL-101 extended-size Onyx/Sable PO roughly two weeks; Ops directly contradicted Planning’s 2/10 “fine” assessment.
- `launch_notes.md`, 2026-02-26 bullet 2: Planning revised coverage to “tight, not fine”; no supplier commitment date.
- `launch_notes.md`, 2026-02-10 bullet 1: Planning said March 15 coverage “looks fine across the board,” based on the January buy.

### RISK-STYLE-DAY-ONE-READINESS-SL-103
- `inventory.csv`, row 46, SKU SL-103-ONY-XXS: 18 + 0 vs 59 (31% with incoming/on hand, `pending_buy_confirmation`, DC-LOUISVILLE).
- `inventory.csv`, row 58, SKU SL-103-SAB-M: 54 + 0 vs 174 (31%, `pending_buy_confirmation`, DC-LOUISVILLE).
- `inventory.csv`, row 72, SKU SL-103-BON-4X: 10 + 0 vs 32 (31%, `pending_buy_confirmation`, DC-LOUISVILLE).
- `product_catalog.json`, `products[2].pdp_status`: `draft` for SL-103.
- `product_catalog.json`, `products[2].description`: empty string for SL-103.
- `product_catalog.json`, `products[2].image_urls`: empty list for SL-103.
- `launch_notes.md`, 2026-03-02 bullet 2: buy remains undecided; Merch leans toward restock, while E-commerce and Marketing already include it in creative and email.
- `campaign_checklist.json`, task CMP-02: PDP photography `in_progress`, due 2026-03-05; SL-103 photography unscheduled and PDP draft.
- `launch_notes.md`, 2026-02-10 bullet 2: Merch flagged draft PDP and unfinalized buy; day-one versus two-weeks-later restock undecided.

### RISK-LAUNCH-DATE-DECISION
- `launch_notes.md`, 2026-02-26 bullet 3: leadership must choose 3/15 or a one-week delay for the extended-size PO and DC migration; no decision, sign-off needed before week of 3/9.

### RISK-DC-MIGRATION-CAPACITY
- `launch_notes.md`, 2026-02-17 bullet 2: DC-Louisville WMS migration during March 9–13 overlaps launch; outbound capacity may fall up to 30%, pending 3PL confirmation.
- `launch_notes.md`, 2026-02-17 bullet 3: no update on shifting the migration window.

### RISK-CAMPAIGN-DEPENDENCY-CMP-01
- `campaign_checklist.json`, task CMP-04: Paid social ad creative depends on CMP-01 (`in_progress`, due 2026-03-08).
- `campaign_checklist.json`, task CMP-01: Finalize hero campaign video asset is blocked, due 2026-03-01; awaiting legal approval since 2026-02-24.
- `launch_notes.md`, 2026-02-24 bullet 1: Legal held the video for usage-rights review; Creative has no ETA.
- `launch_notes.md`, 2026-02-24 bullet 2: dependency puts the 3/10 paid-media start at risk.

### RISK-THEME-FIT-WAISTBAND-ROLLING
- `customer_feedback.md`, Review #4471: “waistband rolls.”
- `customer_feedback.md`, Review #4502: “elastic at the top rolls.”
- `customer_feedback.md`, Review #4547: “Waistband rolling.”
- `returns_data.csv`, row 1, RTN-8801: “Waistband rolls down during wear,” `Fit - Waistband`, SL-BODY-01-ONY-M.
- `returns_data.csv`, row 2, RTN-8802: “Elastic digs in and rolls,” `Fit - Waistband`, SL-BRIEF-01-SAB-S.
- `returns_data.csv`, row 7, RTN-8807: “Waistband rolling,” `Fit - Waistband`, SL-BODY-01-BON-2X.
- `launch_notes.md`, 2026-02-19 bullet 2: CX is preparing macros and a sizing FAQ but awaits construction confirmation from Merch.
- `launch_notes.md`, 2026-02-19 bullet 3: Merch has not confirmed whether construction changed.

### RISK-THEME-FIT-RUNS-SMALL
- `customer_feedback.md`, Review #4471: “size up.”
- `customer_feedback.md`, Review #4519: “Runs small.”
- `customer_feedback.md`, Review #4561: “ran a little small.”
- `returns_data.csv`, row 4, RTN-8804: “Sized up needed for hip,” `Fit - Runs Small`, SL-BODY-01-ONY-XL.
- `returns_data.csv`, row 6, RTN-8806: “Ran small, sized up recommended,” `Fit - Runs Small`, SL-BRIEF-01-ONY-M.
- `returns_data.csv`, row 8, RTN-8808: “Too snug in bust vs size chart,” `Fit - Sizing Chart Mismatch`, SL-DRESS-01-ONY-3X.

### RISK-PDP-FIELD-CARE-INSTRUCTIONS
- `product_catalog.json`, `products[1].care_instructions`: null for SL-102 (Soft Lounge Ribbed Tank).
- `product_catalog.json`, `products[2].care_instructions`: null for SL-103 (Soft Lounge Bike Short).
- `product_catalog.json`, `products[3].care_instructions`: null for SL-104 (Soft Lounge Cropped Hoodie).
- `campaign_checklist.json`, task CMP-06: PDP copy/metadata QA `in_progress`, due 2026-03-03; 3/4 styles missing care instructions pending Merch sign-off.
- `launch_notes.md`, 2026-02-10 bullet 3: Legal review pending for three styles, expected “sometime before launch.”
- `launch_notes.md`, 2026-03-02 bullet 1: still pending since 2/10; Merch’s “early next week” target repeated for two updates.

### RISK-CAMPAIGN-TASK-CMP-05
- `campaign_checklist.json`, task CMP-05: Influencer seeding shipment `not_started`, due 2026-02-25; samples not pulled and seeding date passed.
- `launch_notes.md`, 2026-02-26 bullet 1: shipment missed 2/25; Marketing must delay or drop the tactic.

### RISK-INVENTORY-THIN-COVER
- `inventory.csv`, row 9, SKU SL-101-ONY-4X: 22 + 4 vs 39 (67% with incoming, 56% on hand, `in_stock`, DC-LOUISVILLE).
- `inventory.csv`, row 44, SKU SL-102-SAB-3X: 37 + 7 vs 65 (68%, 57%, `in_stock`, DC-LOUISVILLE).
- `inventory.csv`, row 36, SKU SL-102-ONY-4X: 19 + 6 vs 36 (69%, 53%, `in_stock`, DC-LOUISVILLE).

## Recommended Actions
- **ACT-01:** Escalate the SL-101 replenishment PO for a committed arrival date; prepare size-level substitution/backorder messaging. **Owner:** Planning. **Urgency:** this week. **Risk:** RISK-INVENTORY-SHORTFALL-SL-101 — Critical; worst row 26%, below 35%.
- **ACT-02:** Document go/no-go on the SL-103 buy before paid-media/email lock; align E-commerce and Marketing. **Owner:** Merchandising. **Urgency:** this week. **Risk:** RISK-STYLE-DAY-ONE-READINESS-SL-103 — Critical; worst row 31%, below 35%.
- **ACT-03:** Give leadership the hold/delay decision with coverage and dependency figures; record one planning date. **Owner:** Leadership. **Urgency:** this week. **Risk:** RISK-LAUNCH-DATE-DECISION — Critical; latest statement (2026-02-26 bullet 3) awaits leadership.
- **ACT-04:** Obtain written 3PL capacity and migration-window decisions; meanwhile plan outbound at the low end. **Owner:** Ops. **Urgency:** this week. **Risk:** RISK-DC-MIGRATION-CAPACITY — High; latest statement (2026-02-17 bullet 2) leaves impact unquantified.
- **ACT-05:** Get Creative’s dated CMP-01 commitment and prepare a CMP-01-independent paid-social variant. **Owner:** Creative. **Urgency:** this week. **Risk:** RISK-CAMPAIGN-DEPENDENCY-CMP-01 — High; blocked dependency, no ETA, and only 2 days of slack.
- **ACT-06:** Confirm Spring Drop construction, publish sizing guidance, and brief CX on waistband rolling before launch. **Owner:** Merchandising. **Urgency:** this week. **Risk:** RISK-THEME-FIT-WAISTBAND-ROLLING — High; 39% in both independent sources exceeds 25%, with 18/18 category agreement.
- **ACT-07:** Confirm Spring Drop construction, publish sizing guidance, and brief CX on runs-small risk before launch. **Owner:** Merchandising. **Urgency:** this week. **Risk:** RISK-THEME-FIT-RUNS-SMALL — High; 30% in both independent sources exceeds 25%, with 18/18 category agreement.
- **ACT-08:** Secure Legal sign-off and publish `care_instructions` for SL-102/103/104 before PDP QA closes. **Owner:** Merchandising. **Urgency:** this week. **Risk:** RISK-PDP-FIELD-CARE-INSTRUCTIONS — High; compliance copy is absent on three styles and confirmed by three files, promoting Medium to High.
- **ACT-09:** Commit a new CMP-05 date or formally drop the tactic. **Owner:** Marketing. **Urgency:** this week. **Risk:** RISK-CAMPAIGN-TASK-CMP-05 — Medium; due 2026-02-25 but still `not_started` on 2026-03-02.

## Confidence Level
**Medium.**

Reduced by: themes drawn from the live line rather than four unlaunched styles; no inbound-arrival date in `data/inventory.csv`; Planning’s assessment reversing between 2026-02-10 and 2026-02-26; a repeatedly restated ETA; an unconfirmed impact range; and the open launch-date decision. Supported by: all six files loading without warnings; each highest-severity risk having multiple independent source files; and extracted themes matching the independent `return_reason_category`.

## Human Review Required (Yes/No)
**Yes.** Triggers: unresolved leadership decision; at least one Critical risk; and overall status At Risk or worse.

## Contradictions Resolved
### SL-101 launch-week inventory coverage
- **Resolved:** 2026-02-26 Cross-functional Check-in — XL/2X/3X Onyx/Sable coverage is “tight, not fine” [negative].
- **Rule:** latest dated statement wins, corroborated by structured computation; never average claims or use first-read-wins. Computation agrees: 6/27 SL-101 SKUs fall below the 58% shortfall band; worst is SL-101-SAB-2X at 26%.
- **Superseded:** 2026-02-10 Merch/Planning Sync — coverage “looks fine across the board” [positive]; 2026-02-17 Ops Standup — “does not believe coverage is fine” [negative].

## Watch Items
Below the Top Risks cut; monitor without pre-launch action.
- **RISK-CAMPAIGN-TASK-CMP-05 (Medium):** Influencer seeding shipment is 5 days late and `not_started`; 1 task (CMP-05).
- **RISK-INVENTORY-THIN-COVER (Low):** 7 SKUs lie between the shortfall band and full launch-week cover.

## Data Gaps and Caveats
- `inventory.csv` has no inbound arrival date; whether `units_incoming` lands before launch week is inferred from dated notes, not measured.

## Run Metadata
- **As-of:** 2026-03-02, fixed from the latest dated note; wall-clock time excluded. **Policy:** 2026-03-02.1. **Prompt:** v2. **Extraction:** lexicon.
- **Themes:** 77 accepted / 0 rejected. **LLM calls/cache hits:** 0/0. **Tokens in/out:** 0/0. **Estimated LLM cost:** $0.000000.
- **Sources:** `campaign_checklist.json` ok, 8 records, 0 warnings; `customer_feedback.md` ok, 20, 0; `inventory.csv` ok, 79, 0; `launch_notes.md` ok, 16, 0; `product_catalog.json` ok, 4, 0; `returns_data.csv` ok, 18, 0.
