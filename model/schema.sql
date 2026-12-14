-- Executable relational prototype. SQLite 3.37+. All monetary columns are integer USD cents.
PRAGMA foreign_keys=ON;
PRAGMA recursive_triggers=ON;

CREATE TABLE markets (
 market_id TEXT PRIMARY KEY, market_name TEXT NOT NULL UNIQUE
) STRICT;
CREATE TABLE accounts (
 account_id TEXT PRIMARY KEY, account_name TEXT NOT NULL UNIQUE
) STRICT;
CREATE TABLE users (
 user_id TEXT PRIMARY KEY, display_name TEXT NOT NULL UNIQUE,
 role TEXT NOT NULL CHECK(role IN ('Manager','Approver','Analyst','Coordinator','Auditor'))
) STRICT;
CREATE TABLE stores (
 store_id TEXT PRIMARY KEY, location_name TEXT NOT NULL UNIQUE,
 market_id TEXT NOT NULL REFERENCES markets, account_id TEXT NOT NULL REFERENCES accounts,
 tier TEXT NOT NULL CHECK(tier IN ('Flagship','Core','Boutique'))
) STRICT;
CREATE TABLE assignments (
 store_id TEXT NOT NULL REFERENCES stores, valid_from TEXT NOT NULL CHECK(date(valid_from,'+0 days') IS valid_from AND length(valid_from)=10),
 valid_to TEXT CHECK(date(valid_to,'+0 days') IS valid_to AND length(valid_to)=10), manager_id TEXT NOT NULL REFERENCES users,
 PRIMARY KEY(store_id,valid_from), CHECK(valid_to IS NULL OR valid_to>valid_from)
) STRICT;
CREATE INDEX ix_scope ON assignments(manager_id,valid_from,valid_to);
CREATE TRIGGER assignment_scope BEFORE INSERT ON assignments BEGIN
 SELECT CASE WHEN (SELECT role FROM users WHERE user_id=NEW.manager_id)<>'Manager'
 THEN RAISE(ABORT,'manager role required') END;
 SELECT CASE WHEN EXISTS(SELECT 1 FROM assignments a WHERE a.store_id=NEW.store_id
 AND a.valid_from<COALESCE(NEW.valid_to,'9999-12-31') AND NEW.valid_from<COALESCE(a.valid_to,'9999-12-31'))
 THEN RAISE(ABORT,'overlapping assignments') END;
END;
CREATE TABLE events (
 event_id TEXT PRIMARY KEY, store_id TEXT NOT NULL REFERENCES stores,
 start_date TEXT NOT NULL CHECK(date(start_date,'+0 days') IS start_date AND length(start_date)=10),
 end_date TEXT NOT NULL CHECK(date(end_date,'+0 days') IS end_date AND length(end_date)=10), status TEXT NOT NULL CHECK(status IN ('Planned','Completed','Cancelled')),
 cohost_id TEXT REFERENCES users, event_type TEXT NOT NULL, pop_up INTEGER NOT NULL CHECK(pop_up IN (0,1)),
 occasion TEXT NOT NULL CHECK(occasion IN ('New','Anniversary','Returning')),
 campaign TEXT NOT NULL, evite_status TEXT NOT NULL, projected_budget_cents INTEGER NOT NULL CHECK(projected_budget_cents>=0),
 notes TEXT, CHECK(end_date>=start_date)
) STRICT;
CREATE INDEX ix_event_store_date ON events(store_id,start_date);
CREATE TRIGGER event_owner BEFORE INSERT ON events BEGIN
 SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM assignments a WHERE a.store_id=NEW.store_id
 AND a.valid_from<=NEW.start_date AND (a.valid_to IS NULL OR a.valid_to>NEW.start_date)
 AND (NEW.cohost_id IS NULL OR NEW.cohost_id<>a.manager_id)) THEN RAISE(ABORT,'missing owner or self cohost') END;
 SELECT CASE WHEN (SELECT role FROM users WHERE user_id=NEW.cohost_id)<>'Manager'
 THEN RAISE(ABORT,'cohost role') END;
