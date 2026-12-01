"""Serial, resumable execution against one frozen staging campaign."""
import json
from pathlib import Path
import sqlite3
import time
from campaign import checked, MAX_RUNS, PLAN

# Store only fixed outcome fields, never request/response contents or browser identifiers.
SCHEMA="""CREATE TABLE IF NOT EXISTS jobs(run TEXT PRIMARY KEY, plan TEXT NOT NULL, selection TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS visits(ix INTEGER NOT NULL, number INTEGER NOT NULL, run TEXT NOT NULL REFERENCES jobs,
 plan TEXT NOT NULL, state TEXT NOT NULL, receipt TEXT, ended INTEGER, PRIMARY KEY(ix,number), UNIQUE(ix,run)) STRICT;
CREATE UNIQUE INDEX IF NOT EXISTS host_lock ON visits((1)) WHERE state IN ('ACTIVE','UNCERTAIN');"""
FINAL={'SCORED_AWAITING_OFFICIAL','REDIRECT_ONLY','FAILED','RETRYABLE','UNCERTAIN'}
def open_ledger(path):
    db=sqlite3.connect(path,isolation_level=None)
    db.execute('PRAGMA foreign_keys=ON');db.executescript(SCHEMA);return db

def begin(db,fn):
    db.execute('BEGIN IMMEDIATE')
    try:v=fn();db.commit();return v
    except BaseException:db.rollback();raise

def batch(db,indices,run,launch,deadline,clock=time.monotonic,wall=time.time,sleep=time.sleep):
    checked(type(indices) is tuple and 1<=len(indices)<=15 and len(set(indices))==len(indices) and
            all(type(i) is int and 0<=i<213 for i in indices),'SELECTION')
    selection=json.dumps(indices,separators=(',',':'))
    def register():
        old=db.execute('SELECT plan,selection FROM jobs WHERE run=?',(run,)).fetchone()
        if old:checked(old==(PLAN,selection),'RUN_REBIND')
        else:
            checked(db.execute('SELECT count(*) FROM jobs').fetchone()[0]<MAX_RUNS,'RUN_BUDGET')
            db.execute('INSERT INTO jobs VALUES(?,?,?)',(run,PLAN,selection))
    begin(db,register)
    result=[]
    for ix in indices:
        if db.execute("SELECT 1 FROM visits WHERE state IN ('ACTIVE','UNCERTAIN')").fetchone() or clock()+156>=deadline:break
        old=db.execute('SELECT number,run,state,receipt FROM visits WHERE ix=? ORDER BY number DESC LIMIT 1',(ix,)).fetchone()
        if old and (old[2]!='RETRYABLE' or old[0]>=2 or old[1]==run):
            result.append(dict(index=ix,state='PRIOR_ATTEMPT',priorState=old[2],priorRun=old[1],number=old[0]));continue
        number=2 if old else 1
        last=db.execute('SELECT max(ended) FROM visits').fetchone()[0]
        if last is not None:sleep(max(0,last+5-wall()))
        if clock()+150>=deadline:break
        def claim():
            # Unique host lock plus exact PK/unique run prevents overlapping or replayed claims.
            checked(not db.execute("SELECT 1 FROM visits WHERE state IN ('ACTIVE','UNCERTAIN')").fetchone(),'HOST_BUSY')
            previous=db.execute('SELECT max(ended) FROM visits').fetchone()[0]
            checked(previous is None or wall()>=previous+5,'HOST_GAP')
            db.execute("INSERT INTO visits VALUES(?,?,?,?,'ACTIVE',NULL,NULL)",(ix,number,run,PLAN))
        begin(db,claim)
        try:
            receipt=launch(ix,number)
            checked(receipt['index']==ix and receipt['state'] in FINAL and type(receipt['clean']) is bool,'WORKER')
            if receipt['state']=='RETRYABLE':
                checked(receipt.get('first')=='TEMPORARY_UPSTREAM' and receipt['clean'] is True,'RETRY')
        except Exception:receipt=dict(index=ix,state='UNCERTAIN',clean=False)
        state=receipt['state'] if receipt['clean'] and receipt['state']!='UNCERTAIN' else 'UNCERTAIN'
        db.execute('UPDATE visits SET state=?,receipt=?,ended=? WHERE ix=? AND number=? AND state=\'ACTIVE\'',
                   (state,json.dumps(receipt,separators=(',',':')),int(wall()+0.999999),ix,number))
        result.append(receipt)
        if state=='UNCERTAIN':break
    seen={r['index'] for r in result}
    return result+[dict(index=i,state='UNATTEMPTED') for i in indices if i not in seen]

def restore_pilot(db,zip_bytes,metadata,independent_pin):
    """Import an independently verified pilot artifact before taking the next sequential lease.

    Cannot authorize another job. Conflicting history rolls back atomically. A partial run
    with uncertain cleanup leaves the same host lock as a locally interrupted process.
    """
    from io import BytesIO
    from zipfile import ZipFile
    from store import official_rows,parse
    from campaign import PILOT, CLEAN_FAILURES
    verified={r[1]:r for r in official_rows(zip_bytes,metadata,independent_pin)}
    with ZipFile(BytesIO(zip_bytes)) as z:outcomes=parse(z.read('coverage.json'))['outcomes']
    run=metadata['run']
    def apply():
        selection=json.dumps(PILOT,separators=(',',':'))
        existing=db.execute('SELECT plan,selection FROM jobs WHERE run=?',(run,)).fetchone()
        if existing:checked(existing==(PLAN,selection),'RUN_REBIND')
        else:
            checked(db.execute('SELECT count(*) FROM jobs').fetchone()[0]<MAX_RUNS,'RUN_BUDGET')
            db.execute('INSERT INTO jobs VALUES(?,?,?)',(run,PLAN,selection))
        halted=False
        for ix,out in zip(PILOT,outcomes):
            status=out['state']
            if status=='UNATTEMPTED':halted=True;continue
            checked(not halted,'NON_SERIAL')
            if status=='SCORED_AWAITING_OFFICIAL':
                checked(ix in verified,'REPORT')
                persist='VERIFIED'
            elif status=='FAILED' and out.get('clean') is True and out.get('first') in CLEAN_FAILURES and out.get('unitCollected') is True and out.get('rootRemoved') is True:
                persist='FAILED'
            else:
                # No later page may start after uncertain cleanup.
                halted=True;persist='UNCERTAIN'
            receipt=json.dumps(out,sort_keys=True,separators=(',',':'))
            old=db.execute('SELECT run,plan,state,receipt FROM visits WHERE ix=? AND number=1',(ix,)).fetchone()
            if old:checked(old==(run,PLAN,persist,receipt),'CHECKPOINT_CONFLICT')
            else:
                db.execute('INSERT INTO visits VALUES(?,?,?,?,?,?,?)',(ix,1,run,PLAN,persist,receipt,None))
    begin(db,apply)
