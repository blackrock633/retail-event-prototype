# Prototype acceptance cases

Use the **Event ID** filter on the planner. These examples refer to seed 20261213. Use [scenarios.json](../reports/scenarios.json) for the current run's IDs. Use [target review](../reports/target_review.csv) to compare benchmarks. Inspect [the audit history](../data/audit_history.csv) for the actor, proposed change, decision and reason.

| Scenario | Event ID | Expected behavior |
|---|---|---|
| Manager transfer | E2026-00002 and E2026-00003 | Store S001 moves from U01 to U02 on July 1. June 19 keeps its original manager. The former manager's July 4 edit is denied. U02 can update notes. |
| Legitimate decrease | E2026-00004 | Two-day September event. The smaller venue approval changes $11,500 to $10,000. Version 1 survives. |
| Legitimate increase | E2026-00025 | Added appointment capacity increases $3,300 to $3,800 before launch. |
| Attempted retroactive reduction | E2026-00019 | Deny the September 8 proposal after the September 6 event. With $4,608 reported, the denominator remains $6,400. |
| Wrong record and field | E2026-00029 | The actor selected E2026-00028. Reject a note posted to the other record. Also reject projected-budget changes through the notes operation. |
| Other territory | E2026-00031 | Deny U21's edit at S006, assigned to U07. |
| Co-host, repeat events and weekly sales | E2026-00014 and E2026-00015 | Two events and two goals at S003 in the same week. U05 co-hosts the first. Count the store-week sales once and both event revenues. |
| Sunday to Monday | E2026-00008 | September 13–14 contributes both days to the week beginning September 7 as one event. |
| Season boundaries | E2026-00007, E2026-00005 and E2026-00009 | Exclude August 31 even though the event continues into fall. Include November 30 even though it ends in December. Exclude December 1. |
| Planned and cancelled | E2026-00010 and E2026-00020 | Retain register rows and commitments. Exclude them from completed events, missing-result counts and reported revenue. |
| Reported zero and missing result | E2026-00013 and E2026-00016 | Both count toward completed goals. Only the zero counts toward filed goals and average attainment. |
| Delayed and corrected results | E2026-00018 and E2026-00017 | Attribute the delayed filing to its start week. The corrected event contributes the latest $6,407.28 exactly once. |
| Goal outcomes | E2026-00023, E2026-00024 and E2026-00028 | Attainment equals 138%, 68% and 100% respectively. |
| Year boundaries | E2026-00021 and E2026-00032 | January 1 belongs to the week starting December 29, 2025. The December 31 plan produces no actuals. |

## How verification works

[The generator](../src/generate.py) materializes normalized rows, then derives the flat register from an SQL view. [The reporting program](../src/reporting.py) independently groups the raw table CSVs, chooses the latest approved version and submission, and deduplicates store-week sales by key. It reads neither the Excel results nor the SQL view.

[Model tests](../tests/test_model.py) check constraints, role boundaries, attempted overwrites, stale requests, rejected approvals, effective dates, scenario coverage, import failures, deterministic output and a changed seed. All mutations use an in-memory database or a temporary directory.

[Workbook tests](../tests/test_workbook.py) reopen the file with formula and cached-value readers. They compare every planner row, all location rows and every weekly row to the expected values. They check native tables, filter coverage, dropdowns, panes, error cells and reporting cutoffs. Counts compare exactly, monetary totals to the cent and rates to ten decimal places.

[Recalculation tests](../tests/recalculate.mjs) load a copy and vary revenue, status and the start of fall. An additional $100 must change both revenue totals by $100. Clearing that amount raises missing results by one. A reported zero restores the filed count. Cancelling the event removes its goal and revenue. Advancing the season excludes starts on its former first day without changing annual revenue. Each test restores its inputs.

## Before production

Recheck these cases under distinct manager, co-host, approver and auditor identities in the selected Microsoft environment. Include concurrent submissions, report export permissions, service calls outside the form and cutoffs in the agreed time zone. Open the file in desktop Excel to check recalculation, dropdowns, filters, print headers and layout in the target version. The automated results cover the synthetic fixture and reference implementation.
