import csv
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from decimal import Decimal
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common import ROOT, read_json, read_csv, connect
from generate import build
from policy import edit, can_access, owner, submit, commit
from stage import stage, typed

OUT=Path(os.environ.get('EVENT_BUNDLE',ROOT))
cfg=read_json(OUT/'data/run.json')
sc=read_json(OUT/'reports/scenarios.json')
totals=read_json(OUT/'reports/summary.json')

class Model(unittest.TestCase):
    def setUp(self):
        original=connect(OUT/'data/prototype.sqlite')
        self.db=connect(':memory:')
        original.backup(self.db)
        original.close()
        self.addCleanup(self.db.close)
    def fact(self,key):
        return dict(self.db.execute("SELECT * FROM event_facts WHERE event_id=?",(sc[key],)).fetchone())
    def first(self,q,*args):
        return self.db.execute(q,args).fetchone()[0]

    def test_schema_and_dimension_counts(self):
        self.assertEqual(self.first('PRAGMA integrity_check'),'ok')
        self.assertEqual(list(self.db.execute('PRAGMA foreign_key_check')),[])
        self.assertEqual(self.first('SELECT count(*) FROM users'),40)
        self.assertEqual(self.first("SELECT count(*) FROM users WHERE role='Manager'"),25)
        self.assertEqual(self.first("SELECT count(*) FROM stores"),25*cfg['stores_per_manager'])
        self.assertEqual(self.first("SELECT min(n) FROM (SELECT count(*) n FROM events GROUP BY store_id)")>=4,True)
        self.assertEqual(self.first('SELECT count(*) FROM event_facts'),self.first('SELECT count(*) FROM events'))
        self.assertEqual(self.first("SELECT count(*) FROM event_facts WHERE original_cents IS NULL OR goal_cents<=0"),0)
        self.assertEqual(self.first("SELECT count(*) FROM event_facts WHERE manager_id=cohost_id"),0)
        self.assertEqual(self.first("SELECT count(*) FROM event_facts WHERE status<>'Completed' AND revenue_cents IS NOT NULL"),0)
        self.assertEqual(self.first("SELECT count(*) FROM events WHERE status='Completed' AND end_date>?",cfg['as_of']),0)
        self.assertEqual(self.first("SELECT count(*) FROM events WHERE status='Planned' AND start_date<=?",cfg['as_of']),0)
        self.assertEqual(self.first("SELECT count(*) FROM audit_history WHERE substr(occurred_at,1,10)>?",cfg['as_of']),0)

    def test_sql_csv_and_reports_agree(self):
        for (name,) in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'"):
            expected=[{k:'' if v is None else str(v) for k,v in dict(r).items()} for r in self.db.execute(f'SELECT * FROM {name} ORDER BY rowid')]
            self.assertEqual(read_csv(OUT/f'data/{name}.csv'),expected)
        for period,extra,args in [('year','',()),('fall',' AND start_date BETWEEN ? AND ?',(cfg['fall_start'],cfg['fall_end']))]:
            sql="""SELECT COUNT(*) completed,COUNT(revenue_cents) filed,
               SUM(original_cents) original_cents,SUM(goal_cents) goal_cents,SUM(revenue_cents) revenue_cents,
               SUM(CASE WHEN revenue_cents IS NOT NULL THEN goal_cents END) matched_goal_cents,
               AVG(1.0*revenue_cents/goal_cents) mean_attainment
               FROM event_facts WHERE status='Completed'"""+extra
            for k,v in dict(self.db.execute(sql,args).fetchone()).items():
                self.assertAlmostEqual(totals[period][k],v,places=10)
        exported={r['event_id']:r for r in read_csv(OUT/'legacy/events.csv')}
        for r in self.db.execute('SELECT * FROM event_facts'):
            x=exported[r['event_id']]
            self.assertEqual((r['store_id'],r['status'],r['week_start']),(x['store_id'],x['status'],x['week_start']))
            self.assertEqual(int(Decimal(x['goal'])*100),r['goal_cents'])
            self.assertEqual(int(Decimal(x['revenue'])*100) if x['revenue'] else None,r['revenue_cents'])

    def test_review_benchmarks_and_denials(self):
        review={r['event_id']:r for r in read_csv(OUT/'reports/target_review.csv')}
        self.assertEqual(len(review),totals['events'])
        self.assertEqual(sum(int(r['approved_amendments']) for r in review.values()),totals['amendments'])
        self.assertEqual(sum(int(r['denied_amendments']) for r in review.values()),1)
        attempt=review[sc['retroactive attempt']]
        self.assertEqual(attempt['denied_amendments'],'1')
        self.assertEqual(attempt['original_cents'],attempt['effective_cents'])
        amended=review[sc['authorized decrease']]
        self.assertGreater(float(amended['pct_effective']),float(amended['pct_original']))
        self.assertFalse(review[sc['missing']]['pct_effective'])

    def test_amendment_approval_and_immutability(self):
        for k in ('authorized decrease','authorized increase'):
            f=self.fact(k)
            self.assertEqual(f['target_version'],2)
            self.assertEqual(f['goal_cents']>f['original_cents'],k.endswith('increase'))
        self.assertEqual(self.first("""SELECT COUNT(*) FROM target_commitments t JOIN events e USING(event_id)
          LEFT JOIN users u ON u.user_id=t.approved_by WHERE substr(t.committed_at,1,10)>=e.start_date
          OR (t.version>1 AND (u.role<>'Approver' OR requested_by=approved_by))"""),0)
        for q in ["UPDATE target_commitments SET amount_cents=5","DELETE FROM target_commitments",
                  "UPDATE revenue_submissions SET revenue_cents=0","DELETE FROM audit_history",
                  "UPDATE events SET start_date='2099-01-01'","UPDATE assignments SET manager_id='U01'"]:
            with self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(q)
        self.assertEqual(self.first("""SELECT count(*) FROM target_commitments t LEFT JOIN audit_history a
          ON t.event_id=a.event_id AND t.version=a.record_version AND a.action IN ('Commit','Amend')
          AND a.decision='Allowed' AND CAST(a.proposed_value AS INT)=t.amount_cents WHERE a.event_id IS NULL"""),0)

    def test_replayed_unapproved_and_late_requests(self):
        f=self.fact('retroactive attempt')
        event=f['event_id']
        self.assertEqual(f['original_cents'],f['goal_cents'])
        self.assertEqual(self.first("SELECT reason FROM audit_history WHERE decision='Denied' AND event_id=?",event),'target locked')
        start=date.fromisoformat(f['start_date'])
        def at(n):
            return str(start+timedelta(days=n))+'T00:00:00Z'
        who=owner(self.db,f['store_id'],at(-3)[:10])
        def try_change(approver,amount=123400,expected=1,decision=-2,actor=who):
            return commit(self.db,event,actor,at(-3),amount,'More seats',expected,approver,at(decision))
        for approver in (None,who,'U40','U02'):
            self.assertFalse(try_change(approver))
        self.assertFalse(try_change('U26',0))
        self.assertFalse(try_change('U26',decision=0))
        self.assertFalse(try_change('U26',decision=2))
        self.assertFalse(try_change('U26',actor='U24'))
        self.assertEqual(self.fact('retroactive attempt')['goal_cents'],f['goal_cents'])
        self.assertTrue(try_change('U26'))
        self.assertFalse(try_change('U26'))
        self.assertEqual(self.fact('retroactive attempt')['goal_cents'],123400)
        self.assertEqual(self.fact('retroactive attempt')['original_cents'],f['goal_cents'])

    def test_invalid_date_and_offsets_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO assignments VALUES ('S001','2025-02-30','2025-03-01','U02')")
        r=self.fact("authorized decrease")
        t=str(date.fromisoformat(r['start_date'])-timedelta(days=1))+"T23:30:00-04:00"
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO target_commitments VALUES (?,?,?,?,?,?,?,?)",
                (r['event_id'],3,150000,r['manager_id'],t,'U26',t,'offset input'))

    def test_scope_reassignment_and_cohost(self):
        prior=self.fact('before transfer')
        later=self.fact('after transfer')
        self.assertEqual(prior['store_id'],later['store_id'])
        self.assertNotEqual(prior['manager_id'],later['manager_id'])
        cut=date.fromisoformat(cfg['transfer_date'])
        for d,who in [(cut-timedelta(days=1),prior['manager_id']),(cut,later['manager_id'])]:
            self.assertEqual([u for u in ['U%02d'%i for i in range(1,41)] if can_access(self.db,u,prior['store_id'],d,True)],[who])
        self.assertFalse(can_access(self.db,'unknown','S001',cut))
        self.assertTrue(can_access(self.db,'U40','S001',cut))
        co=self.fact('cohost')
        self.assertTrue(co['cohost_id'])
        self.assertFalse(can_access(self.db,co['cohost_id'],co['store_id'],co['start_date']))
        with self.assertRaisesRegex(sqlite3.IntegrityError,'overlap'):
            self.db.execute("INSERT INTO assignments VALUES('S001',?,NULL,'U04')",(str(cut),))

    def test_wrong_row_and_field_cannot_change(self):
        f=self.fact('row mismatch')
        who=f['manager_id']
        event=f['event_id']
        now=f['start_date']+'T10:00:00Z'
        self.assertFalse(edit(self.db,who,now,sc['exact goal'],event,'notes','Wrong note'))
        self.assertFalse(edit(self.db,who,now,event,event,'status','Cancelled'))
        self.assertFalse(edit(self.db,'U24',now,event,event,'notes','Wrong actor'))
        self.assertEqual(self.fact('row mismatch'),f)
        self.assertTrue(edit(self.db,who,now,event,event,'notes','Correct note'))
        self.assertEqual(self.fact('row mismatch')['notes'],'Correct note')
        self.assertEqual(self.first("SELECT COUNT(*) FROM audit_history WHERE event_id=? AND decision='Denied'",event),5)

    def test_revenue_examples(self):
        for k in ('planned','cancelled','missing'):
            f=self.fact(k)
            self.assertIsNone(f['revenue_cents'])
            if k!='missing':
                self.assertFalse(submit(self.db,f['event_id'],f['manager_id'],f['end_date']+'T21:00:00Z',50,1,0,'test'))
        self.assertEqual(self.fact('zero')['revenue_cents'],0)
        self.assertEqual(self.fact('correction')['result_revision'],2)
        for k,op in [('missed',self.assertLess),('exceeded',self.assertGreater),('exact goal',self.assertEqual)]:
            f=self.fact(k)
            op(f['revenue_cents'],f['goal_cents'])
        f=self.fact('late')
        self.assertGreater(f['submitted_at'][:10],str(date.fromisoformat(f['end_date'])+timedelta(days=cfg['late_after_days'])))
        self.assertEqual(self.first("""SELECT count(*) FROM revenue_submissions r LEFT JOIN audit_history a
          ON r.event_id=a.event_id AND r.revision=a.record_version AND a.action='Submit'
          AND a.decision='Allowed' AND CAST(a.proposed_value AS INT)=r.revenue_cents WHERE a.event_id IS NULL"""),0)

    def test_boundary_and_deduplication(self):
        self.assertEqual(self.fact('cohost')['week_start'],self.fact('shared store week')['week_start'])
        self.assertEqual(self.fact('before fall')['end_date'],cfg['fall_start'])
        self.assertEqual(self.fact('fall end')['start_date'],cfg['fall_end'])
        self.assertEqual(date.fromisoformat(self.fact('cross week')['end_date']).weekday(),0)
        exact=self.first("""SELECT SUM(sales_cents) FROM store_week_sales w WHERE EXISTS
          (SELECT 1 FROM event_facts e WHERE e.store_id=w.store_id AND e.week_start=w.week_start
          AND e.revenue_cents IS NOT NULL AND e.start_date BETWEEN ? AND ?)""",cfg['fall_start'],cfg['fall_end'])
        self.assertEqual(exact,totals['fall']['store_week_sales_cents'])
        self.assertEqual(len(read_csv(OUT/'reports/weekly.csv')),len({str(date(cfg['year'],1,1)+timedelta(days=j)-
          timedelta(days=(date(cfg['year'],1,1)+timedelta(days=j)).weekday())) for j in range((date(cfg['year']+1,1,1)-date(cfg['year'],1,1)).days)}))

    def test_deterministic_rebuild_and_seed(self):
        with tempfile.TemporaryDirectory() as d:
            dst=Path(d)
            build(dst,cfg)
            for file in sorted(dst.rglob('*.csv')):
                self.assertEqual(file.read_bytes(),(OUT/file.relative_to(dst)).read_bytes(),file.name)
            self.assertEqual(read_json(dst/'reports/summary.json'),totals)
            build(dst,dict(cfg,seed=cfg['seed']+1))
            self.assertNotEqual((dst/'data/events.csv').read_bytes(),(OUT/'data/events.csv').read_bytes())