END;

-- Version one is the commitment. Only approved revisions qualify for a new version.
CREATE TABLE target_commitments (
 event_id TEXT NOT NULL REFERENCES events, version INTEGER NOT NULL CHECK(version>0),
 amount_cents INTEGER NOT NULL CHECK(amount_cents>0),
 requested_by TEXT NOT NULL REFERENCES users, requested_at TEXT NOT NULL CHECK(strftime('%Y-%m-%dT%H:%M:%SZ',requested_at,'+0 seconds') IS requested_at AND length(requested_at)=20),
 approved_by TEXT REFERENCES users, committed_at TEXT NOT NULL CHECK(strftime('%Y-%m-%dT%H:%M:%SZ',committed_at,'+0 seconds') IS committed_at AND length(committed_at)=20), reason TEXT NOT NULL CHECK(length(trim(reason))>0),
 PRIMARY KEY(event_id,version), CHECK(requested_at<=committed_at),
 CHECK((version=1 AND approved_by IS NULL AND requested_at=committed_at) OR
       (version>1 AND approved_by IS NOT NULL AND approved_by<>requested_by))
) STRICT;
CREATE TRIGGER commitment_policy BEFORE INSERT ON target_commitments BEGIN
 SELECT CASE WHEN NEW.version<>1+COALESCE((SELECT MAX(version) FROM target_commitments WHERE event_id=NEW.event_id),0)
 THEN RAISE(ABORT,'stale or skipped version') END;
 SELECT CASE WHEN NEW.committed_at>=(SELECT start_date||'T00:00:00Z' FROM events WHERE event_id=NEW.event_id)
 THEN RAISE(ABORT,'target locked') END;
 SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM events e JOIN assignments a USING(store_id)
 WHERE e.event_id=NEW.event_id AND a.manager_id=NEW.requested_by AND a.valid_from<=substr(NEW.requested_at,1,10)
 AND (a.valid_to IS NULL OR a.valid_to>substr(NEW.requested_at,1,10))) THEN RAISE(ABORT,'out of scope') END;
 SELECT CASE WHEN NEW.version>1 AND (SELECT role FROM users WHERE user_id=NEW.approved_by)<>'Approver'
 THEN RAISE(ABORT,'approver role required') END;
 SELECT CASE WHEN EXISTS(SELECT 1 FROM target_commitments WHERE event_id=NEW.event_id AND committed_at>=NEW.requested_at)
 THEN RAISE(ABORT,'stale request') END;
END;

CREATE TABLE revenue_submissions (
 event_id TEXT NOT NULL REFERENCES events, revision INTEGER NOT NULL CHECK(revision>0),
 submitted_at TEXT NOT NULL CHECK(strftime('%Y-%m-%dT%H:%M:%SZ',submitted_at,'+0 seconds') IS submitted_at AND length(submitted_at)=20), submitted_by TEXT NOT NULL REFERENCES users,
 revenue_cents INTEGER NOT NULL CHECK(revenue_cents>=0), actual_budget_cents INTEGER NOT NULL CHECK(actual_budget_cents>=0),
 retailer_cents INTEGER NOT NULL CHECK(retailer_cents BETWEEN 0 AND actual_budget_cents),
 reason TEXT NOT NULL, PRIMARY KEY(event_id,revision)
) STRICT;
CREATE TRIGGER revenue_policy BEFORE INSERT ON revenue_submissions BEGIN
 SELECT CASE WHEN NEW.revision<>1+COALESCE((SELECT MAX(revision) FROM revenue_submissions WHERE event_id=NEW.event_id),0)
 OR EXISTS(SELECT 1 FROM revenue_submissions WHERE event_id=NEW.event_id AND submitted_at>=NEW.submitted_at)
 THEN RAISE(ABORT,'stale result') END;
 SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM events e JOIN assignments a USING(store_id)
 WHERE e.event_id=NEW.event_id AND e.status='Completed' AND e.end_date<=substr(NEW.submitted_at,1,10)
 AND a.manager_id=NEW.submitted_by AND a.valid_from<=substr(NEW.submitted_at,1,10)
 AND (a.valid_to IS NULL OR a.valid_to>substr(NEW.submitted_at,1,10))) THEN RAISE(ABORT,'ineligible result') END;
