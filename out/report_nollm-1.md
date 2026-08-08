# Launch Readiness Report

## Launch Name

Soft Lounge Spring Drop

## Overall Readiness Status

**Not Ready** - 3 Critical risks are open, each of which gates the launch on its own.

## Executive Summary

As of 2026-03-02, Soft Lounge Spring Drop (LNCH-2026-0315-SL) is 13 days from its 2026-03-15 launch date, and 3 Critical risks are open, each of which gates the launch on its own.

The single most significant risk is RISK-INVENTORY-SHORTFALL-SL-101: Soft Lounge Long Slip Dress (SL-101) launch-week coverage shortfall in XL, 2X, 3X. It is graded Critical because worst row covers 26% of launch-week demand, below the 35% severe-shortfall line.

Computed launch-week exposure across the ranked risks is $119,460 of unmet launch-week demand across 2 risks, calculated from inventory.csv joined to price_usd in product_catalog.json rather than reported by any source.

Upcoming campaign milestones: paid_media_start_date on 2026-03-10 in 8 days, email_send_date on 2026-03-14 in 12 days, and launch_date on 2026-03-15 in 13 days.

Theme extraction from free text agreed with the independent, human-written return_reason_category column on 18 of 19 returns, which is the accuracy check on the one part of this pipeline that interprets prose.

## Top Risks

### 1. Soft Lounge Long Slip Dress (SL-101) launch-week coverage shortfall in XL, 2X, 3X

- **Risk ID:** RISK-INVENTORY-SHORTFALL-SL-101
- **Severity:** Critical (Supply class)
- **Magnitude:** $31,044 of unmet launch-week demand (398 units)
- **Blast radius:** 6 SKUs; 1 style (SL-101); 2 colors (Onyx, Sable); 2 teams (Ops, Planning)
- **Confirmed by:** inventory.csv, launch_notes.md
- **Recoverability:** Not recoverable inside the launch window by the launch team: the constraint is a supplier commitment nobody on the team controls.
- **Threatens:** paid_media_start_date in 8 days
- **Why it ranks here:** severity Critical because worst row covers 26% of launch-week demand, below the 35% severe-shortfall line; magnitude $31,044 of unmet launch-week demand (398 units); blast radius 6 SKUs; 1 style (SL-101); 2 colors (Onyx, Sable); 2 teams (Ops, Planning); confirmed by 2 source files; not recoverable inside the launch window; 8 days to paid_media_start_date

6 SL-101 SKUs in XL, 2X, 3X across Onyx, Sable cover 26% to 32% of launch-week demand even counting inbound stock, leaving 398 units and $31,044 of demand unmet. Status is backordered, so the inbound units are not yet a delivery. Counting only stock already in the building the shortfall is 446 units and $34,788; inventory.csv has no arrival-date column, and the dated notes report no revised commit date, so the inbound units may not arrive in time. Corroborating signals: SL-101 launch-week inventory coverage: a delay is reported and not resolved (notes).

### 2. Soft Lounge Bike Short (SL-103) has no confirmed buy and cannot cover launch-week demand

- **Risk ID:** RISK-STYLE-DAY-ONE-READINESS-SL-103
- **Severity:** Critical (Decision class)
- **Magnitude:** $88,416 of unmet launch-week demand (1842 units)
- **Blast radius:** 27 SKUs; 1 style (SL-103); 3 colors (Bone, Onyx, Sable); 5 teams (Creative, E-commerce, Marketing, Merch, Merchandising)
- **Confirmed by:** campaign_checklist.json, inventory.csv, launch_notes.md, product_catalog.json
- **Recoverability:** Recoverable in principle because the blocker is an internal decision, but only until campaign assets and email copy are committed.
- **Threatens:** paid_media_start_date in 8 days
- **Why it ranks here:** severity Critical because worst row covers 31% of launch-week demand, below the 35% severe-shortfall line; magnitude $88,416 of unmet launch-week demand (1842 units); blast radius 27 SKUs; 1 style (SL-103); 3 colors (Bone, Onyx, Sable); 5 teams (Creative, E-commerce, Marketing, Merch, Merchandising); confirmed by 4 source files; recoverable inside the launch window; 8 days to paid_media_start_date

