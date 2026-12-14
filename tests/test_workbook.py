"""Read-only workbook checks. Every event, location and week is compared by business key."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from collections import Counter
import openpyxl
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common import ROOT, read_json, read_csv
from stage import stage

OUT=Path(os.environ.get('EVENT_BUNDLE',ROOT))

@unittest.skipIf(os.environ.get('DATA_ONLY')=='1','Explicit CSV-only run')
class Workbook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.file=OUT/'legacy/Retail_Events.xlsx'
        cls.data=openpyxl.load_workbook(cls.file,data_only=True)
        cls.formulas=openpyxl.load_workbook(cls.file,data_only=False)
        cls.planner,cls.fall,cls.weekly=cls.data.worksheets
        cls.mapping=read_json(ROOT/'config/mapping.json')
        cls.events=read_csv(OUT/'legacy/events.csv')
        cls.summary=read_json(OUT/'reports/summary.json')
        cls.stores=read_csv(OUT/'reports/fall_by_store.csv')
        cls.weeks=read_csv(OUT/'reports/weekly.csv')
    @classmethod
    def tearDownClass(cls):
        cls.formulas.close()
        cls.data.close()
    def metric(self,value,expected,key):
        if expected in ('',None):
            self.assertEqual(value,'n.a.',key)
        elif key.endswith('_cents'):
            self.assertEqual(round(value*100),int(expected),key)
        elif key in ('share','weighted','mean_attainment','fall_fraction'):
            self.assertAlmostEqual(value,float(expected),places=10,msg=key)
        elif key in ('week_start','week_end'):
            self.assertEqual(value.date().isoformat(),expected)
        else:
            self.assertEqual(value,int(expected),key)
    def test_workbook_structure_and_formulas(self):
        self.assertEqual(self.data.sheetnames,['Event Planner and Tracker','Fall Recap','Weekly Results'])
        for s,pane,area in zip(self.formulas.worksheets,['E9','D11','C11'],
                             [f'B8:AD{8+len(self.events)}',f'B10:M{10+len(self.stores)}',f'B10:M{10+len(self.weeks)}']):
            self.assertEqual(s.freeze_panes,pane)
            self.assertEqual(next(iter(s.tables.values())).autoFilter.ref,area)
            self.assertGreater(len(s.conditional_formatting),0)
            for row in s:
                for cell in row:
                    cached=self.data[s.title][cell.coordinate]
                    self.assertNotEqual(cached.data_type,'e',cell.coordinate)
                    if cell.data_type=='f':
                        self.assertIsNotNone(cached.value,cell.coordinate)
                        self.assertNotIn('#REF!',cell.value)
        dv=self.planner.data_validations.dataValidation
        self.assertGreaterEqual(sum(v.type=='list' for v in dv),8)
        for v in dv:
            self.assertTrue(v.showErrorMessage)
            if v.type=='list':
                options=v.formula1.strip('"').split(',')
                self.assertLessEqual(len(v.formula1),257)
                for row in self.planner[str(v.sqref)]:
                    self.assertIn(row[0].value,options)
        for sheet,first,cols in zip(self.formulas.worksheets,[9,11,11],
                                   [('J','W','AA','AB','AC','AD'),'EFGHIJKLM','CDEFGHIJKLM']):
            for col in cols:
                for i in range(first,sheet.max_row+1):
                    self.assertEqual(sheet[f'{col}{i}'].data_type,'f')
    def test_each_event(self):
        keys=self.mapping['fields']
        self.assertEqual([c.value for c in self.planner[8][1:]],[f['header'] for f in keys])
        n=Counter((r['store_id'],r['week_start']) for r in self.events if r['result']=='Filed' and r['in_fall']=='Yes')
        self.assertEqual(self.planner.max_row,len(self.events)+8)
        for raw,row in zip(self.events,self.planner.iter_rows(min_row=9,min_col=2,values_only=True)):
            for f,v in zip(keys,row):
                k=f['key']
                if k=='sales_share':
                    expected=0
                    if raw['result']=='Filed' and raw['in_fall']=='Yes':
                        expected=float(raw['weekly_sales'])/n[raw['store_id'],raw['week_start']]
                    self.assertAlmostEqual(v,expected,places=7)
                elif not raw[k]:
                    self.assertEqual(v,'n.a.' if k=='pct_goal' else None,k)
                elif f['type']=='date':
                    self.assertEqual(v.date().isoformat(),raw[k])
                elif f['type']=='text':
                    self.assertEqual(v,raw[k],k)
                else:
                    self.assertAlmostEqual(v,float(raw[k]),places=9,msg=k)
        self.assertEqual(self.planner['G5'].value,self.summary['year']['missing'])
    def test_all_store_aggregates(self):
        keys='completed share filed store_week_sales_cents goal_cents revenue_cents mean_attainment matched_goal_cents weighted'.split()
        for raw,row in zip(self.stores,self.fall.iter_rows(min_row=11,min_col=2,values_only=True)):
            self.assertEqual(row[:3],(raw['store_id'],raw['location'],raw['market']))
            for k,v in zip(keys,row[3:]):
                self.metric(v,raw[k],k)
        for k,c in zip(keys,self.fall[8][4:]):
            self.metric(c.value,1 if k=='share' else self.summary['fall'][k],k)
        self.metric(self.fall['G5'].value,self.summary['fall_fraction'],'fall_fraction')
    def test_all_week_aggregates(self):
        keys=('week_start week_end completed filed missing goal_cents revenue_cents matched_goal_cents weighted '
              'fall_completed fall_goal_cents fall_revenue_cents').split()
        for raw,row in zip(self.weeks,self.weekly.iter_rows(min_row=11,min_col=2,values_only=True)):
            for k,v in zip(keys,row):
                self.metric(v,raw[k],k)
        for k,c in zip(keys[2:],self.weekly[8][3:]):
            period='fall' if k.startswith('fall_') else 'year'
            self.metric(c.value,self.summary[period][k.removeprefix('fall_')],k)
        for a in ['D5','F5','H5']:
            self.assertEqual(self.weekly[a].value,0)
    def test_staging_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            profile=stage(self.file,self.mapping,Path(d),OUT/'reports/store_crosswalk.csv')
            self.assertEqual(profile['staged'],len(self.events))
            self.assertEqual(profile['quarantined'],0)
            self.assertEqual(profile['absent_fields'],[])
