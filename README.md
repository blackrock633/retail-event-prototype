# Retail event prototype

**Devexana Consulting**

Synthetic fixture for a retail event modernization project, dated December 13, 2026. All identities, retailers, locations and amounts are fictional. The brief supplies the field list. No original workbook or company records were used.

## Start with one event

Open [the three-tab workbook](legacy/Retail_Events.xlsx) and filter **Event ID** to `E2026-00004`. The planner shows a $10,000 goal and $11,037.91 in sales. In [target review](reports/target_review.csv), the same event has an $11,500 original commitment. An approved venue change raised apparent attainment from **96.0% to 110.4%**. Both amounts and the approval are in [the commitment ledger](data/target_commitments.csv).

Compare `E2026-00019`. The proposed cut from $6,400 to $4,288 came after the event. [Audit entry A003246](data/audit_history.csv) records the denial. The effective goal stayed at $6,400. The resulting $4,608 in sales reached 72.0% of goal.

Excel represents a shared legacy file. It has filters, input checks and formulas. **Anyone with an editable copy can change its contents.** The database and policy tests demonstrate assignment checks, server-side decisions and immutable versions separately. No Microsoft environment has been provisioned.

## What the reports count

| Population | Completed | Filed | Missing | Original goals | Effective goals | Filed revenue | Revenue / filed goals |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2026 through Dec 13 | 1,469 | 1,403 | 66 | $12,022,300 | $12,058,500 | $11,770,623.43 | 102.1% |
| Sep 1 through Nov 30 | 482 | 462 | 20 | $3,957,800 | $3,966,800 | $3,873,526.40 | 102.0% |

The 1,660 events include 88 planned and 103 cancelled. The calendar has 53 Monday weeks touching 2026. Each event counts once in its start week. All completed goals stay in the totals, including goals awaiting results. The percentage compares revenue to the goals of filed events alone. Fall's simple average attainment is 101.0%. These choices are provisional.

**In Excel** filter the register by manager, location, status or Result. Red cells flag gaps. Change the amber fall dates in C5 and E5 on Fall Recap to test cutoffs. Weekly Results compares its fall columns to location totals in D5, F5 and H5. All three differences should be zero. Filters change visible rows only. The formula ranges cover the generated records. Regenerate for a different row count.

## Where to work

| Task | Files |
|---|---|
| Test the legacy import | [Flat event CSV](legacy/events.csv), [mapping configuration](config/mapping.json), [staging steps](docs/import.md) |
| Inspect the relational design | [Proposed model](docs/model.md), [executable SQL](model/schema.sql), [SQLite fixture](data/prototype.sqlite), one CSV per table in `data/` |
| Review definitions | [Data dictionary](docs/dictionary.md), [run settings](data/run.json) |
| Review controls | [Test cases](docs/test-cases.md), [scenario IDs](reports/scenarios.json), [event comparison](reports/target_review.csv) |
| Verify reports | [Weekly](reports/weekly.csv), [fall by location](reports/fall_by_store.csv), [summary](reports/summary.json), [test run](reports/validation.txt) |

The legacy CSV uses decimal USD and fractional rates. The normalized CSVs, database and reports use **integer cents** for columns ending in `_cents`. The change in unit is intentional. Empty results mean unknown. A filed zero is significant.

## Reproduce the data

Run from this directory. The fixture was built with Python 3.12 and SQLite 3.53. Use Python 3.12 with SQLite 3.37 or later. The generator and data tests use the standard library.

```sh
python3 src/pipeline.py --out runs/baseline
python3 src/pipeline.py --out runs/another-seed --seed 41
```

Both commands generate fresh CSVs, the database, reference reports and a test log. They leave the delivered workbook alone. For a different scenario, copy [scenario.json](config/scenario.json), edit it and pass `--config path/to/scenario.json`. Use a fresh directory for each run. Identical settings reproduce the data rows. IDs link records **within** a run. Use the regenerated scenario index across seeds.

To check the included workbook and fixture together, install the read-only XLSX dependency in a virtual environment and run the full suite.

```sh
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
```

To rebuild the Excel file as well, use the Codex spreadsheet runtime with Node.js, `@oai/artifact-tool` and its spreadsheet skill. The runner discovers the default runtime in the home directory. For another installation, expose the package through Node resolution and pass `--skill` with the directory containing `container_tools`.

```sh
python3 src/pipeline.py --out runs/with-excel --excel
```

This runs [the seeded generator](src/generate.py), [independent CSV calculations](src/reporting.py), [Excel builder](src/workbook.mjs), workbook formatting and structural checks, [live recalculation tests](tests/recalculate.mjs), and the Python suite. XLSX package identifiers can differ between exports. The packaged workbook opens without the builder. Verification used the spreadsheet runtime and a separate XLSX reader. Desktop Excel and production permissions still need acceptance testing.

## Decisions for discovery

Confirm what “Actual retailer” captures, which events belong in totals, the fall window and denominator, the unit of weekly sales, target cutoff and exception authority, co-host rights and ownership after reassignment. The [dictionary](docs/dictionary.md) identifies where each assumption lives. Treat every imported historical goal as unverified until evidence establishes its original amount.
