# Bringing in the approved workbook

The staging command reads XLSX or UTF-8 CSV and writes review files. It never changes the source or writes to the application tables. The delivered [mapping](../config/mapping.json) describes the synthetic layout. Preserve it for repeatable tests.

## Rehearse on the fixture

Run from the package root after installing [requirements.txt](../requirements.txt).

```sh
python3 src/stage.py legacy/Retail_Events.xlsx --crosswalk reports/store_crosswalk.csv --out runs/stage-xlsx
python3 src/stage.py legacy/events.csv --crosswalk reports/store_crosswalk.csv --out runs/stage-csv
```

Both runs should stage 1,660 events with zero quarantined rows. The CSV omits the Excel-only allocation helper. A matching record still has `target_provenance = unverified_snapshot`. The source alone cannot prove when a goal was committed.

| Output | What to inspect |
|---|---|
| `profile.json` | SHA-256, tab inventory, detected header, mapped columns, absent fields, unknown headers and issue counts. |
| `staged.jsonl` | One review candidate per line with source hash, sheet, source row, raw mapped values and typed values. The keys follow the mapping. |
| `quarantine.jsonl` | Rows with missing identifiers or lifecycle, duplicate keys, conflicting dates, unexpected amounts, unresolved stores or other issues. All duplicate ID occurrences are retained. |

Money in typed `values` uses cents even where the key is `goal` or `revenue`. Raw values retain the original unit. Rates are fractions. The allocation helper retains its decimal dollar string for comparison. JSONL is a staging format. Keep free text literal if later exporting to Excel. Never evaluate notes as formulas.

## Configure a source version

1. Keep the approved original read-only and stage in a separate restricted directory. Copy `config/mapping.json` to a versioned name. Set `sheet` and `sheet_aliases`. Use a one-based `header_row` or `"auto"` for a unique best match among the first 40 rows. CSV uses `csv_header_row` and optional `delimiter`. If headers are merged or span rows, make a documented staging extract with one header row and preserve the source row crosswalk.
2. Keep the canonical `key` values. Change each field's `header`, `aliases`, `required` and `type` as needed. Matching ignores case and repeated whitespace. Canonical keys also match. Ambiguous aliases, duplicate mapped columns and missing required headers stop the batch. Field `target` documents the proposed destination. The staging script never executes it as SQL.
3. Set `date_formats` in precedence order and choose one unambiguous convention. Configure `currency`, `thousands`, `decimal`, `missing_tokens` and `status_map`. Typed Excel dates are preserved. Numeric dates without a date style, timestamps with time in a date-only field, invalid grouping and fractional cents go to review. If “Actual retailer” is a name, change its type to text and map the destination to a retailer identifier before promotion.
4. Supply an approved crosswalk with columns `market,account,location,store_id` or configure `identity_fields`. The [synthetic crosswalk](../reports/store_crosswalk.csv) shows the format. Do not use it for actual data. Resolve staff identities separately against an authorized directory extract and validate assignment dates. A name alone does not grant access.
5. If a source lacks event IDs, create a durable reviewed source-to-event crosswalk. A location and date can identify several events. Never merge solely on that pair. If status is missing, obtain evidence of completion or cancellation. Neither blank revenue nor the passage of time proves cancellation. Rows stay in quarantine until these decisions are represented in the extract.

```sh
python3 src/stage.py approved.xlsx --mapping config/source-v1.json --crosswalk approved-stores.csv --out runs/source-v1
```

Exit 0 means no row exceptions. Exit 2 indicates review rows or a command-line error. A failed structural check stops the run. Use a new output directory each time. Never interpret a prior profile as the result of a failed batch.

## Reconcile before promotion

- Only the planner supplies transaction rows. Use Fall Recap and Weekly Results as independent source controls. Inventory the supplied formulas, filters, hidden rows and external links with the owner. The reader includes hidden transaction rows. It reads cached results and has no Excel calculation engine. Recalculate a trusted working copy in Excel and document the revision when caches are missing or stale.
- Balance nonblank source rows to staged plus quarantined rows. Check duplicate source keys, unresolved store or manager matches, start and end dates, sales units, conflicting repeated weekly sales, reported zeros and missing results. Investigate each unknown header and unexpected calculation.
- Run the proposed rollups independently on the approved population after resolving mappings. Compare counts, effective goals, submitted revenue and filed-result coverage at event, store and week level. Reconcile fall boundaries using start dates. Require exact counts and cent-level totals, with any policy exceptions documented.
- Record the file hash, mapping revision, source row, reviewer and approved resolution for each promotion. Use the durable event key and source version to make retries idempotent. Keep unverified target snapshots in staging or a separate imported history table. Obtain dated evidence for originals and approvals. If it does not exist, label the historical baseline unknown and begin verified commitments prospectively.

The tool deliberately stops at staging. Moving real rows into the proposed model requires approved identity, status, history, access and metric decisions. No live source was available to validate those decisions.
