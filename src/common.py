"""Shared IO. All generator and verifier commands take a project-relative bundle root."""
import csv
import json
import sqlite3
from pathlib import Path
from datetime import date, timedelta

ROOT = Path(__file__).resolve().parents[1]
DAY = timedelta(days=1)
def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def save_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str)+"\n",encoding="utf-8")

def write_csv(path, rows, fields=None):
    rows = list(rows)
    with Path(path).open("w",newline="",encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields or list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

def read_csv(path):
    with Path(path).open(newline="",encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript("PRAGMA foreign_keys=ON; PRAGMA recursive_triggers=ON;")
    return db

def monday(d):
    return d - DAY*d.weekday()

def weeks(year):
    d=monday(date(year,1,1))
    while d.year <= year:
        yield d
        d+=7*DAY

def usd(n):
    return None if n is None else f"{n/100:.2f}"

def ratio(n,d):
    return None if n is None or not d else round(n/d,12)
