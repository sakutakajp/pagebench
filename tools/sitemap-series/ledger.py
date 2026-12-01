"""Offline control plane. This module has no cloud credentials, CDP or HTTP transport.
The native producer and the independent official artifact verifier are separate trust boundaries."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from compile_plan import EXPECTED_MANIFEST, PER_SHARD, SERIES
from manifest import ORIGIN, classification, digest, serialized

HERE=Path(__file__).resolve().parent
PLAN='5df89e043b1a6dc5d3014dcfff5c72fd1d4932953c280c9ee90855dd2d0b6600'
# No production integration can call the scheduler while the release is unset.
RELEASE=None
MAX_RUNS=60
GAP_SECONDS=5
FAILURES={'NETWORK_POLICY','HTTP_FAILURE','RENDER_MISMATCH','MISSING_WITNESS','TRACE_INVALID','TIMEOUT','TEMPORARY_UPSTREAM'}

def need(x,label):
    if not x:raise ValueError(label)

def manifest_plan():
    raw=(HERE/'manifest.json').read_bytes()
    plan=(HERE/'plans/proposed.json').read_bytes()
    need(digest(raw)==EXPECTED_MANIFEST and digest(plan)==PLAN,'PIN')
    data=json.loads(plan);records=data['records']
    need(data['manifest_sha256']==EXPECTED_MANIFEST and data['projection']=='proposed' and data['series']==SERIES,'CONTRACT')
    need(len(records)==len(set(r['target'] for r in records))==213,'COVERAGE')
    advertised=json.loads(raw)['excluded_production']
    need([r['advertised'] for r in records]==advertised,'ADVERTISED_ORDER')
    for i,r in enumerate(records):
        kind,path=classification(r['advertised'])
        need(r['index']==i and kind=='PRODUCTION_LOCATION' and r['status']=='PROPOSED_UNAPPROVED' and
             len(r['sourceCandidates'])==1 and r['target']==ORIGIN+path,'TARGET')
    return records

def binding(records,index,number,run):
    need(type(index) is int and 0<=index<len(records),'INDEX')
    need(type(number) is int and 1<=number<=2 and re.fullmatch(r'[1-9][0-9]{0,14}',run),'ATTEMPT')
    r=records[index]
    return dict(series=SERIES,manifest=EXPECTED_MANIFEST,plan=PLAN,index=index,target=r['target'],
                source_template=r['sourceCandidates'][0]['blob'],attempt=number,run=run)

@contextmanager
def txn(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise

def connect(path):
    db=sqlite3.connect(path,isolation_level=None)
    db.execute('PRAGMA foreign_keys=ON')
    return db

def init(db):
    db.executescript('BEGIN IMMEDIATE;\n'+(HERE/'ledger.sql').read_text()+'\nCOMMIT;')

class ModelLedger:
    """Local protocol replay and D1-compatible table contract. No live release or network method."""
    def __init__(self,db):
        self.db=db
        self.records=manifest_plan()

    def begin_batch(self,run,shard):
        need(type(run) is str and re.fullmatch(r'[1-9][0-9]{0,14}',run) and type(shard) is int and 0<=shard<=14,'BATCH')
        with txn(self.db):
            v=(run,shard,EXPECTED_MANIFEST,PLAN,SERIES)
            old=self.db.execute('SELECT * FROM pagebench_sitemap_v1_batch WHERE run=?',(run,)).fetchone()
            if old:
                need(old==v,'RUN_REBIND')
                return
            need(self.db.execute('SELECT count(*) FROM pagebench_sitemap_v1_batch').fetchone()[0]<MAX_RUNS,'RUN_BUDGET')
            self.db.execute('INSERT INTO pagebench_sitemap_v1_batch VALUES(?,?,?,?,?)',v)

    def claim(self,run,index,now):
        with txn(self.db):
            row=self.db.execute('SELECT shard,manifest,plan,series FROM pagebench_sitemap_v1_batch WHERE run=?',(run,)).fetchone()
            need(type(index) is int and 0<=index<len(self.records) and row==(index//PER_SHARD,EXPECTED_MANIFEST,PLAN,SERIES),'SHARD_SCOPE')
            need(not self.db.execute("SELECT 1 FROM pagebench_sitemap_v1_attempt WHERE state IN ('ACTIVE','UNCERTAIN')").fetchone(),'HOST_BUSY')
            last=self.db.execute('SELECT max(ended) FROM pagebench_sitemap_v1_attempt').fetchone()[0]
            need(type(now) is int and now>=0 and (last is None or now>=last+GAP_SECONDS),'COOLDOWN')
            old=self.db.execute('SELECT number,reason,state FROM pagebench_sitemap_v1_attempt WHERE ix=? ORDER BY number DESC LIMIT 1',(index,)).fetchone()
            need(old is None or old==(1,'TEMPORARY_UPSTREAM','CLOSED'),'ATTEMPT_LIMIT_OR_TERMINAL')
            b=binding(self.records,index,2 if old else 1,run);h=digest(serialized(b))
            self.db.execute("INSERT INTO pagebench_sitemap_v1_attempt VALUES(?,?,?,?,?,?,'ACTIVE',NULL,NULL)",(index,b['attempt'],run,b['target'],h,now))
            return b

    def finish(self,b,reason,now,cleanup):
        need(reason in FAILURES|{'AWAITING_OFFICIAL_ARTIFACT'} and type(cleanup) is bool,'OUTCOME')
        h=digest(serialized(b))
        with txn(self.db):
            result=self.db.execute("UPDATE pagebench_sitemap_v1_attempt SET state=?,reason=?,ended=? WHERE bound=? AND state='ACTIVE' AND started<=?",
                 ('CLOSED' if cleanup else 'UNCERTAIN',reason,now,h,now))
            need(result.rowcount==1,'STALE_OR_UNKNOWN')

    def ingest(self,b,attestation):
        # The caller is the independent verifier, never the measurement process. The offline
        # test adapter cannot create an official report. There is deliberately no live entry.
        h=digest(serialized(b));db=self.db
        need(len(attestation.raw)<=16384 and type(attestation.raw) is bytes,'REPORT_BYTES')
        report=json.loads(attestation.raw);raw=attestation.raw.decode('utf8');sha=digest(attestation.raw)
        need(report.get('binding')==b and type(report.get('score')) is int and 0<=report['score']<=100,'REPORT_BIND')
        expected=f"results/{b['index']:03d}-{b['attempt']}.json"
        need(attestation.member==expected and re.fullmatch(r'[1-9][0-9]{0,19}',attestation.artifact_id) and
             re.fullmatch(r'[0-9a-f]{64}',attestation.zip_sha256) and sha==attestation.member_sha256,'ARTIFACT_BIND')
        vals=(b['index'],b['attempt'],h,attestation.artifact_id,expected,attestation.zip_sha256,sha,raw)
        with txn(db):
            row=db.execute('SELECT state,reason FROM pagebench_sitemap_v1_attempt WHERE ix=? AND number=? AND bound=?',vals[:3]).fetchone()
            need(row==('CLOSED','AWAITING_OFFICIAL_ARTIFACT'),'UNPROVEN')
            old=db.execute('SELECT * FROM pagebench_sitemap_v1_verified_result WHERE ix=?',(b['index'],)).fetchone()
            if old:need(old==vals,'RESULT_CONFLICT')
            else:db.execute('INSERT INTO pagebench_sitemap_v1_verified_result VALUES(?,?,?,?,?,?,?,?)',vals)
        return vals

    def coverage(self):
        outcomes=[]
        for i in range(len(self.records)):
            row=self.db.execute('SELECT number,state,reason FROM pagebench_sitemap_v1_attempt WHERE ix=? ORDER BY number DESC LIMIT 1',(i,)).fetchone()
            result=self.db.execute('SELECT 1 FROM pagebench_sitemap_v1_verified_result WHERE ix=?',(i,)).fetchone()
            outcomes.append('VERIFIED' if result else row[2] if row and row[1]=='CLOSED' else row[1] if row else 'UNATTEMPTED')
        return outcomes

def independent_readback(read_db,expected):
    rows=read_db.execute('SELECT * FROM pagebench_sitemap_v1_verified_result WHERE ix=?',(expected[0],)).fetchall()
    need(rows==[expected] and digest(rows[0][-1].encode())==expected[-2],'READBACK')
    return json.loads(rows[0][-1])['score']

def live_target(*args):
    raise ValueError('SITEMAP_SERIES_UNRELEASED')
