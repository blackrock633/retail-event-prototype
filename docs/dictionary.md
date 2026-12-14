# Data dictionary and decision register

## Evidence

**Brief** means the field or measure is in the description. **Prototype** means it was added to support a test or calculation. All column positions, exact labels, data types, allowed values, null rules and reporting definitions below are assumptions until the approved file is profiled. The three tab names follow the brief. Weekly calculations are known to exist. Their exact formulas remain open.

## Event Planner and Tracker

The table starts at B8. One row represents one event at one store. Column A contains navigation marks. The flat CSV uses the keys below and omits only the Excel allocation helper AD. The [machine-readable mapping](../config/mapping.json) contains aliases, staging requirements and type rules. Unqualified model attributes belong to `events` unless derived.

| Excel | Label | Key | Evidence | Type | Destination | Provisional meaning |
|---|---|---|---|---|---|---|
| B | Event ID | `event_id` | Prototype | text | `event_id` | Synthetic stable key. Preserve a source key or use a reviewed crosswalk. |
| C | Event date | `event_date` | Brief | date | `start_date` | Assumed equal to From date. Conflicts require review. |
| D | Location name | `location` | Brief | text | `stores.location_name` | Resolve to a unique store within market and account. |
| E | Status | `status` | Prototype | text | `status` | Proposed lifecycle. Missing source status stays unresolved. |
| F | Regional manager | `manager` | Brief | text | `assignments.manager_id` | Display name at event start. Resolve by approved staff key. |
| G | Co-host regional manager | `cohost` | Brief | text | `cohost_id` | Optional second manager. No additional event credit or store rights. |
| H | Market | `market` | Brief | text | `markets.market_name` | Fictional territory. |
| I | Account | `account` | Brief | text | `accounts.account_name` | Fictional retail partner. |
| J | Number of days | `days` | Brief | integer | `derived` | Inclusive end minus start plus one. |
| K | From date | `from_date` | Brief | date | `start_date` | First calendar day. |
| L | To date | `to_date` | Brief | date | `end_date` | Last calendar day, inclusive. |
| M | Event type | `event_type` | Brief | text | `event_type` | Six assumed formats. |
| N | Pop-up | `pop_up` | Brief | text | `pop_up` | Yes or No. Independent of format. |
| O | New or anniversary | `occasion` | Brief | text | `occasion` | New, Anniversary or Returning. Confirm encoding. |
| P | Focus or campaign | `campaign` | Brief | text | `campaign` | Quarter-specific synthetic campaign. |
| Q | Evite creation status | `evite` | Brief | text | `evite_status` | Provisional invitation workflow. |
| R | Event revenue goal | `goal` | Brief | usd | `target_commitments.amount_cents` | Latest approved amount. Imported goals remain unverified snapshots. |
| S | Projected budget | `budget` | Brief | usd | `projected_budget_cents` | Planned gross event spend. |
| T | Actual budget | `actual_budget` | Brief | usd | `revenue_submissions.actual_budget_cents` | Gross spend on last submission. |
| U | Actual retailer | `retailer` | Brief | usd | `revenue_submissions.retailer_cents` | Assumed partner contribution included in spend. Confirm whether currency or text. |
| V | Actual event revenue | `revenue` | Brief | usd | `revenue_submissions.revenue_cents` | Latest reported event sales. Zero is a filed result. Blank means unavailable. |
| W | % of goal reached | `pct_goal` | Brief | rate | `derived` | Actual event revenue divided by effective goal. Undefined if either is missing or goal is zero. |
| X | Actual weekly sales | `weekly_sales` | Brief | usd | `store_week_sales.sales_cents` | Entire store for Monday week of start. Repeated across filed events. Count once per store and week. |
| Y | Notes | `notes` | Brief | text | `notes` | Optional plain text. |
| Z | Store ID | `store_id` | Prototype | text | `store_id` | Synthetic canonical location identifier. |
| AA | Result | `result` | Prototype | text | `derived` | Filed, Missing or n.a. according to status and revenue. |
| AB | Week of | `week_start` | Prototype | date | `derived` | Monday of start week. |
| AC | Fall event | `in_fall` | Prototype | text | `derived` | Completed start inside inclusive controls. |
| AD | Fall sales allocation | `sales_share` | Prototype | allocation | `derived` | One equal share of store-week sales per filed fall event in that store-week. Sum without rounding. |

Dates are Excel dates or ISO calendar dates. Timestamps use UTC to the second. IDs are strings. Rates are fractions with 1.0 equal to 100%. USD fields in the legacy CSV have two decimals. Normalized fields ending in `_cents` store integer cents. AD is a working allocation in dollars that can carry fractional cents. Apply rounding after aggregation. An empty CSV field means absent. A zero amount is data. Undefined workbook ratios display `n.a.`.

