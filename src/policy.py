"""Prototype decisions. Call inside one write transaction with server-derived actor and UTC time."""
import sqlite3

def owner(db, store, day):
    r = db.execute("""SELECT manager_id FROM assignments
      WHERE store_id=? AND valid_from<=? AND (valid_to IS NULL OR valid_to>?)""",
      (store,str(day),str(day))).fetchone()
    return r[0] if r else None

def can_access(db, actor, store, day, write=False):
    user = db.execute("SELECT role FROM users WHERE user_id=?", (actor,)).fetchone()
    if not user or not db.execute("SELECT 1 FROM stores WHERE store_id=?", (store,)).fetchone():
        return False
    if user[0]=="Manager":
        return actor==owner(db,store,day)
    return not write and user[0] in ("Approver","Analyst","Auditor","Coordinator")

def audit(db,eid,when,actor,action,field,old,new,allowed,reason,version=None):
    key = db.execute("SELECT COALESCE(MAX(rowid),0)+1 FROM audit_history").fetchone()[0]
    db.execute("INSERT INTO audit_history VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (f"A{key:06}",eid,when,actor,action,field,old,new,"Allowed" if allowed else "Denied",reason,version))

def commit(db,eid,actor,at,amount,reason,expected=0,approver=None,decided=None):
    current = db.execute("SELECT version,amount_cents FROM target_commitments WHERE event_id=? ORDER BY version DESC LIMIT 1",(eid,)).fetchone()
    version, before = current or (0,None)
    decision_time = decided or at
    action = "Amend" if version else "Commit"
    try:
        if expected!=version:
            raise sqlite3.IntegrityError("stale version")
        if version and approver is None:
            raise sqlite3.IntegrityError("approval missing")
        if approver==actor:
            raise sqlite3.IntegrityError("self approval")
        db.execute("INSERT INTO target_commitments VALUES(?,?,?,?,?,?,?,?)",
                   (eid,version+1,amount,actor,at,approver,decision_time,reason))
    except sqlite3.IntegrityError as exc:
        audit(db,eid,decision_time,actor,action,"amount_cents",before,amount,False,str(exc),version)
        return False
    audit(db,eid,decision_time,approver or actor,action,"amount_cents",before,amount,True,reason,version+1)
    return True

def submit(db,eid,actor,at,value,budget,retailer,reason,revision=1):
    last = db.execute("SELECT revenue_cents FROM revenue_submissions WHERE event_id=? ORDER BY revision DESC LIMIT 1",(eid,)).fetchone()
    try:
        db.execute("INSERT INTO revenue_submissions VALUES (?,?,?,?,?,?,?,?)",
                   (eid,revision,at,actor,value,budget,retailer,reason))
    except sqlite3.IntegrityError as exc:
        audit(db,eid,at,actor,"Submit","revenue_cents",last[0] if last else None,value,False,str(exc),revision)
        return False
    audit(db,eid,at,actor,"Submit","revenue_cents",last[0] if last else None,value,True,reason,revision)
    return True

def edit(db,actor,at,selected_id,posted_id,field,value):
    event=db.execute("SELECT * FROM events WHERE event_id=?", (posted_id,)).fetchone()
    if event is None:
        raise ValueError("unknown event")
    before=event[field] if field in event.keys() else None
    if not can_access(db,actor,event["store_id"],at[:10],True):
        reason="outside assignment"
    elif selected_id!=posted_id:
        reason="row mismatch"
    elif field!="notes":
        reason="field not editable"
    else:
        reason="notes updated"
        db.execute("UPDATE events SET notes=? WHERE event_id=?",(value,posted_id))
    ok=reason=="notes updated"
    audit(db,posted_id,at,actor,"Edit",field,before,value,ok,reason)
    return ok