All 27 SL-103 SKUs are flagged pending_buy_confirmation and carry zero inbound units, so launch-week coverage tops out at 49% and bottoms at 31%. The 1842 units and $88,416 of unmet launch-week demand is contingent on a buy that has not been placed, which makes this a decision to be made rather than a shipment to be chased. Corroborating signals: Soft Lounge Bike Short (SL-103) has no publishable product page (catalog). SL-103 day-one readiness: teams are working from incompatible assumptions and nobody has flagged it (notes). CMP-02 (Product photography for PDP (all colors)) is in_progress on the same underlying gap (campaign). SL-103 day-one readiness: an outstanding decision is recorded without an owner or a date (notes).

### 3. The launch date: a decision is waiting on leadership sign-off with no owner of record

- **Risk ID:** RISK-LAUNCH-DATE-DECISION
- **Severity:** Critical (Decision class)
- **Magnitude:** 1 note signal (decision awaiting leadership)
- **Blast radius:** not quantified
- **Confirmed by:** launch_notes.md
- **Recoverability:** Recoverable only by a decision, and the notes state the decision is needed before the week of 3/9.
- **Threatens:** paid_media_start_date in 8 days
- **Why it ranks here:** severity Critical because decision awaiting leadership recorded in launch_notes.md at 2026-02-26 bullet 3, the most recent statement on this topic; magnitude 1 note signal (decision awaiting leadership); blast radius not quantified; confirmed by 1 source file; recoverable inside the launch window; 8 days to paid_media_start_date

launch_notes.md at 2026-02-26 bullet 3 records the question going to leadership and no answer coming back: 'Question raised for leadership'. Every other risk in this report is priced against a 2026-03-15 date that the team itself has not committed to, so this is the first thing to resolve rather than the last. Corroborating signals: The launch date: an outstanding decision is recorded without an owner or a date (notes).

### 4. Launch-week outbound capacity at DC-Louisville: the impact is stated but not confirmed

- **Risk ID:** RISK-DC-MIGRATION-CAPACITY
- **Severity:** High (Operational class)
- **Magnitude:** 1 note signal (unquantified operational impact)
- **Blast radius:** 2 teams (Fulfillment, Ops)
- **Confirmed by:** launch_notes.md
- **Recoverability:** Not recoverable by the launch team: the migration window and the 3PL's capacity are both outside its control, and neither has been confirmed.
- **Threatens:** paid_media_start_date in 8 days
- **Why it ranks here:** severity High because unquantified operational impact recorded in launch_notes.md at 2026-02-17 bullet 2, the most recent statement on this topic; magnitude 1 note signal (unquantified operational impact); blast radius 2 teams (Fulfillment, Ops); confirmed by 1 source file; not recoverable inside the launch window; 8 days to paid_media_start_date

launch_notes.md at 2026-02-17 bullet 2 states the impact as a ceiling with an open qualifier: 'could be reduced by up to 30% that week; still confirming with the 3PL'. That is a real risk with an unknown size. It is carried at full severity with reduced confidence rather than discounted to the low end of the range or accepted at the high end, because neither reading is supported yet.

### 5. CMP-01 is blocked and gates CMP-04

- **Risk ID:** RISK-CAMPAIGN-DEPENDENCY-CMP-01
- **Severity:** High (Execution class)
- **Magnitude:** 2 campaign tasks (CMP-01, CMP-04)
- **Blast radius:** 2 teams (Creative, Marketing)
- **Confirmed by:** campaign_checklist.json, launch_notes.md
- **Recoverability:** Not recoverable on a known schedule while the blocker has no ETA.
- **Threatens:** paid_media_start_date in 8 days
- **Why it ranks here:** severity High because CMP-04 cannot start until CMP-01 clears, and CMP-01 is blocked; only 2 days separate CMP-04's due date from paid_media_start_date, at or under the 2-day slack floor; the blocker has no stated ETA; magnitude 2 campaign tasks (CMP-01, CMP-04); blast radius 2 teams (Creative, Marketing); confirmed by 2 source files; not recoverable inside the launch window; 8 days to paid_media_start_date

CMP-04 (Paid social ad creative, Marketing, due 2026-03-08) states its dependency on CMP-01 in prose, and CMP-01 (Finalize hero campaign video asset, Creative) is blocked. paid_media_start_date falls on 2026-03-10, 2 days after CMP-04 is due, so any slip on CMP-01 lands directly on that date. No new ETA has been given for the blocker.