## Fall Recap

C5 and E5 give the inclusive date controls, initially September 1 and November 30, 2026. Row 8 totals all stores. Rows 11 onward include stores with no events. All six measures were requested. **Every definition is provisional.**

| Measure | Calculation in this fixture | Confirm with the owner |
|---|---|---|
| Percentage of fall events | G5 divides completed fall starts by all completed starts in the register. F divides each store's completed fall starts by all completed fall starts. | Is the intended denominator annual activity, a location’s events, planned events or all fall events? |
| Events by location | E counts completed events by Store ID and start date. Cohosts do not multiply rows. | How should cancellations and events spanning seasons be handled? |
| Fall sales to date | H sums full reported store-week sales for weeks containing a filed fall start. Each store-week contributes once, including a partial boundary week. | Confirm calendar, whether non-event weeks are needed and whether to prorate boundary weeks. |
| Fall revenue goals | I sums the latest approved goal for every completed fall event. L includes only filed events. | Should the original commitment be the main benchmark? |
| Average event performance | K is the simple mean of individual attainment rates for filed events. Each event has equal weight. M separately divides J by L. | Confirm mean versus weighted attainment, including how to treat unreported results. |
| Event revenue | J sums the latest accepted submission for each eligible start. | Confirm revenue attribution, currency, taxes, returns and resubmissions. |

B through D identify the store and market. G in the table counts filed results. Missing equals E minus G. Every filed event in a store-week carries the same X value. AD splits that total equally among eligible filed fall events there. This avoids double counting, including when two events share a store-week. In the model the amount exists once per store and Monday. It represents all store activity and can include event revenue. Never add it to event revenue.

## Weekly Results

| Columns | Evidence | Calculation |
|---|---|---|
| B–C | Prototype | Monday through Sunday. Include every week touching the selected year, including empty weeks. |
| D | Brief | Completed event starts. Include each multi-day or co-hosted event once. |
| E–F | Prototype | Count filed results and subtract them from D to find missing results. |
| G | Brief | Sum effective goals of all completed starts. |
| H | Brief | Sum reported event revenue, including filed zeros. |
| I–J | Prototype | Sum goals with filed results and compute H divided by I. |
| K–M | Prototype | Completed starts, effective goals and event revenue inside the fall dates. Match by event date even if the week crosses the cutoff. |

Total rows use all underlying rows even when filtered. Amounts are sums of known values. A sum can be zero when there are no reports. Use Filed and Missing to interpret it. Ratios without a denominator are unavailable. Coverage checks in Weekly Results D5, F5 and H5 compare the fall columns to the location report.

## Source assumptions and changes

| Question | Current choice | Change point |
|---|---|---|
| Business calendar | 2026, as of Dec 13. No in-progress state. The generator avoids events in progress at the snapshot. | `config/scenario.json` year, as_of, fall_start, fall_end. Change all dates together. The workbook date controls recalculate fall only. |
| Generation volume | 25 managers, 12 locations each, 4–7 events per store, five markets, eight retailers. Four approvers, four analysts, five coordinators and two auditors complete the 40 users. | `stores_per_manager`, `events_per_store`, market/account lists and `dimensions()` in `src/generate.py`. |
| Revenue and budgets | Base goal by format in dollars, adjusted by tier, duration, season and random variation. Spend begins at 8–21% of goal. Partner share is inside gross spend. | `event_types`, `campaigns` and `generate_events()`. Invitation options follow the five positions in the default configuration. |
| Exceptions | Configurable cancellation, missing-result and amendment probabilities. Explicit cases remain even at zero probability. Latest submission more than three days after end is late. | Scenario probabilities, `late_after_days`, anchors and lag weights. |
| Assignment and target policy | One manager per store at an instant. Approver must differ from requester. Lock at 00:00 UTC on start date. Ten fixture transfers on July 1. | `transfer_date`, `transfers`, `src/policy.py` and `model/schema.sql`. Decide the business time zone before deployment. |
| Source layout | Aliases, numeric locale and staging requirements are configurable. | Work on a copy of `config/mapping.json` for each approved source layout. |

The configured generator intentionally preserves test cases spanning both sides of a transfer and fall. Use 1–24 stores per manager, 1–25 transfers, 4–18 events per store and 0–21 days for the late threshold. Leave room for the fixed probes. Place the transfer after January 21 and at least 22 days before fall, keep at least 30 fall days, and leave nine days after fall and five days after the snapshot in the same year. These are generator limits only.

When a definition changes, revise the metric here, update the Excel expression in `src/workbook.mjs` and independently revise `src/reporting.py`. Retain a boundary case for each agreed rule. Use a new run directory so the earlier definition remains reproducible.
