"""Create the normalized fixture, legacy export and reference reports from one seed."""
import argparse
from collections import defaultdict
from datetime import date
from pathlib import Path
import random
import shutil
import tempfile
from common import ROOT, DAY, read_json, save_json, write_csv, connect, monday, usd, ratio
from policy import commit, submit, edit, owner
from reporting import reports

def stamp(day,hour=12):
    return f"{day}T{hour:02}:00:00Z"

def require(ok):
    if not ok:
        raise ValueError("Fixture policy assertion failed")

def dimensions(db,c,rng):
    first="Ira Sela Quinn Kira Nola Julian Idris Lumi Rowan Ezra Niko Avery Kellan Rina Samira Remy Kai Ayla Lina Dorian Arin Selene Mira Eli Maren Liora Oren Asa Eden Nico Inez Luca Tavi Amara Hugo Evan Etta Mina Juno Lena".split()
    last="Alwick Bellorin Cairns Dalvern Eversen Farlow Glenmere Halden Inlow Jorrel Kelwick Lorren Merrow Norwyn Orlan Pember Quillan Roswell Sorell Tenley Upton Valehart Wrenly Xandell Yarrow Zellin Aldwyn Briar Carlow Dovell Ellison Fenwick Garnett Harlow Iver Jessop Kerrin Larkspur Montrose Nolen".split()
    rng.shuffle(last)
    roles=['Manager']*25+['Approver']*4+['Analyst']*4+['Coordinator']*5+['Auditor']*2
    for i,role in enumerate(roles):
        db.execute("INSERT INTO users VALUES(?,?,?)",(f"U{i+1:02}",first[i]+" "+last[i],role))
    for table in ['markets','accounts']:
        for i,name in enumerate(c[table]):
            db.execute(f"INSERT INTO {table} VALUES(?,?)",(table[0].upper()+str(i+1),name))
    prefixes="Aster Bellwether Cobalt Driftwood Evermere Fairwind Glassleaf Hazel Indigo Juniper Kingsmere Laurel Moonstone Northwind Opal Pennant Quince Rosewood Silverleaf Thornbury Umber Verdant Waverly Yew Zephyr Alderglen Bracken Clarion Daylily Eastmere".split()
    suffixes=["Arcade","Landing","Square","Gallery","Crossing","Gardens","Promenade","Commons","Court","Pavilion","Point","Walk","Park","Centre","Heights","Terrace","Row","Plaza","Village","Quay"]
    names=[a+" "+b for a in prefixes for b in suffixes]
    rng.shuffle(names)
    n=c["stores_per_manager"]*25
    if not 25<=n<=len(names) or not 1<=c["transfers"]<=min(25,n):
        raise ValueError("Use 1–24 stores per manager and 1–25 transfers")
    # Move the first store of each participating manager within its market when possible.
    for i in range(n):
        sid=f"S{i+1:03}"
        manager=i%25
        market=manager*len(c['markets'])//25
        db.execute("INSERT INTO stores VALUES (?,?,?,?,?)",
            (sid,names[i],f"M{market+1}",f"A{rng.randint(1,len(c['accounts']))}",
             rng.choices(['Core','Boutique','Flagship'],[60,27,13])[0]))
        cut=c["transfer_date"] if i<c['transfers'] else None
        db.execute("INSERT INTO assignments VALUES(?,?,?,?)",(sid,f"{c['year']-1}-01-01",cut,f"U{manager+1:02}"))
        if cut:
            new=manager+1 if manager%5!=4 else manager-4
            db.execute("INSERT INTO assignments VALUES(?,?,?,?)",(sid,cut,None,f"U{new+1:02}"))

