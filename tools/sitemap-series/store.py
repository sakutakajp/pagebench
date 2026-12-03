"""Offline prospective staging verifier. No API transport, credentials or remote release."""
from hashlib import sha256
import io
import json
import math
import re
import sqlite3
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED
from campaign import completed_retirement, CLEAN_FAILURES, BRANCH, WORKFLOW, PARENT, PILOT, PILOT_PARENT, PILOT_BRANCH, SELECTION, PLAN, SERIES, binding, checked, target
RELEASE=None
METRICS={'largest-contentful-paint','first-contentful-paint','total-blocking-time','speed-index','cumulative-layout-shift'}
TABLE='pagebench_staging_sitemap_template_v1_scores'
DDL=f"""CREATE TABLE {TABLE}(
 plan_sha256 TEXT NOT NULL,idx INTEGER NOT NULL,run_id TEXT NOT NULL,attempt INTEGER NOT NULL,
 report_sha256 TEXT NOT NULL,archive_sha256 TEXT NOT NULL,artifact_id TEXT NOT NULL,job_id TEXT NOT NULL,
 report_json TEXT NOT NULL,
 PRIMARY KEY(plan_sha256,idx),UNIQUE(run_id,attempt,idx)
) STRICT"""
def unique(pairs):
    d={}
    for k,v in pairs:checked(k not in d,'DUPLICATE_JSON');d[k]=v
    return d
def parse(raw):return json.loads(raw,object_pairs_hook=unique)
def hash_blob(x):return sha256(x).hexdigest()
def validate_report(r,b):
    return _validate_report(r,b,'Chrome/158.0.8127.36')

def _validate_report(r,b,product):
    checked(set(r)==set('binding settings score performance metrics observations uaProfile lighthouse chrome presentation markedPrefetch peak externalBytes brokerWaitUs traceSha256 traceBytes logSha256 clean'.split()),'REPORT_SCHEMA')
    checked(r['binding']==b and r['clean'] is True and r['settings']=='e4a216ffab10c3f9bbb8202197b5586edf92523c7ab7ef27d7b92cf7be7d8d84' and r['uaProfile']==[300,800,6] and
            r['chrome']==product and r['lighthouse']=='13.6.0','METHOD')
    checked(type(r['score']) is int and type(r['performance']) in (float,int) and 0<=r['performance']<=1 and r['score']==math.floor(r['performance']*100+.5),'SCORE')
    checked(set(r['metrics'])==METRICS and all(type(x) in (int,float) and math.isfinite(x) and x>=0 for x in r['metrics'].values()),'METRICS')
    checked(all(type(r[k]) is str and re.fullmatch('[a-f0-9]{64}',r[k]) for k in ('traceSha256','logSha256')),'TRACE')
    checked(all(type(r[k]) is int for k in ('markedPrefetch','peak','traceBytes','externalBytes','brokerWaitUs')) and
        1<=r['traceBytes']<=30*1024*1024 and 0<r['externalBytes']<=32*1024*1024 and r['brokerWaitUs']>=0,'BUDGET')
    obs=r['observations'];keys=set('pauses expected_fonts complete_fonts broker_operations local_images local_terminals local_rendered broker_acks broker_terminals observed_starts rum_refused'.split())
    checked(set(obs)==keys and all(type(x) is int and 0<=x<=400 for x in obs.values()) and
        obs['broker_operations']==obs['broker_acks']==obs['broker_terminals']==obs['pauses'] and 1<=r['peak']<=min(6,obs['pauses']) and
        obs['rum_refused'] in (0,1) and obs['local_images']==obs['local_rendered']==obs['local_terminals']<=16 and
        obs['observed_starts']==obs['broker_operations']+obs['local_images']+obs['rum_refused'] and
        0<=r['markedPrefetch']<=obs['pauses'] and obs['complete_fonts']==obs['expected_fonts']<=obs['pauses'],'NETWORK_COVERAGE')
    from campaign import pinned
    expected=json.loads(pinned('plans/headings.json','ad0d042df225bd24527f78c56379d04e37dd9055397314f403b8504d3d4fbf17'))['records'][b['index']]
    witness = dict(template=expected['kind'],locale=target(b['index'])['locale'] if b['index'] else 'en',heading=expected['heading_sha256'])
    calculators = {166:'DISCOUNT_1000_AT_0',170:'PERCENTAGE_1000_AT_0'}
    if product == 'Chrome/158.0.8127.107' and b['index'] in calculators:
        witness['calculator'] = calculators[b['index']]
    if product == 'Chrome/158.0.8127.107' and b['index'] == 194:
        witness['tool'] = 'PASSWORD_INITIAL_GENERATED'
    directories = {8:'FONT_DIRECTORY_CARDS',48:'IMAGE_EDITOR_TEXT_CARD',163:'MATH_RADIX_DIRECTORY_CARDS',176:'NETWORK_IP_CARDS',201:'TEXT_CONVERSION_CARDS',193:'SECURITY_PASSWORD_CARD',207:'UNICODE_CONVERTER_CARDS'}
    if product == 'Chrome/158.0.8127.107' and b['index'] in directories:
        witness['directory'] = directories[b['index']]
    checked(r['presentation']==witness,'WITNESS')
