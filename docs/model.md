# Proposed event data model

## Boundaries

[The Excel register](../legacy/Retail_Events.xlsx) is a flattened simulation. It shows a single goal, a single reported result and display names. A user can alter the file. The [executable reference schema](../model/schema.sql) and [seeded SQLite database](../data/prototype.sqlite) preserve distinct facts for application tests. The SQL dialect is SQLite. The prototype does not configure a tenant, authenticate users or protect a copied file from its owner.

## Relationships

```mermaid
erDiagram
    MARKETS ||--o{ STORES : groups
    ACCOUNTS ||--o{ STORES : operates
    STORES ||--|{ ASSIGNMENTS : has
    USERS ||--o{ ASSIGNMENTS : manages
    STORES ||--o{ EVENTS : hosts
    USERS o|--o{ EVENTS : cohosts
    EVENTS ||--|{ TARGET_COMMITMENTS : has
    USERS ||--o{ TARGET_COMMITMENTS : requests
    USERS o|--o{ TARGET_COMMITMENTS : approves
    EVENTS ||--o{ REVENUE_SUBMISSIONS : receives
    USERS ||--o{ REVENUE_SUBMISSIONS : files
    STORES ||--o{ STORE_WEEK_SALES : reports
    EVENTS ||--o{ AUDIT_HISTORY : concerns
    USERS ||--o{ AUDIT_HISTORY : acts
```

Each physical table is also exported to a like-named CSV. The SQL file specifies types, keys, checks, indexes and triggers. The following descriptions cover the proposed fields.

| Table and key | Grain and meaning |
|---|---|
| `markets(market_id)` | One territory. market_name is its synthetic display label. |
| `accounts(account_id)` | One retail partner. account_name is the label. |
| `users(user_id)` | One fictional identity with display_name and role. The fixture assigns one role per user. Map an authenticated principal to a durable staff ID. |
| `stores(store_id)` | One location with location_name, market_id, account_id and tier. Tier controls synthetic volume. Store names are unique in this fixture. Use a store master key in production. |
| `assignments(store_id, valid_from)` | One manager_id per non-overlapping period. valid_from is inclusive. valid_to is exclusive or empty for open-ended coverage. |
| `events(event_id)` | One occurrence at store_id between start_date and end_date. Holds status, optional cohost_id, event_type, pop_up (0 or 1), occasion, campaign, evite_status, projected_budget_cents and notes. The event-start assignment determines historical ownership. |
| `target_commitments(event_id, version)` | A committed amount_cents, requested_by, requested_at, approved_by, committed_at and reason. Version 1 has no separate approver. Each accepted amendment adds one higher version with approval. |
| `revenue_submissions(event_id, revision)` | A full result from submitted_by at submitted_at. revenue_cents, actual_budget_cents and retailer_cents describe the same revision. reason explains the closeout or correction. |
| `store_week_sales(store_id, week_start)` | One sales_cents figure for a store and Monday. This fixture covers store-weeks with a filed event. |
| `audit_history(audit_id)` | One event-related decision with event_id, occurred_at, actor_id, action, field_name, old_value, proposed_value, decision, reason and optional record_version. Values are text. Amount fields retain integer cents. Order by occurred_at and audit_id. |

### Record selection

The `event_facts` view joins stores, accounts and markets and resolves the manager at the event start. It takes version 1 as original, the highest accepted target version as effective, and the highest submission revision as reported. Missing submissions remain null. Never sum a raw join of all versions to all submissions. A correction replaces the reported amount for analysis, while both submissions survive.

The fixture is a snapshot. For historical reporting at a past instant, filter commitments by committed_at and submissions by submitted_at **before** selecting the latest eligible version. Reconstruct status and assignments as of the same instant. A snapshot alone cannot recover status transitions. Include a versioned status log in the application if historical snapshots are required.

### Control tests

| Operation | Expected rule | Evidence |
|---|---|---|
| Browse or edit a store | A manager must own the store at action time. A co-host receives no wider access. Other known roles have read access in the fixture. Unknown users fail the access check. | `can_access()`, `owner()` and transfer tests |
| Record a goal | A scoped manager commits once before the event lock. Each commitment is positive and versioned. | Commitment trigger and unique event/version key |
| Change a goal | Supply current version, a reason, an in-scope requester and a separate Approver. Decision must precede the UTC lock. Reject replay, stale version and self-approval. | `commit()`, target ledger and allowed or denied audit rows |
| Post actuals | Require a completed event, an assigned reporter at submission and an unbroken revision sequence. Zero sales are valid. Corrections retain earlier submissions. | `submit()` and revenue trigger |
| Edit notes | Match the selected and posted event. Apply the field allowlist. A generic patch cannot change goals, status, dates or spend. | `edit()` and wrong-row tests |
| Transfer a store | Change future access at the exclusive boundary. Keep the manager on historical events. | Paired assignment rows for each transfer |

The fixture preloads assignment intervals and freezes them. Its example edit method accepts notes only. It records goal and submission decisions and selected edit attempts. It does not implement a complete approval inbox, status workflow or universal database audit. Always use the policy functions inside a write transaction for these tests. Direct SQL reads have no row-level restrictions.

## Microsoft application proposal

Use Power Apps for scoped forms and select Dataverse or Azure SQL as the authoritative store after reviewing the tenant and operating requirements. Treat this section as a design proposal.

1. Resolve an Entra identity to a staff key on the server. Enforce the current assignment when reading, searching, exporting or writing. Check access again after transfers. Keep historical event attribution separate from current visibility. Decide whether transferred managers retain any history access.
2. Use native date columns for business dates and UTC timestamps for decisions. Convert the agreed store-local cutoff to UTC and retain the original lock instant. Preserve cents as integers or use fixed two-decimal currency with explicit exchange rules. Model account and territory changes as dated relationships if historical attribution is required.
3. Expose narrow commands for commitment, amendment request, approval, rejection, submission and correction. Resolve the actor, timestamp and permitted fields on the server. Compare the expected row version, recheck scope and cutoff at decision time and write the new version and audit entry in one transaction. Use a request ID for retries. Store rejected requests and denial evidence outside the rolled-back data change.
4. Restrict updates and deletes on history. Audit assignment, status, role and lock changes. Keep original and effective goals visible together in Power BI. Define separate access tests for service calls, exports and reports. Restrict the reporting identity to the approved projection.
5. Load only reconciled staging records. Keep historical goal snapshots of uncertain origin distinct from verified commitments. Resolve the unknown policy items in the [dictionary](dictionary.md) before treating any sample rule as approved.

For a first control review, filter [target_review.csv](../reports/target_review.csv) for a nonzero change_cents or denied_amendments. Join the event ID to the commitment ledger for accepted changes and to audit history for rejected actions.