### 6. Waistband rolling is the dominant complaint on the comparable Soft Lounge line

- **Risk ID:** RISK-THEME-FIT-WAISTBAND-ROLLING
- **Severity:** High (Quality class)
- **Magnitude:** 35% of reviews and 39% of returns (7/20 and 7/18)
- **Blast radius:** 3 styles (SL-101, SL-102, SL-103); 2 teams (CX, Merchandising)
- **Confirmed by:** customer_feedback.md, launch_notes.md, returns_data.csv
- **Recoverability:** Not recoverable before launch: the garment construction is already made. The controllable part is sizing guidance, PDP copy, and CX readiness.
- **Threatens:** launch_date in 13 days
- **Why it ranks here:** severity High because 39% of records in both independent sources carry this theme, above the 25% materiality line; extracted themes agree with the human-written return category on 18 of 19 returns; magnitude 35% of reviews and 39% of returns (7/20 and 7/18); blast radius 3 styles (SL-101, SL-102, SL-103); 2 teams (CX, Merchandising); confirmed by 3 source files; not recoverable inside the launch window; 13 days to launch_date

The waistband rolling theme appears in 7 of 20 reviews (35%) and 7 of 18 returns (39%), against a materiality line of 25%. It clears that line in both files independently, and the reviews carry no theme column at all, so the two counts are not measuring the same annotation twice. Both files describe the already-live Soft Lounge line, not the four Spring Drop styles, so this is a comparable-product read: same Soft Lounge modal/spandex fabric and comparable construction; merchandising already uses this line to anticipate fit issues before a related launch. The closest Spring Drop styles by that mapping are SL-101, SL-102, SL-103.

### 7. Runs small is the dominant complaint on the comparable Soft Lounge line

- **Risk ID:** RISK-THEME-FIT-RUNS-SMALL
- **Severity:** High (Quality class)
- **Magnitude:** 30% of reviews and 28% of returns (6/20 and 5/18)
- **Blast radius:** 3 styles (SL-101, SL-102, SL-103); 2 teams (CX, Merchandising)
- **Confirmed by:** customer_feedback.md, returns_data.csv
- **Recoverability:** Not recoverable before launch: the garment construction is already made. The controllable part is sizing guidance, PDP copy, and CX readiness.
- **Threatens:** launch_date in 13 days
- **Why it ranks here:** severity High because 30% of records in both independent sources carry this theme, above the 25% materiality line; extracted themes agree with the human-written return category on 18 of 19 returns; magnitude 30% of reviews and 28% of returns (6/20 and 5/18); blast radius 3 styles (SL-101, SL-102, SL-103); 2 teams (CX, Merchandising); confirmed by 2 source files; not recoverable inside the launch window; 13 days to launch_date

The runs small theme appears in 6 of 20 reviews (30%) and 5 of 18 returns (28%), against a materiality line of 25%. It clears that line in both files independently, and the reviews carry no theme column at all, so the two counts are not measuring the same annotation twice. Both files describe the already-live Soft Lounge line, not the four Spring Drop styles, so this is a comparable-product read: same Soft Lounge modal/spandex fabric and comparable construction; merchandising already uses this line to anticipate fit issues before a related launch. The closest Spring Drop styles by that mapping are SL-101, SL-102, SL-103.

### 8. care_instructions is missing on 3 of 4 styles

- **Risk ID:** RISK-PDP-FIELD-CARE-INSTRUCTIONS
- **Severity:** High (Content class)
- **Magnitude:** 3 styles missing care_instructions
- **Blast radius:** 3 styles (SL-102, SL-103, SL-104); 3 teams (Legal, Merch, Merchandising)
- **Confirmed by:** campaign_checklist.json, launch_notes.md, product_catalog.json
- **Recoverability:** Recoverable in a day once legal sign-off lands; the copy itself is written.
- **Threatens:** paid_media_start_date in 8 days
- **Why it ranks here:** severity High because care_instructions absent on 3 styles; the page renders but the compliance copy is missing; promoted from Medium because 3 independent source files confirm the same problem (campaign_checklist.json, launch_notes.md, and product_catalog.json); magnitude 3 styles missing care_instructions; blast radius 3 styles (SL-102, SL-103, SL-104); 3 teams (Legal, Merch, Merchandising); confirmed by 3 source files; recoverable inside the launch window; 8 days to paid_media_start_date