def official_rows(blob,meta,expected):
    contracts = {
        'pagebench-staging-sitemap-pilot-v1': (PILOT_BRANCH, PILOT_PARENT, PILOT),
        'pagebench-staging-sitemap-spin-diagnostic-v1': ('diag/sitemap-refused-style-once-20261201','e75f377e79da75e445dd000c3ca15fa805c12462',(1,)),
        'pagebench-staging-sitemap-ja-small-v1': ('diag/sitemap-ja-small-once-20261202','219ab06a997e45a383d9dba83d748064385073d9',(4,51,195,205)),
        'pagebench-staging-sitemap-ja-novel-text-v1': ('diag/sitemap-ja-novel-text-once-20261202','0205ff467500820c317bd9566d839fec4fac85d6',SELECTION),
    }
    return _official_rows(blob,meta,expected,contracts,SERIES,binding,validate_report)

def _official_rows(blob,meta,expected,contracts,series,bind,validate):
    checked(meta.get('namespace') in contracts, 'OFFICIAL')
    branch, parent, selection = contracts[meta['namespace']]
    # expected must be a separately authenticated official run/job/artifact release pin.
    checked(meta==expected and meta['repoId']==1461221435 and meta['attempt']==1 and
        meta['repo']=='sakutakajp/pagebench' and meta['ref']=='refs/heads/'+branch and meta['workflow']==WORKFLOW and
        meta['parent']==parent and meta['event']=='push' and meta['jobName']=='staging' and
        meta['gates'] in (['closed4','jit','pilot','publish'],['closed4','jit','pilot-failed','publish']) and
        meta['conclusion']==('success' if meta['gates'][2]=='pilot' else 'failure') and
        meta['digest']==hash_blob(blob) and meta['size']==len(blob)<=200000 and re.fullmatch(r'[a-f0-9]{40}',meta['sha']) and
        all(type(meta[k]) is str and re.fullmatch(r'[1-9][0-9]{0,18}',meta[k]) for k in ('run','job','id')),'OFFICIAL')
    with ZipFile(io.BytesIO(blob)) as z:
        files=z.infolist();names=[m.filename for m in files];req={'coverage.json',*(f'{i:03d}-1.json' for i in selection)}
        checked(len(names)==len(set(names)) and 'coverage.json' in names and set(names)<=req and all(0<m.file_size<=(131072 if m.filename=='coverage.json' else 16384) and not m.flag_bits&1 and m.compress_type in (ZIP_STORED,ZIP_DEFLATED) for m in files),'MEMBERS')
        cover=parse(z.read('coverage.json'));checked(set(cover)=={'plan','series','run','head','outcomes'} and cover['plan']==PLAN and cover['series']==series and cover['head']==meta['sha'] and cover['run']==meta['run'] and len(cover['outcomes'])==len(selection),'COVERAGE')
        outcomes=cover['outcomes']
        checked(all(isinstance(o,dict) and o.get('index')==i and o.get('state') in
            ('SCORED_AWAITING_OFFICIAL','REDIRECT_ONLY','FAILED','UNCERTAIN','UNATTEMPTED') for i,o in zip(selection,outcomes)),'OUTCOME')
        stopped=False
        for o in outcomes:
            checked(not stopped or o['state']=='UNATTEMPTED','NON_SERIAL')
            if selection != PILOT and len(selection)>1:
                if o['state']=='UNATTEMPTED':
                    checked(set(o)=={'index','state','reason'} and o['reason'] in ('RETIREMENT_HOLD','DEADLINE'),'UNATTEMPTED')
                if o['state']=='REDIRECT_ONLY':
                    red=o.get('redirect')
                    checked(isinstance(red,dict) and set(red)=={'status','source','destination','measured','relation'}
                        and red['source']==o['index'] and red['status'] in (301,302,303,307,308)
                        and red['measured'] is False,'REDIRECT')
                    dest=red['destination']
                    if red['relation'] in ('SAME_ORIGIN_MEMBER','SELF'):
                        checked(type(dest) is int and 0<=dest<213 and (dest==o['index'])==(red['relation']=='SELF'),'REDIRECT')
                    else:
                        checked(red['relation'] in ('OFF_ORIGIN','OUTSIDE_EXACT_PLAN','UNPROVEN') and dest is None,'REDIRECT')
            clean_refusal=o['state']=='FAILED' and o.get('first') in CLEAN_FAILURES and o.get('clean') is True and o.get('unitCollected') is True and o.get('rootRemoved') is True
            if selection != PILOT:
                clean_refusal = clean_refusal and completed_retirement(o)
            if o['state']!='SCORED_AWAITING_OFFICIAL' and not clean_refusal:stopped=True
        scored=[o['index'] for o in outcomes if o['state']=='SCORED_AWAITING_OFFICIAL']
        checked(set(names)=={'coverage.json',*(f'{i:03d}-1.json' for i in scored)} and
                (len(scored)==len(selection))==(meta['conclusion']=='success'),'COVERAGE')
        rows=[]
        for ix,out in zip(selection,cover['outcomes']):
            if ix not in scored:continue
            raw=z.read(f'{ix:03d}-1.json');sha=hash_blob(raw);r=parse(raw)
            expected_outcome = dict(index=ix,state='SCORED_AWAITING_OFFICIAL',report=sha,clean=True)
            if selection != PILOT:
                checked(completed_retirement(out), 'RETIREMENT')
                expected_outcome['retirement'] = out['retirement']
            checked(out==expected_outcome,'OUTCOME')
            validate(r,bind(ix,meta['run'],meta['sha']))
            rows.append((PLAN,ix,meta['run'],1,sha,meta['digest'],meta['id'],meta['job'],raw.decode()))
    return rows
# One row per statement, including a full read before any insert and a separate readback.
COLUMNS = 'plan_sha256,idx,run_id,attempt,report_sha256,archive_sha256,artifact_id,job_id,report_json'
SCHEMA_READ = 'SELECT sql FROM sqlite_schema WHERE type=? AND name=?'
ROW_READ = f'SELECT {COLUMNS} FROM {TABLE} WHERE plan_sha256=? AND idx=?'
INSERT_ONE = f'INSERT INTO {TABLE}({COLUMNS}) VALUES(?,?,?,?,?,?,?,?,?)'


def record(db,v):
    old=db.execute(ROW_READ,v[:2]).fetchall()
    if old:checked(old==[v],'CONFLICT')
    else:db.execute(INSERT_ONE,v)
def readback(db,v):
    row=db.execute(ROW_READ,v[:2]).fetchall()
    checked(row==[v] and hash_blob(row[0][-1].encode())==v[4],'READBACK')
    return parse(row[0][-1])['score']
