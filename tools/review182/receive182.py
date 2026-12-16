"""Old Codex verifies an official ZIP against its own prior reservation. No DB client."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import time
import zipfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from policy import PLAN, REPO_ID, SERIES, allocation, official, positive, reservation as fixed_reservation, check_refs, require
from operator182 import Cli
from local182 import control_checkout
from policy import bind_worker, canonical

NAMESPACE='pagebench-staging-speed213-v3'
GATES=['Check campaign authorization','Restore the reviewed worker payload','Attach the reviewed admission check',
       'Regexp initial display controls','Independent document and speed controls','Closed exit observation controls','Marker-free navigation controls','Isolated navigation and current document controls','Native closed proof','Consume campaign admission','Measure the exact staging shard sequentially',
       'Publish bounded pilot coverage and individual sealed reports']


from policy import ROUTES,page_note
GATES=GATES[:-1]+[GATES[-1]+' '+str(i) for i,u in ROUTES]

def verify_job(api,note,run,job,archives,now,*,ticket):
    require(len(archives)==len(ROUTES),'COUNT')
    pages=[verify(api,note,run,job,k,v,now,ticket=ticket) for k,v in archives.items()]
    pages.sort(key=lambda x:x['reservation']['ordinal'])
    require([r['page'] for r in pages]==list(dict(ROUTES)),'PAGE_SET')
    return dict(run=run,job=job,attempt=1,head=note['head'],series=note['resultSeries'],
                ticket=ticket,reservation=note,pages=pages,stored=False)

def verify(api,reservation,run,job_id,artifact_id,blob,now,*,ticket):
    require(all(positive(n) for n in (run,job_id,artifact_id)) and 0<len(blob)<=200000,'ARTIFACT_INPUT')
    control_checkout(reservation['head'])
    note=fixed_reservation(reservation['head'])
    check_refs(api,note,published=True)
    require(canonical(note)==canonical(reservation),'INDEPENDENT_RESERVATION')
    allocation(api,run)
    row=official(api,run,note,now,finished=True)
    from policy import check_ticket, instant
    check_ticket(note,ticket,instant(row['created_at']))
    require(row['conclusion']=='success' and now<note['until'],'SCORE_RUN')
    jobs=api(f'actions/runs/{run}/attempts/1/jobs?per_page=100')
    require(jobs['total_count']==len(jobs['jobs'])==1,'JOB_COUNT')
    job=jobs['jobs'][0]
    require(job['id']==job_id and job['head_sha']==note['head'] and job['run_id']==run and job['run_attempt']==1
            and job['name']=='staging' and job['conclusion']=='success' and job['status']=='completed','JOB')
    steps=[(s['name'],s['conclusion']) for s in job['steps'] if s['name'] in GATES]
    require(steps==[(name,'success') for name in GATES],'REQUIRED_STEPS')
    artifacts=api(f'actions/runs/{run}/artifacts?per_page=100')
    items=artifacts['artifacts']
    mapping={NAMESPACE+'-'+str(i):i for i,u in ROUTES}
    require(artifacts['total_count']==len(items)==len({a['id'] for a in items})==len(mapping) and
            {a['name'] for a in items}==set(mapping),'ARTIFACT_COUNT')
    a,=[item for item in items if item['id']==artifact_id]
    idx=mapping[a['name']]
    page=page_note(note,idx)
    digest=hashlib.sha256(canonical(page)).hexdigest()
    filename=f'{idx:03d}-1.json'
    sha=hashlib.sha256(blob).hexdigest()
    leg=a['workflow_run']
    require(a['id']==artifact_id and a['expired'] is False and a['size_in_bytes']==len(blob)
            and a['digest']=='sha256:'+sha and leg['id']==run and leg['head_sha']==note['head']
            and leg['repository_id']==leg['head_repository_id']==REPO_ID and leg['head_branch']==note['ref'].removeprefix('refs/heads/'),'ARTIFACT')
    # Use the independently restored, byte-pinned original validator and row contract.
    bind_worker(note)
    sys.path.insert(0,str(Path.cwd()/'tools/sitemap-series'))
    import campaign, signed_store
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        members=z.infolist()
        require(len(members)==len({m.filename for m in members}) and {m.filename for m in members} in ({'coverage.json',filename},{'coverage.json'}) and
                all(m.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) and not m.flag_bits&1
                and 0<m.file_size<=(16384 if m.filename==filename else 131072) for m in members),'ARCHIVE')
        raw=z.read(filename) if filename in z.namelist() else None
        cover=signed_store.parse(z.read('coverage.json'))
    require(set(cover)=={'run','head','plan','series','outcomes','reservation','ordinal'} and cover['reservation']==digest and cover['ordinal']==page['ordinal'] and cover['run']==str(run) and
            cover['head']==note['head'] and cover['plan']==PLAN and cover['series']==note['resultSeries'] and len(cover['outcomes'])==1,'COVERAGE')
    o=cover['outcomes'][0]
    if raw is None:
        from serial_proof import allowed
        from unit_evidence import verified_wait,public
        require(o['state']=='FAILED' and o['index']==idx and allowed(o)
                and public(o['unitEvidence'])==o['unitEvidence'] and verified_wait(o['unitEvidence']),'NOT_CLEAN')
        return dict(reservation=page,series=note['resultSeries'],page=idx,url=page['url'],run=run,job=job_id,
                    artifact=artifact_id,attempt=1,head=note['head'],zipSha256=sha,reportSha256=None,
                    state='HELD',reason=o['first'],qualified=False,stored=False)
    report_sha=hashlib.sha256(raw).hexdigest()
    require(set(o)=={'index','state','clean','report','retirement'} and o['index']==idx and
            o['state']=='SCORED_AWAITING_OFFICIAL' and o['clean'] is True and
            campaign.completed_retirement(o) and o['report']==report_sha,'OUTCOME')
    binding=campaign.signed_binding(idx,str(run),note['head'])
    from independent.hosted_report import validate
    report=signed_store.parse(raw)
    validate(report,binding,digest)
    require(report['build']==note['build'] and raw==canonical(report) and report['settings']==note['method'] and
            report['binding']['target']==page['url'],'CANONICAL_REPORT')
    expected=dict(series=note['resultSeries'],build_sha=note['build'],plan_sha256=PLAN,
                  profile_sha256=note['profileDigest'],idx=idx,run_id=str(run),job_id=str(job_id),
                  attempt=1,head_sha=note['head'],reservation_sha256=report['reservationDigest'],
                  artifact_id=str(artifact_id),zip_sha256=sha,report_sha256=report_sha,report_json=raw.decode('utf-8'))
    return dict(expectedRow=expected,series=note['resultSeries'],page=idx,reservation=page,state='READBACK_REQUIRED',url=page['url'],run=run,job=job_id,artifact=artifact_id,
                attempt=1,head=note['head'],zipSha256=sha,reportSha256=report_sha,report=report,
                speed=report['score'],display=report['display'],operation=report['operation'],qualified=False,
                stored=False)



def check_readback(verified,rows):
    expected=verified['expectedRow']
    require(type(rows) is list and len(rows)==1 and canonical(rows[0])==canonical(expected),'READBACK_MISMATCH')
    raw=rows[0]['report_json'].encode('utf-8')
    require(hashlib.sha256(raw).hexdigest()==verified['reportSha256'] and raw==canonical(verified['report']),
            'READBACK_BYTES')
    return True


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('run','job','artifact'):
        p.add_argument(name,type=int)
    p.add_argument('archive',type=Path)
    p.add_argument('reservation',type=Path)
    p.add_argument('ticket',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    try:
        require(0<args.archive.stat().st_size<=200000,'ZIP_SIZE')
        from policy import canonical
        note_raw=args.reservation.read_bytes()
        note=json.loads(note_raw)
        require(note_raw==canonical(note),'RESERVATION_BYTES')
        ticket_raw=args.ticket.read_bytes()
        ticket=json.loads(ticket_raw)
        require(ticket_raw==canonical(ticket),'TICKET_BYTES')
        record=verify(Cli(),note,args.run,args.job,args.artifact,
                      args.archive.read_bytes(),time.time(),ticket=ticket)
        from local182 import create
        create(args.output,record)
        print('VERIFIED_INDEPENDENT_SPEED_ONLY')
    except Exception:
        print('PAGEBENCH_SERIAL_RECEIVER_HOLD',file=sys.stderr)
        sys.exit(2)