care_instructions is null for SL-102, SL-103, and SL-104. The page can render without it, but the field carries garment-care and compliance language, so publishing without it is a legal exposure rather than a cosmetic gap. Corroborating signals: CMP-06 (PDP copy and metadata QA) is in_progress on the same underlying gap (campaign). Care instructions in the PDP: the date has been restated across updates and is not evidence of progress (notes).

## Evidence / Citations

### RISK-INVENTORY-SHORTFALL-SL-101 - Soft Lounge Long Slip Dress (SL-101) launch-week coverage shortfall in XL, 2X, 3X

- `inventory.csv`, row 16, SKU SL-101-SAB-2X: 17 available + 6 incoming vs 87 expected launch-week demand (26% with incoming, 20% on hand, status backordered, DC-LOUISVILLE)
- `inventory.csv`, row 15, SKU SL-101-SAB-XL: 27 available + 6 incoming vs 119 expected launch-week demand (28% with incoming, 23% on hand, status backordered, DC-LOUISVILLE)
- `inventory.csv`, row 8, SKU SL-101-ONY-3X: 14 available + 4 incoming vs 63 expected launch-week demand (29% with incoming, 22% on hand, status backordered, DC-LOUISVILLE)
- `launch_notes.md`, 2026-02-17 bullet 1: Ops flagged that the replenishment PO for SL-101 extended sizes (XL/2X/3X) in Onyx and Sable was delayed by the supplier by roughly two weeks. This directly contradicts what Planning said on 2/10 — Ops does not believe coverage is fine for those sizes at launch.
- `launch_notes.md`, 2026-02-26 bullet 2: Planning revisited the SL-101 extended-size numbers after Ops's 2/17 flag and now agrees coverage for XL/2X/3X in Onyx and Sable is "tight, not fine" — walking back the 2/10 assessment. No revised commit date from the supplier yet.
- `launch_notes.md`, 2026-02-10 bullet 1: Planning reported inventory coverage "looks fine across the board" for the March 15 date, based on the January buy.

### RISK-STYLE-DAY-ONE-READINESS-SL-103 - Soft Lounge Bike Short (SL-103) has no confirmed buy and cannot cover launch-week demand

- `inventory.csv`, row 46, SKU SL-103-ONY-XXS: 18 available + 0 incoming vs 59 expected launch-week demand (31% with incoming, 31% on hand, status pending_buy_confirmation, DC-LOUISVILLE)
- `inventory.csv`, row 58, SKU SL-103-SAB-M: 54 available + 0 incoming vs 174 expected launch-week demand (31% with incoming, 31% on hand, status pending_buy_confirmation, DC-LOUISVILLE)
- `inventory.csv`, row 72, SKU SL-103-BON-4X: 10 available + 0 incoming vs 32 expected launch-week demand (31% with incoming, 31% on hand, status pending_buy_confirmation, DC-LOUISVILLE)
- `product_catalog.json`, products[2].pdp_status: pdp_status is 'draft' for SL-103
- `product_catalog.json`, products[2].description: description is an empty string for SL-103
- `product_catalog.json`, products[2].image_urls: image_urls is an empty list for SL-103
- `launch_notes.md`, 2026-03-02 bullet 2: SL-103 buy decision still not finalized — Merch is leaning toward holding it out of the day-one drop and adding it in a restock, but this has not been confirmed with E-commerce or Marketing, who have already included it in campaign creative and email copy.
- `campaign_checklist.json`, task CMP-02: Product photography for PDP (all colors) is in_progress, due 2026-03-05 - SL-103 Bike Short photography not yet scheduled; style still in draft PDP status.
- `launch_notes.md`, 2026-02-10 bullet 2: Merch flagged that SL-103 (Bike Short) is still a draft PDP and the buy hasn't been finalized — team is deciding whether it ships day-one or in a restock two weeks later.

### RISK-LAUNCH-DATE-DECISION - The launch date: a decision is waiting on leadership sign-off with no owner of record

- `launch_notes.md`, 2026-02-26 bullet 3: Question raised for leadership: should launch date hold at 3/15, or should the team consider a one-week delay to let the extended-size PO land and resolve the DC migration overlap? No decision made in this meeting — flagged as needing leadership sign-off before the week of 3/9.