END;
CREATE TABLE store_week_sales (
 store_id TEXT NOT NULL REFERENCES stores, week_start TEXT NOT NULL CHECK(date(week_start,'+0 days') IS week_start AND length(week_start)=10),
 sales_cents INTEGER NOT NULL CHECK(sales_cents>=0), PRIMARY KEY(store_id,week_start),
 CHECK(strftime('%w',week_start)='1')
) STRICT;
CREATE TABLE audit_history (
 audit_id TEXT PRIMARY KEY, event_id TEXT NOT NULL REFERENCES events,
 occurred_at TEXT NOT NULL CHECK(strftime('%Y-%m-%dT%H:%M:%SZ',occurred_at,'+0 seconds') IS occurred_at AND length(occurred_at)=20), actor_id TEXT NOT NULL REFERENCES users, action TEXT NOT NULL,
 field_name TEXT NOT NULL, old_value TEXT, proposed_value TEXT,
 decision TEXT NOT NULL CHECK(decision IN ('Allowed','Denied')), reason TEXT NOT NULL,
 record_version INTEGER
) STRICT;
CREATE INDEX ix_audit_time ON audit_history(event_id,occurred_at);

CREATE VIEW event_facts AS
 SELECT e.*, a.manager_id, s.location_name, m.market_name, b.account_name,
 date(start_date,'-'||((CAST(strftime('%w',start_date) AS INTEGER)+6)%7)||' days') AS week_start,
 t.amount_cents AS original_cents, v.amount_cents AS goal_cents, v.version AS target_version,
 r.revenue_cents,r.revision AS result_revision,r.actual_budget_cents,r.retailer_cents,r.submitted_at
 FROM events e JOIN stores s USING(store_id) JOIN markets m USING(market_id) JOIN accounts b USING(account_id)
 JOIN assignments a ON a.store_id=e.store_id AND a.valid_from<=start_date AND (a.valid_to IS NULL OR a.valid_to>start_date)
 LEFT JOIN target_commitments t ON t.event_id=e.event_id AND t.version=1
 LEFT JOIN target_commitments v ON v.event_id=e.event_id AND v.version=(SELECT MAX(version) FROM target_commitments WHERE event_id=e.event_id)
 LEFT JOIN revenue_submissions r ON r.event_id=e.event_id AND r.revision=(SELECT MAX(revision) FROM revenue_submissions WHERE event_id=e.event_id);

-- Snapshots are rebuilt from source. The fixture's assignment and event keys stay fixed.
CREATE TRIGGER events_lock BEFORE UPDATE OF event_id,store_id,start_date,end_date ON events
 BEGIN SELECT RAISE(ABORT,'event identity and dates locked'); END;
CREATE TRIGGER target_commitments_update BEFORE UPDATE ON target_commitments
 BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER target_commitments_delete BEFORE DELETE ON target_commitments
 BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER revenue_submissions_update BEFORE UPDATE ON revenue_submissions
 BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER revenue_submissions_delete BEFORE DELETE ON revenue_submissions
 BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER audit_history_update BEFORE UPDATE ON audit_history
 BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER audit_history_delete BEFORE DELETE ON audit_history
 BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER assignments_update BEFORE UPDATE ON assignments
 BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER assignments_delete BEFORE DELETE ON assignments
 BEGIN SELECT RAISE(ABORT,'append only'); END;