def generate_events(db,c,rng):
    year=c["year"]
    asof,fs,fe,move=[date.fromisoformat(c[k]) for k in ('as_of','fall_start','fall_end','transfer_date')]
    jan=date(year,1,1)
    dec=date(year,12,31)
    if not all(0<=c[k]<=1 for k in ('cancel_probability','missing_probability','amendment_probability')):
        raise ValueError("Probabilities must lie between zero and one")
    if not 0<=c['late_after_days']<=21:
        raise ValueError("Use a late threshold from 0 to 21 days")
    if not jan+20*DAY<move<fs-21*DAY or not fs+28*DAY<fe<=asof-9*DAY or not asof<=dec-5*DAY:
        raise ValueError("Scenario needs a pre-fall transfer, 29+ fall days, 9+ days after fall and 5+ future days")
    low,high=c["events_per_store"]
    if not 4<=low<=high<=18:
        raise ValueError("Use 4–18 events per store")
    # Explicit probes survive changes to the random seed. The compact index is exported.
    sun=fs+DAY*((6-fs.weekday())%7+7)
    pair=monday(fs)+DAY*14
    anchors={
      1:[(move-12*DAY,1,'before transfer'),(move+DAY,1,'after transfer'),(fs,2,'authorized decrease'),(fe,2,'fall end')],
      2:[(fs-DAY,2,'before fall'),(sun,2,'cross week'),(fe+DAY,1,'after fall'),(asof+3*DAY,1,'planned')],
      3:[(pair,1,'cohost'),(pair+4*DAY,1,'shared store week'),(fe-3*DAY,1,'missing'),(fs,1,'zero')],
      4:[(fs,1,'late'),(fs+5*DAY,1,'retroactive attempt'),(fe,1,'cancelled'),(move,1,'correction')],
      5:[(fs,1,'exceeded'),(fs+7*DAY,1,'missed'),(fe,1,'authorized increase'),(jan,1,'year start')],
      6:[(fs+2*DAY,1,'exact goal'),(fs+6*DAY,1,'row mismatch'),(fe,1,'outside scope'),(dec,1,'year end')]
    }
    probes={}
    sales=defaultdict(int)
    n=0
    for i,s in enumerate(db.execute("SELECT * FROM stores ORDER BY store_id"),1):
        sid=s['store_id']
        scale={'Core':1,'Boutique':.71,'Flagship':1.74}[s['tier']]
        schedule=anchors.get(i,[])[:]
        count=rng.randint(low,high)
        while len(schedule)<count:
            start=jan+DAY*rng.randrange((dec-jan).days+1)
            days=rng.choices([1,2,3,4],[74,18,6,2])[0]
            end=start+DAY*(days-1)
            if end>dec or start<=asof<end or any(abs((start-d).days)<6 for d,_,_ in schedule):
                continue
            if rng.random() > (.98 if start.weekday() in (3,4,5) else .50)*(.98 if fs<=start<=fe else .66):
                continue
            schedule.append((start,days,None))
        for start,days,case in sorted(schedule):
            n+=1
            eid=f"E{year}-{n:05}"
            end=start+DAY*(days-1)
            if case:
                probes[case]=eid
            cancelled=(case=='cancelled' or (case is None and rng.random()<c['cancel_probability']))
            status='Cancelled' if cancelled else 'Planned' if start>asof else 'Completed'
            lead=owner(db,sid,start)
            cohost=None
            if case=='cohost' or rng.random()<.16:
                cohost=f"U{1+(int(lead[1:])-1)//5*5+(int(lead[1:])%5):02}"
            kind=rng.choice(list(c['event_types']))
            pop=kind=='Discovery bar' or rng.random()<.10
            occasion=rng.choices(['New','Anniversary','Returning'],[17,12,71])[0]
            campaign=rng.choice(c['campaigns'][(start.month-1)//3])
            ev=c['evite_statuses']
            invite=ev[4] if cancelled else rng.choice(ev[:3]) if status=='Planned' else rng.choices(ev[2:4],[86,14])[0]
            base=c['event_types'][kind]*scale*(1+.63*(days-1))*rng.uniform(.84,1.19)
            original=round(base*(1.13 if start.month>=11 else 1)/100)*10000
            budget=round(original*rng.uniform(.08,.21)/2500)*2500
            note=rng.choice([None,None,None,"Reserve the window display.","Book a second fitting room.","Confirm the guest list.","Hold two walk-in slots.","Use the courtyard entrance."])
            if cancelled:
                note=rng.choice(["Retailer renovation.","Staffing conflict.","Venue unavailable."])
            if case=='missing':
                note='Retailer closeout pending.'
            db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (eid,sid,str(start),str(end),status,cohost,kind,int(pop),occasion,campaign,invite,budget,note))
            baseline=min(asof-5*DAY,start-DAY*rng.randint(24,50))
            require(commit(db,eid,owner(db,sid,baseline),stamp(baseline),original,"Initial commitment"))
            goal=original
            if case in ('authorized decrease','authorized increase') or (case is None and not cancelled and rng.random()<c['amendment_probability']):
                down=case=='authorized decrease' or (case is None and rng.random()<.48)
                goal=round(original*(.87 if down else 1.15)/10000)*10000
                request=min(start-DAY*9,asof-3*DAY)
                reason="Smaller venue confirmed" if down else "Additional consultation slots"
                require(commit(db,eid,owner(db,sid,request),stamp(request),goal,reason,1,
                               f"U{rng.randint(26,29)}",stamp(request+2*DAY)))
            if status!='Completed' or case=='missing' or (case is None and rng.random()<c['missing_probability']):
                continue
            lag=max(8,c['late_after_days']+1) if case=='late' else rng.choices([0,1,2,3,5,9],[20,37,19,10,9,5])[0]
            if case=='correction':
                lag=1
            filed=end+lag*DAY
            if filed>asof:
                continue
            rate={'zero':0,'exceeded':1.38,'missed':.68,'exact goal':1,'retroactive attempt':.72}.get(case,max(.24,min(1.94,rng.gauss(1.015,.24))))
            revenue=round(goal*rate)
            cost=round(budget*rng.uniform(.78,1.18))
            retailer=round(cost*rng.choice([0,.10,.20,.25,.30]))
            correction=case=='correction' or (case is None and filed+DAY*2<=asof and rng.random()<.025)
            require(submit(db,eid,owner(db,sid,filed),stamp(filed,20),revenue-10000 if correction else revenue,cost,retailer,"Retailer closeout"))
            if correction:
                revised=filed+DAY*2
                require(submit(db,eid,owner(db,sid,revised),stamp(revised,10),revenue,cost,retailer,"Late receipt matched",2))
            sales[sid,monday(start)]+=revenue
    for (sid,week),amount in sorted(sales.items()):
        db.execute("INSERT INTO store_week_sales VALUES(?,?,?)",(sid,str(week),amount+rng.randrange(1480000,9450000)))
    def context(case):
        row=db.execute("SELECT * FROM event_facts WHERE event_id=?",(probes[case],)).fetchone()
        day=date.fromisoformat(row['start_date'])+DAY*2
        return row,owner(db,row['store_id'],day),stamp(day,16)
    r,who,at=context('retroactive attempt')
    require(not commit(db,r['event_id'],who,at,round(r['goal_cents']*.67),"Requested lower target",1,'U26',at))
    r,who,at=context('outside scope')
    require(not edit(db,'U21',at,r['event_id'],r['event_id'],'notes','Confirm catering'))
    r,who,at=context('row mismatch')
    require(not edit(db,who,at,probes['exact goal'],r['event_id'],'notes','Wrong row'))
    require(not edit(db,who,at,r['event_id'],r['event_id'],'projected_budget_cents',100))
    r,who,at=context('after transfer')
    require(not edit(db,'U01',at,r['event_id'],r['event_id'],'notes','Former owner edit'))
    require(edit(db,who,at,r['event_id'],r['event_id'],'notes','New manager confirmed staffing.'))
    return probes

def legacy_rows(db,c):
    names=dict(db.execute("SELECT user_id,display_name FROM users"))
    rows=[]
    for r in db.execute("""SELECT f.*, w.sales_cents FROM event_facts f
      LEFT JOIN store_week_sales w USING(store_id,week_start) ORDER BY start_date,event_id"""):
        start=date.fromisoformat(r['start_date'])
        end=date.fromisoformat(r['end_date'])
        complete=r['status']=='Completed'
        filed=r['revenue_cents'] is not None
        fall=complete and c['fall_start']<=str(start)<=c['fall_end']
        rows.append(dict(event_id=r['event_id'],event_date=str(start),location=r['location_name'],status=r['status'],
            manager=names[r['manager_id']],cohost=names.get(r['cohost_id']),market=r['market_name'],account=r['account_name'],
            days=(end-start).days+1,from_date=str(start),to_date=str(end),event_type=r['event_type'],pop_up="Yes" if r['pop_up'] else "No",
            occasion=r['occasion'],campaign=r['campaign'],evite=r['evite_status'],goal=usd(r['goal_cents']),budget=usd(r['projected_budget_cents']),
            actual_budget=usd(r['actual_budget_cents']),retailer=usd(r['retailer_cents']),revenue=usd(r['revenue_cents']),
            pct_goal=ratio(r['revenue_cents'],r['goal_cents']),weekly_sales=usd(r['sales_cents']) if filed else None,
            notes=r['notes'],store_id=r['store_id'],result=('Filed' if filed else 'Missing') if complete else 'n.a.',
            week_start=r['week_start'],in_fall='Yes' if fall else 'No'))
    return rows

def control_exports(db,out):
    # Review actuals against both benchmarks, retaining denied proposals outside the amount ledger.
    rejected = {r["event_id"]:r for r in db.execute("""
       SELECT event_id,count(*) AS attempts,max(occurred_at) AS most_recent
       FROM audit_history WHERE action='Amend' AND decision='Denied' GROUP BY event_id""")}
    review=[]
    for r in db.execute("SELECT * FROM event_facts ORDER BY event_id"):
        proposal=rejected.get(r['event_id'])
        review.append(dict(event_id=r['event_id'],store_id=r['store_id'],status=r['status'],
            original_cents=r['original_cents'],effective_cents=r['goal_cents'],
            change_cents=r['goal_cents']-r['original_cents'],approved_amendments=r['target_version']-1,
            denied_amendments=proposal['attempts'] if proposal else 0,
            last_denied_at=proposal['most_recent'] if proposal else None,revenue_cents=r['revenue_cents'],
            pct_original=ratio(r['revenue_cents'],r['original_cents']),pct_effective=ratio(r['revenue_cents'],r['goal_cents'])))
    write_csv(out/'reports/target_review.csv',review)
    write_csv(out/'reports/store_crosswalk.csv',(dict(x) for x in db.execute("""
       SELECT market_name AS market,account_name AS account,location_name AS location,store_id
       FROM stores JOIN markets USING(market_id) JOIN accounts USING(account_id) ORDER BY store_id""")))

def build(out,c):
    for folder in ['data','legacy','reports']:
        (out/folder).mkdir(exist_ok=True,parents=True)
    save_json(out/'data/run.json',c)
    rng=random.Random(c["seed"])
    with tempfile.TemporaryDirectory() as temp:
        db=connect(temp+'/prototype.sqlite')
        db.executescript((ROOT/'model/schema.sql').read_text())
        with db:
            dimensions(db,c,rng)
            probes=generate_events(db,c,rng)
        save_json(out/'reports/scenarios.json',probes)
        for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
            write_csv(out/f'data/{table}.csv',(dict(r) for r in db.execute(f'SELECT * FROM {table} ORDER BY rowid')))
        write_csv(out/'legacy/events.csv',legacy_rows(db,c))
        control_exports(db,out)
        db.close()
        shutil.copyfile(temp+'/prototype.sqlite',out/'data/prototype.sqlite')
    reports(out)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=Path,default=ROOT)
    ap.add_argument('--config',default=ROOT/'config/scenario.json')
    ap.add_argument('--seed',type=int)
    args=ap.parse_args()
    settings=read_json(args.config)
    if args.seed is not None:
        settings['seed']=args.seed
    build(args.out,settings)
    print((args.out/'reports/summary.json').read_text())
