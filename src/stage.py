"""Read-only CSV/XLSX ingestion into reviewable JSONL. No direct writes to business tables."""
import argparse, csv, hashlib, json, re
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from common import ROOT, read_csv, read_json, save_json

def norm(v):
    return ' '.join(str(v or '').strip().casefold().split())

def typed(value,kind,m):
    if value is None or norm(value) in {norm(t) for t in m['missing_tokens']}:
        return None
    if isinstance(value,bool):
        raise ValueError('unexpected boolean')
    if kind=='text':
        return str(value).strip()
    if kind not in ('date','rate','integer','usd','allocation'):
        raise ValueError('unknown mapping type')
    if kind=='date':
        if isinstance(value,datetime):
            if value.time()!=datetime.min.time():
                raise ValueError('time in date')
            return value.date().isoformat()
        if isinstance(value,date):
            return value.isoformat()
        for fmt in m['date_formats']:
            try:
                return datetime.strptime(str(value).strip(),fmt).date().isoformat()
            except ValueError:
                pass
        raise ValueError('invalid date')
    x=str(value).strip()
    if kind=='usd':
        x=x.removeprefix(m['currency']).strip()
    percent=kind=='rate' and x.endswith('%')
    if percent:
        x=x[:-1]
    if isinstance(value,str):
        sep=m['thousands']
        dec=m['decimal']
        if sep and sep in x:
            valid=r'[+-]?\d{1,3}(?:'+re.escape(sep)+r'\d{3})+(?:'+re.escape(dec)+r'\d+)?'
            if not re.fullmatch(valid,x):
                raise ValueError('ambiguous grouping')
            x=x.replace(sep,'')
        if dec!='.' and '.' in x:
            raise ValueError('unexpected decimal')
        x=x.replace(dec,'.')
    d=Decimal(x)
    if not d.is_finite():
        raise ValueError('nonfinite amount')
    if kind=='allocation':
        return str(d)
    if kind=='rate':
        if abs(d)>Decimal('1e100'):
            raise ValueError('rate outside representable range')
        return float(d/100 if percent else d)
    scaled=d*(100 if kind=='usd' else 1)
    if scaled!=scaled.to_integral_value() or abs(scaled)>2**63-1:
        raise ValueError('precision or range')
    return int(scaled)

def source(file,m):
    if file.suffix.lower()=='.csv':
        with file.open(encoding='utf-8-sig',newline='') as stream:
            records=list(csv.reader(stream,delimiter=m.get('delimiter',',')))
        return file.name,records,{},[file.name]
    if file.suffix.lower()!='.xlsx':
        raise ValueError('Supply an XLSX or a UTF-8 CSV')
    import openpyxl
    # Never execute macros or evaluate formulas. Missing cached inputs require review.
    x=openpyxl.load_workbook(file,read_only=True,data_only=True,keep_links=False)
    y=openpyxl.load_workbook(file,read_only=True,data_only=False,keep_links=False)
    try:
        options={norm(v) for v in [m['sheet']]+m.get('sheet_aliases',[])}
        hits=[s for s in x.sheetnames if norm(s) in options]
        if len(hits)!=1:
            raise ValueError('Resolve source sheet in mapping. Found '+str(x.sheetnames))
        s=hits[0]
        records=list(x[s].values)
        issues=defaultdict(dict)
        for rid,row in enumerate(y[s],1):
            for col,cell in enumerate(row):
                if cell.data_type=='e' or (cell.data_type=='f' and records[rid-1][col] is None):
                    issues[rid][col]='Excel error or uncached formula'
                elif cell.data_type=='f' and str(records[rid-1][col]).startswith('#'):
                    issues[rid][col]='cached Excel error'
        return s,records,issues,x.sheetnames
    finally:
        x.close()
        y.close()