### RISK-DC-MIGRATION-CAPACITY - Launch-week outbound capacity at DC-Louisville: the impact is stated but not confirmed

- `launch_notes.md`, 2026-02-17 bullet 2: Fulfillment center (DC-Louisville) will be mid-way through a WMS migration the week of March 9–13, which overlaps the launch date. Ops says outbound capacity could be reduced by up to 30% that week; still confirming with the 3PL.
- `launch_notes.md`, 2026-02-17 bullet 3: No update yet on whether the migration window will shift.

### RISK-CAMPAIGN-DEPENDENCY-CMP-01 - CMP-01 is blocked and gates CMP-04

- `campaign_checklist.json`, task CMP-04: Paid social ad creative - Depends on hero video asset (CMP-01) (status in_progress, due 2026-03-08)
- `campaign_checklist.json`, task CMP-01: Finalize hero campaign video asset is blocked, due 2026-03-01 - Waiting on final legal approval of on-model footage. Blocked since 2026-02-24.
- `launch_notes.md`, 2026-02-24 bullet 1: Legal put a hold on the hero campaign video pending a re-review of on-model footage usage rights. Creative does not have a new ETA.
- `launch_notes.md`, 2026-02-24 bullet 2: Because paid social creative depends on the hero video, paid media start (currently scheduled 3/10) is at risk of slipping.

### RISK-THEME-FIT-WAISTBAND-ROLLING - Waistband rolling is the dominant complaint on the comparable Soft Lounge line

- `customer_feedback.md`, Review #4471: waistband rolls
- `customer_feedback.md`, Review #4502: elastic at the top rolls
- `customer_feedback.md`, Review #4547: Waistband rolling
- `returns_data.csv`, row 1, RTN-8801: 'Waistband rolls down during wear' categorised 'Fit - Waistband' on SL-BODY-01-ONY-M
- `returns_data.csv`, row 2, RTN-8802: 'Elastic digs in and rolls' categorised 'Fit - Waistband' on SL-BRIEF-01-SAB-S
- `returns_data.csv`, row 7, RTN-8807: 'Waistband rolling' categorised 'Fit - Waistband' on SL-BODY-01-BON-2X
- `launch_notes.md`, 2026-02-19 bullet 2: CX is pre-writing macros for fit questions and drafting a sizing FAQ update, but is waiting on Merch to confirm whether the new styles use the same waistband construction as the current line or an updated one.
- `launch_notes.md`, 2026-02-19 bullet 3: Merch has not yet responded on whether the waistband construction changed.

### RISK-THEME-FIT-RUNS-SMALL - Runs small is the dominant complaint on the comparable Soft Lounge line

- `customer_feedback.md`, Review #4471: size up
- `customer_feedback.md`, Review #4519: Runs small
- `customer_feedback.md`, Review #4561: ran a little small
- `returns_data.csv`, row 4, RTN-8804: 'Sized up needed for hip' categorised 'Fit - Runs Small' on SL-BODY-01-ONY-XL
- `returns_data.csv`, row 6, RTN-8806: 'Ran small, sized up recommended' categorised 'Fit - Runs Small' on SL-BRIEF-01-ONY-M
- `returns_data.csv`, row 8, RTN-8808: 'Too snug in bust vs size chart' categorised 'Fit - Sizing Chart Mismatch' on SL-DRESS-01-ONY-3X

### RISK-PDP-FIELD-CARE-INSTRUCTIONS - care_instructions is missing on 3 of 4 styles

- `product_catalog.json`, products[1].care_instructions: care_instructions is null for SL-102 (Soft Lounge Ribbed Tank)
- `product_catalog.json`, products[2].care_instructions: care_instructions is null for SL-103 (Soft Lounge Bike Short)
- `product_catalog.json`, products[3].care_instructions: care_instructions is null for SL-104 (Soft Lounge Cropped Hoodie)
- `campaign_checklist.json`, task CMP-06: PDP copy and metadata QA is in_progress, due 2026-03-03 - 3 of 4 styles missing care instructions; pending merch sign-off before publish.
- `launch_notes.md`, 2026-02-10 bullet 3: Legal review of updated care label language is still pending for three styles; expected to clear "sometime before launch."
- `launch_notes.md`, 2026-03-02 bullet 1: Care instructions for SL-102, SL-103, and SL-104 are still not finalized in the PDP system pending legal sign-off from 2/10. Merch is targeting "early next week" but has said that for the past two updates.