class ImportMapping(unittest.TestCase):
    def setUp(self):
        self.m=read_json(ROOT/'config/mapping.json')
        self.m['header_row']='auto'
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dst=Path(d.name)
        self.file=self.dst/'source.csv'
        self.columns=['Store','Date of event','Region','Retail account','RM','Goal','Event #','Store ID','Event status','Extra']
        self.line=['A','2026-01-01','M','Account A','RM A','$1,000.50','X1','01','Canceled','ignored']
    def run_rows(self,rows,lookup=None):
        with self.file.open('w',newline='') as f:
            w=csv.writer(f)
            w.writerows([['Title'],self.columns,*rows])
        return stage(self.file,self.m,self.dst,lookup)
    def test_header_aliases_and_types(self):
        profile=self.run_rows([self.line])
        self.assertEqual(profile['header_row'],2)
        self.assertEqual(profile['unmapped_headers'],['Extra'])
        r=json.loads((self.dst/'staged.jsonl').read_text())
        self.assertEqual(r['target_provenance'],'unverified_snapshot')
        self.assertEqual(r['values']['goal'],100050)
        self.assertEqual(r['values']['status'],'Cancelled')
        self.assertEqual(typed('23.5%','rate',self.m),.235)
        self.assertEqual(typed('1.234,56','usd',dict(self.m,decimal=',',thousands='.')),123456)
        with self.assertRaises(ValueError):
            typed('10,75','usd',self.m)
    def test_retailer_can_be_remapped_as_text(self):
        retailer=next(s for s in self.m['fields'] if s['key']=='retailer')
        retailer['type']='text'
        self.columns.append('Actual retailer')
        self.assertEqual(self.run_rows([self.line+['Fictional Partner']])['staged'],1)
    def test_duplicate_and_missing_rows(self):
        row=self.line.copy()
        row[5]='-55'
        row[1]='31/31/30'
        p=self.run_rows([row,self.line])
        self.assertEqual(p['quarantined'],2)
        self.assertEqual(p['errors']['duplicate event ID'],2)
        self.assertIn('nonpositive goal',p['errors'])
        self.assertIn('event_date invalid date',p['errors'])
        row[6]=''
        row[8]=''
        p=self.run_rows([row])
        self.assertIn('event key needed',p['errors'])
        self.assertIn('resolve lifecycle',p['errors'])
    def test_conflicting_headers(self):
        self.columns.append('Revenue target')
        with self.assertRaisesRegex(ValueError,'Duplicate mapped header'):
            self.run_rows([self.line])
        self.columns=self.columns[1:-1]
        with self.assertRaisesRegex(ValueError,'Missing source headers'):
            self.run_rows([self.line])
    def test_machine_csv_roundtrip(self):
        profile=stage(OUT/'legacy/events.csv',self.m,self.dst,OUT/'reports/store_crosswalk.csv')
        self.assertEqual(profile['staged'],totals['events'])
        self.assertEqual(profile['quarantined'],0)
    def test_ambiguous_crosswalk(self):
        x=self.dst/'crosswalk.csv'
        x.write_text("market,account,location,store_id\nM,Account A,A,01\nM,Account A,A,02\n")
        self.assertEqual(self.run_rows([self.line],x)['quarantined'],1)
        x.write_text("market,account,location,store_id\nM,Account A,A,01\n")
        self.assertEqual(self.run_rows([self.line],x)['staged'],1)