def stage(file,m,dst,crosswalk=None):
    sheet,records,issues,tabs=source(file,m)
    aliases={}
    specs={f['key']:f for f in m['fields']}
    for key,spec in specs.items():
        for label in [key,spec['header'],*spec.get('aliases',[])]:
            if aliases.setdefault(norm(label),key)!=key:
                raise ValueError('Ambiguous configured alias '+label)
    header=m.get('csv_header_row',m.get('header_row')) if file.suffix.lower()=='.csv' else m.get('header_row')
    if not header or header=='auto':
        scores=[sum(norm(v) in aliases for v in row) for row in records[:40]]
        if not scores or max(scores)==0 or scores.count(max(scores))!=1:
            raise ValueError('No unambiguous header')
        header=scores.index(max(scores))+1
    if not 1<=header<=len(records):
        raise ValueError('Invalid header row')
    mapping={}
    extras=[]
    for col,label in enumerate(records[header-1]):
        key=aliases.get(norm(label))
        if key:
            if key in mapping:
                raise ValueError('Duplicate mapped header '+key)
            mapping[key]=col
        elif norm(label) and not (col==0 and norm(label)=='x'):
            extras.append(str(label))
    missing=[k for k in specs if k not in mapping]
    if any(specs[k]['required'] for k in missing):
        raise ValueError('Missing source headers '+str([k for k in missing if specs[k]['required']]))
    def identity(r):
        return tuple(norm(r.get(k)) for k in m['identity_fields'])
    lookup=defaultdict(set)
    if crosswalk:
        for item in read_csv(crosswalk):
            lookup[identity(item)].add(item['store_id'])
    digest=hashlib.sha256(file.read_bytes()).hexdigest()
    rows=[]
    status={norm(a):b for a,b in m['status_map'].items()}
    for number,row in enumerate(records[header:],header+1):
        if not any(x is not None and str(x).strip() for x in row) and not issues.get(number):
            continue
        errors=[]
        data={}
        raw={}
        for k,i in mapping.items():
            v=row[i] if i<len(row) else None
            raw[k]=v
            if i in issues.get(number,{}):
                errors.append(k+' '+issues[number][i])
            try:
                data[k]=typed(v,specs[k]['type'],m)
            except (ValueError,InvalidOperation,OverflowError) as exc:
                data[k]=None
                errors.append(k+' invalid '+specs[k]['type'])
            if data[k] is None and specs[k]['required']:
                errors.append(k+' required')
        if data.get('goal') is not None and data['goal']<=0:
            errors.append('nonpositive goal')
        for k in ('revenue','budget','actual_budget','retailer','weekly_sales'):
            if data.get(k) is not None and specs[k]['type']=='usd' and data[k]<0:
                errors.append(k+' negative')
        if data.get('status'):
            data['status']=status.get(norm(data['status']))
        if not data.get('status'):
            errors.append('resolve lifecycle')
        elif data['status']!='Completed' and data.get('revenue') is not None:
            errors.append('unexpected revenue')
        if data.get('event_date')!=data.get('from_date',data.get('event_date')) and data.get('from_date'):
            errors.append('conflicting start dates')
        a=data.get('from_date') or data.get('event_date')
        b=data.get('to_date')
        if a and b:
            length=(date.fromisoformat(b)-date.fromisoformat(a)).days+1
            if length<1 or data.get('days') not in (None,length):
                errors.append('check duration')
        if crosswalk:
            match=lookup[identity(data)]
            if len(match)!=1:
                errors.append('unresolved or ambiguous store')
            elif data.get('store_id') and data['store_id'] not in match:
                errors.append('store ID mismatch')
            else:
                data['store_id']=next(iter(match))
        elif not data.get('store_id'):
            errors.append('store crosswalk needed')
        if not data.get('event_id'):
            errors.append('event key needed')
        rows.append(dict(source_sha256=digest,sheet=sheet,row=number,errors=errors,raw=raw,
                         values=data,target_provenance='unverified_snapshot'))
    counts=Counter(x['values'].get('event_id') for x in rows)
    dst.mkdir(parents=True,exist_ok=True)
    n=0
    with (dst/'staged.jsonl').open('w',encoding='utf-8') as good,(dst/'quarantine.jsonl').open('w',encoding='utf-8') as bad:
        for r in rows:
            key=r['values'].get('event_id')
            if key and counts[key]>1:
                r['errors'].append('duplicate event ID')
            if r['errors']:
                n+=1
            print(json.dumps(r,ensure_ascii=False,default=str,allow_nan=False),file=bad if r['errors'] else good)
    profile=dict(source_sha256=digest,worksheets=tabs,sheet=sheet,header_row=header,
                 mapped_columns_1_based={k:i+1 for k,i in mapping.items()},unmapped_headers=extras,absent_fields=missing,
                 rows=len(rows),staged=len(rows)-n,quarantined=n,errors=Counter(e for r in rows for e in r['errors']))
    save_json(dst/'profile.json',profile)
    return profile

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    p.add_argument('--mapping',type=Path,default=ROOT/'config/mapping.json')
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--crosswalk',type=Path)
    a=p.parse_args()
    profile=stage(a.source,read_json(a.mapping),a.out,a.crosswalk)
    print(json.dumps(profile,indent=2))
    if profile['quarantined']:
        raise SystemExit(2)