### RISK-CAMPAIGN-TASK-CMP-05 - CMP-05 (Influencer seeding shipment) is 5 days past due and not_started

- `campaign_checklist.json`, task CMP-05: Influencer seeding shipment is not_started, due 2026-02-25 - Sample units not yet pulled from warehouse. Seeding date has already passed.
- `launch_notes.md`, 2026-02-26 bullet 1: Influencer seeding shipment was supposed to go out 2/25; samples have not been pulled from the warehouse yet. Marketing is asking whether to proceed with a delayed seeding date or drop that tactic for this launch.

### RISK-INVENTORY-THIN-COVER - 7 SKUs sit between the shortfall band and full launch-week cover

- `inventory.csv`, row 9, SKU SL-101-ONY-4X: 22 available + 4 incoming vs 39 expected launch-week demand (67% with incoming, 56% on hand, status in_stock, DC-LOUISVILLE)
- `inventory.csv`, row 44, SKU SL-102-SAB-3X: 37 available + 7 incoming vs 65 expected launch-week demand (68% with incoming, 57% on hand, status in_stock, DC-LOUISVILLE)
- `inventory.csv`, row 36, SKU SL-102-ONY-4X: 19 available + 6 incoming vs 36 expected launch-week demand (69% with incoming, 53% on hand, status in_stock, DC-LOUISVILLE)

## Recommended Actions

**ACT-01 - Escalate the SL-101 replenishment PO with the supplier for a committed arrival date, and prepare a size-level substitution or backorder message in case it does not land.**

- Owner: Planning
- Urgency: this week
- Why: RISK-INVENTORY-SHORTFALL-SL-101 is Critical because worst row covers 26% of launch-week demand, below the 35% severe-shortfall line
- Addresses: RISK-INVENTORY-SHORTFALL-SL-101

**ACT-02 - Get a documented go or no-go on the SL-103 buy before the paid media and email dates lock, and align E-commerce and Marketing to whichever way it goes.**

- Owner: Merchandising
- Urgency: this week
- Why: RISK-STYLE-DAY-ONE-READINESS-SL-103 is Critical because worst row covers 31% of launch-week demand, below the 35% severe-shortfall line
- Addresses: RISK-STYLE-DAY-ONE-READINESS-SL-103

**ACT-03 - Put the hold-or-delay decision in front of leadership with the coverage and campaign-dependency numbers attached, and record the outcome so every team plans against the same date.**

- Owner: Leadership
- Urgency: this week
- Why: RISK-LAUNCH-DATE-DECISION is Critical because decision awaiting leadership recorded in launch_notes.md at 2026-02-26 bullet 3, the most recent statement on this topic
- Addresses: RISK-LAUNCH-DATE-DECISION

**ACT-04 - Get a written capacity number from the 3PL and a decision on whether the migration window moves. Until one of those exists, plan launch-week outbound against the low end.**

- Owner: Ops
- Urgency: this week
- Why: RISK-DC-MIGRATION-CAPACITY is High because unquantified operational impact recorded in launch_notes.md at 2026-02-17 bullet 2, the most recent statement on this topic
- Addresses: RISK-DC-MIGRATION-CAPACITY

**ACT-05 - Get a dated commitment on CMP-01 from Creative, and prepare a paid social ad creative variant that does not depend on it so paid_media_start_date can hold.**

- Owner: Creative
- Urgency: this week
- Why: RISK-CAMPAIGN-DEPENDENCY-CMP-01 is High because CMP-04 cannot start until CMP-01 clears, and CMP-01 is blocked; only 2 days separate CMP-04's due date from paid_media_start_date, at or under the 2-day slack floor; the blocker has no stated ETA
- Addresses: RISK-CAMPAIGN-DEPENDENCY-CMP-01

**ACT-06 - Confirm with Merchandising whether the Spring Drop styles use the same construction as the live line, then publish sizing guidance and brief CX on waistband rolling before launch so the return rate is managed rather than discovered.**

- Owner: Merchandising
- Urgency: this week
- Why: RISK-THEME-FIT-WAISTBAND-ROLLING is High because 39% of records in both independent sources carry this theme, above the 25% materiality line; extracted themes agree with the human-written return category on 18 of 19 returns
- Addresses: RISK-THEME-FIT-WAISTBAND-ROLLING

