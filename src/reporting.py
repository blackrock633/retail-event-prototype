"""Independent oracle. Reads raw CSV versions only, with integer sums and no workbook or SQL views."""
from collections import Counter,defaultdict
from datetime import date,timedelta
from statistics import fmean
from common import ROOT, read_csv, write_csv, read_json, save_json, weeks

def reports(out):
    def load(name):
        return read_csv(out/f'data/{name}.csv')
    c=read_json(out/'data/run.json')
    dst=out/'reports'
    stores=load('stores')
    markets={r['market_id']:r['market_name'] for r in load('markets')}
    goals=defaultdict(dict)
    for t in load('target_commitments'):
        goals[t['event_id']][int(t['version'])]=int(t['amount_cents'])
    results={}
    delays=[]
    for sub in sorted(load('revenue_submissions'),key=lambda r:int(r['revision'])):
        results[sub['event_id']]=sub
    sales={(x['store_id'],x['week_start']):int(x['sales_cents']) for x in load('store_week_sales')}
    events=load('events')
    finished=[]
    for e in events:
        eid=e['event_id']
        if e['status']!='Completed':
            continue
        g=goals[eid]
        start=date.fromisoformat(e['start_date'])
        week=str(start-timedelta(days=start.isoweekday()-1))
        r=results.get(eid)
        if r and (date.fromisoformat(r['submitted_at'][:10])-date.fromisoformat(e['end_date'])).days>c['late_after_days']:
            delays.append(eid)
        finished.append(dict(event_id=eid,store_id=e['store_id'],week=week,
            fall=c['fall_start']<=e['start_date']<=c['fall_end'],original=g[1],goal=g[max(g)],
            actual=int(r['revenue_cents']) if r else None))
    def metrics(group):
        filed=[e for e in group if e['actual'] is not None]
        total=sum(e['actual'] for e in filed)
        matched=sum(e['goal'] for e in filed)
        keys={(e['store_id'],e['week']) for e in filed}
        return dict(completed=len(group),filed=len(filed),missing=len(group)-len(filed),
            original_cents=sum(e['original'] for e in group),goal_cents=sum(e['goal'] for e in group),
            revenue_cents=total,matched_goal_cents=matched,weighted=total/matched if matched else None,
            mean_attainment=fmean(e['actual']/e['goal'] for e in filed) if filed else None,
            store_week_sales_cents=sum(sales[k] for k in keys))
    fall=[e for e in finished if e['fall']]
    weekly=[]
    for week in weeks(c['year']):
        group=[e for e in finished if e['week']==str(week)]
        fg=metrics([e for e in group if e['fall']])
        weekly.append(dict(week_start=str(week),week_end=str(week+timedelta(days=6)),**metrics(group),
                           **{'fall_'+k:fg[k] for k in ['completed','goal_cents','revenue_cents']}))
    by_store=[]
    for s in stores:
        group=[e for e in fall if e['store_id']==s['store_id']]
        by_store.append(dict(store_id=s['store_id'],location=s['location_name'],market=markets[s['market_id']],
                             share=len(group)/len(fall) if fall else None,**metrics(group)))
    for group,rows in [(finished,weekly),(fall,by_store)]:
        for k in ['completed','filed','missing','original_cents','goal_cents','revenue_cents','matched_goal_cents','store_week_sales_cents']:
            if sum(r[k] for r in rows)!=metrics(group)[k]:
                raise ValueError('Reconciliation failed for '+k)
    for k in ['completed','goal_cents','revenue_cents']:
        if sum(r['fall_'+k] for r in weekly)!=metrics(fall)[k]:
            raise ValueError('Fall crossover failed for '+k)
    write_csv(dst/'weekly.csv',weekly)
    write_csv(dst/'fall_by_store.csv',by_store)
    summary=dict(seed=c['seed'],as_of=c['as_of'],stores=len(stores),users=len(load('users')),
        managers=sum(u['role']=='Manager' for u in load('users')),events=len(events),status=Counter(x['status'] for x in events),
        cohosted=sum(bool(x['cohost_id']) for x in events),multi_day=sum(x['end_date']>x['start_date'] for x in events),
        transfers=sum(bool(x['valid_to']) for x in load('assignments')),
        exceeded=sum(x['actual'] is not None and x['actual']>x['goal'] for x in finished),
        missed=sum(x['actual'] is not None and x['actual']<x['goal'] for x in finished),
        met_exactly=sum(x['actual']==x['goal'] for x in finished),
        amendments=sum(len(v)-1 for v in goals.values()),corrections=len(load('revenue_submissions'))-len(results),
        denied=Counter(x['reason'] for x in load('audit_history') if x['decision']=='Denied'),
        late_latest=len(delays),year=metrics(finished),fall=metrics(fall),fall_fraction=len(fall)/len(finished))
    save_json(dst/'summary.json',summary)

if __name__=='__main__':
    reports(ROOT)