**ACT-07 - Confirm with Merchandising whether the Spring Drop styles use the same construction as the live line, then publish sizing guidance and brief CX on runs small before launch so the return rate is managed rather than discovered.**

- Owner: Merchandising
- Urgency: this week
- Why: RISK-THEME-FIT-RUNS-SMALL is High because 30% of records in both independent sources carry this theme, above the 25% materiality line; extracted themes agree with the human-written return category on 18 of 19 returns
- Addresses: RISK-THEME-FIT-RUNS-SMALL

**ACT-08 - Get legal sign-off on the care label language and publish care_instructions for SL-102, SL-103, SL-104 before the PDP QA task closes.**

- Owner: Merchandising
- Urgency: this week
- Why: RISK-PDP-FIELD-CARE-INSTRUCTIONS is High because care_instructions absent on 3 styles; the page renders but the compliance copy is missing; promoted from Medium because 3 independent source files confirm the same problem (campaign_checklist.json, launch_notes.md, and product_catalog.json)
- Addresses: RISK-PDP-FIELD-CARE-INSTRUCTIONS

## Confidence Level

**Medium**

What reduced confidence:

- Fit and quality themes come from the already-live Soft Lounge line, not the four unlaunched Spring Drop styles
- data/inventory.csv carries no inbound arrival date, so inbound credibility is inferred from dated notes rather than measured
- A team's own assessment reversed over time (Planning 2026-02-10 vs 2026-02-26), so the current position may not be final
- At least one ETA has been restated across multiple updates
- At least one impact is stated as an unconfirmed range
- A launch-date decision is still open, so the plan itself may change

What supported confidence:

- All six source files loaded without warnings
- The highest-severity risks are each confirmed by more than one independent source file
- The extracted feedback themes agree with the independent structured return_reason_category column

## Human Review Required (Yes/No)

**Yes**

Triggers that fired:

- An unresolved decision is awaiting leadership sign-off
- At least one Critical-severity risk was identified
- Overall readiness status is At Risk or worse

## Contradictions Resolved

### SL-101 launch-week inventory coverage

- **Resolved position:** 2026-02-26 (Cross-functional Check-in): 'coverage for XL/2X/3X in Onyx and Sable is "tight, not fine"' [negative]
- **Rule applied:** most recent dated statement wins, corroborated against the computed value from the structured source; claims are never averaged and never resolved first-read-wins; the computed value agrees with the surviving claim (6 of 27 SL-101 SKUs are below the 58% shortfall band, worst SL-101-SAB-2X at 26%)
- **Superseded:** 2026-02-10 (Merch/Planning Sync): 'coverage "looks fine across the board"' [positive]
- **Superseded:** 2026-02-17 (Ops Standup): 'does not believe coverage is fine' [negative]

## Watch Items

Risks that fell below the Top Risks cut. Monitored, not actioned pre-launch.

- **RISK-CAMPAIGN-TASK-CMP-05** (Medium) - CMP-05 (Influencer seeding shipment) is 5 days past due and not_started. 1 campaign task (CMP-05).
- **RISK-INVENTORY-THIN-COVER** (Low) - 7 SKUs sit between the shortfall band and full launch-week cover. 7 SKUs.

## Data Gaps and Caveats

- inventory.csv carries no inbound arrival date, so whether units_incoming lands before launch week is inferred from dated notes rather than measured

## Run Metadata

- **As-of date:** 2026-03-02 (fixed from the latest dated note; no wall-clock time enters this report)
- **Policy version:** 2026-03-02.1
- **Prompt version:** v2
- **Extraction mode:** lexicon
- **Themes accepted / rejected:** 77 / 0
- **LLM calls / cache hits:** 0 / 0
- **Tokens in / out:** 0 / 0
- **Estimated LLM cost:** $0.000000

| Source file | Status | Records | Warnings |
| --- | --- | --- | --- |
| `campaign_checklist.json` | ok | 8 | 0 |
| `customer_feedback.md` | ok | 20 | 0 |
| `inventory.csv` | ok | 79 | 0 |
| `launch_notes.md` | ok | 16 | 0 |
| `product_catalog.json` | ok | 4 | 0 |
| `returns_data.csv` | ok | 18 | 0 |
