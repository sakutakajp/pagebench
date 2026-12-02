"""Pinned standard-host entry. Each staging page and HTTPS broker are fresh subprocesses."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import campaign as c

def scope(service):
    service.HERE=HERE;service.DIR='tools/sitemap-series/'
    service.BRANCH=c.BRANCH;service.PARENT=c.PARENT;service.SUBJECT=c.SUBJECT;service.WF=c.WORKFLOW

def private(path,body):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_EXCL|os.O_CREAT|os.O_NOFOLLOW,0o600),'wb') as f:
        f.write(body);f.flush();os.fsync(f.fileno())

def data(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def native_module():
    sys.path.insert(0,str(HERE/'native'));import cold
    return cold

def public_denials(t, index, labels):
    denials=[]
    routes={'DOCUMENT','UNKNOWN','OTHER_ORIGIN'}|{a+'_'+b for a in ('STAGING','IMAGE','CLOUDFLARE')
        for b in ('BEACON','BEACON_SUBPATH','CONTENT_QUERY','OTHER_API','NUXT_ASSET','FONT','SCRIPT_OR_STYLE','IMAGE_ASSET','OTHER_PATH')}
    from pair_scope import CANDIDATES, public
    for d in t.get('denials',[])[:801]:
        reason=d.get('reason')
        denials.append({'reason':reason if reason in labels else 'OTHER',
           'route':d.get('route') if d.get('route') in routes else 'UNKNOWN',
           'pathRef':d.get('pathRef') if re.fullmatch('P[0-9]{3}',str(d.get('pathRef'))) else 'UNKNOWN',
           'resource':d.get('type') if d.get('type') in ('Document','Script','Stylesheet','Font','XHR','Fetch','Image','Other') else 'OTHER',
           'candidate':d.get('candidate') if type(d.get('candidate')) is str and d['candidate'] in CANDIDATES else 'OTHER',
           'phase':{'CLEANUP_DISPOSITION':'CLEANUP','REVOKED_OBSERVATION':'REVOKED','REFUSAL':'REFUSAL'}.get(d.get('phase'),'UNKNOWN')})
        if (len(denials) == 1 and index == 1 and reason == 'ORIGIN' and d.get('phase') == 'REFUSAL'
                and denials[0]['resource'] == 'Stylesheet' and denials[0]['route'] == 'OTHER_ORIGIN'):
            bucket = d.get('destinationClass')
            if bucket in ('HTTPS_GOOGLE_FONTS_API_CSS2', 'OTHER'):
                denials[0]['destinationClass'] = bucket
        if (index == 170 and len(denials)==1 and reason=='SCOPE' and d.get('phase')=='REFUSAL'
                and d.get('route')=='STAGING_IMAGE_ASSET' and d.get('type')=='Image'):
            from pair_scope import public_image
            image = public_image(t.get('imageScope'))
            if image is not None:
                denials[0]['imageScope'] = image
        if len(denials)==1 and reason=='PY_PAIR_SCOPE' and d.get('phase')=='REFUSAL':
            evidence = public(d.get('pairScope'))
            if evidence:
                denials[0]['pairScope'] = evidence
    return denials


def denial_ledger(rows):
    # Preserve every observed row in order while listing each known identity only once.
    paths, classes, order = {}, {}, []
    for row in rows:
        path = (row['pathRef'],row['candidate'])
        kind = (row['phase'],row['reason'],row['route'],row['resource'])
        order.append((paths.setdefault(path,len(paths)),classes.setdefault(kind,len(classes))))
    return dict(paths=list(paths),classes=list(classes),events=order)


def proof(row,w):
    t=row['producer'];u=row['shutdown'];refused=w.refused()
    c.checked(all(row.get(k) is True for k in ('inside_boundary','page_bound','rendered','campaignGlyphs',
      'trace_closed','clean_protocol','unit_collected','root_removed','source_closed','source_removed')) and
      all(u.get(k) is True for k in ('disposeAck','contextsEmpty','inventoryEmpty','rootSelf','ack','eof')) and
      row['unit_exit']=='CLEAN' and t['scoreInputState']=='RESTORED_AFTER_EOF' and t['brokerClosed'] is True and
      row['binary']==w.expected_binary and row['chrome']==c.PROFILE['product'] and row['trace_bytes']>0 and
      row['paths']==dict(fixed=refused,redacted=0,missing=0) and row['cdp_denied']==refused and not t['denials'] and w.rum_ok() and
      0<t['http']==t['ack']==t['finished']==row['reads']<=400 and 1<=t['peak']<=6,'CLEANUP')
    return refused

def trusted_dir(run):
    c.checked(re.fullmatch(r'[1-9][0-9]{0,14}',run) is not None,'RUN')
    return Path(os.environ['RUNNER_TEMP'])/('pagebench-staging-'+run)

def command_page(index,mode):
    c.checked(index in c.SELECTION,'PILOT_INDEX')
    cold=native_module()
    c.checked(cold.DOC==c.target(index)['target'] and cold.INDEX==index,'DOC')
    if mode=='--inspect-page':
        c.checked(Path(sys.modules["protocol"].__file__).resolve()==HERE.parent/"loading-lifetime/protocol.py" and Path(sys.modules["accounting"].__file__).resolve()==HERE/"native/accounting.py" and Path(sys.modules["notice"].__file__).resolve()==HERE/"native/notice.py","CONTROLLER_IMPORT")
        for name in ('measure','stage_config','history_page','module_page','rum','local_headers','notice','accounting','seal'):
            c.checked(sys.modules[name].DOC==cold.DOC,'DOC_IMPORT')
        return {'integration':'EXACT_DOCUMENT_BOUND','index':index}
    from signed_runtime import configure
    configure(cold.prior)
    svc=cold.prior.service;scope(svc)
    svc.admission()
    g=cold.prior.identity();directory=trusted_dir(g['run'])
    bind=c.signed_binding(index,g['run'],g['head'])
    closed_record={**g,'pairWitness':'OTHER_FETCH','inlineControl':'CLOSED_JA_FONT_ROLES_AND_ENDPOINT'}
    current=json.loads((directory/'jit.json').read_bytes())
    issued=current.pop('issued',None)
    c.checked(current==closed_record==json.loads((directory/'closed.json').read_bytes()) and
              (directory/'consumed').read_bytes()==b'1' and type(issued) is int and 0<=time.time()*1000-issued<=17*60000,'JIT')
    lease=json.loads((directory/f'lease-{index}').read_bytes())
    c.checked(set(lease)=={'binding','issued','closed','jit'} and lease['binding']==bind and lease['closed'] is True and
              lease['jit'] is True and type(lease['issued']) is int and 0<=time.time()-lease['issued']<30,'LEASE')
    private(directory/f'consumed-{index}',data(bind))
    brokergrant={**g,'index':index,'plan':c.PLAN,'binary':cold.prior.BINARY,'pairWitness':'OTHER_FETCH',
                 'moduleWitness':'DYNAMIC_LITERAL_LOADED','endpointWitness':'CLOSED_JA_FONT_ROLES_AND_ENDPOINT'}
    cold.ScopedBroker.grant=brokergrant
    if 'PB_SEALED_OWNER_CHECK' in os.environ:
        c.checked(os.environ['PB_SEALED_OWNER_CHECK']=='1','SEALED_TEST_MODE')
        # No writable input descriptor survives exec. Even successful admission has
        # only bind and close available. This branch cannot build a root or get a score.
        r,w=os.pipe()
        with os.fdopen(w,'wb') as fd:fd.write(data(brokergrant))
        rd,wr=os.pipe()
        with os.fdopen(wr,'wb') as fd:
            fd.write(b'{"op":"bind","frame":"t","session":"s","loader":"l","witness":"OTHER_FETCH"}\n{"op":"close"}\n')
        with os.fdopen(r,'rb') as grant_fd, os.fdopen(rd,'rb') as source:
            child=subprocess.run([shutil.which('node'),str(HERE/'broker.mjs')],stdin=source,pass_fds=(grant_fd.fileno(),),
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=10,cwd='/',
                env={'PATH':'/usr/bin:/bin','LANG':'C','PB_GRANT_FD':str(grant_fd.fileno()),'PB_RUN':g['run'],'PB_HEAD':g['head']})
        expected=[{'ready':True},{'closed':True,'ops':0,'bytes':0,'peak':0,'httpPeak':0,'queued':0,'resumed':0,'queueWaitUs':0}]
        c.checked(child.returncode==0 and len(child.stdout)<512 and child.stdout.endswith(b'\0') and
                  [json.loads(packet) for packet in child.stdout[:-1].split(b'\0')]==expected,'BROKER_OWNER')
        return dict(index=index,sealed=True,operations=0)
    from unit_evidence import UNIT, UnitWatch, verified_wait
    c.checked(svc.UNIT==UNIT,'PROCESS_BARRIER')
    watch=UnitWatch()
    unit=None
    row=svc.receipt();holders=[]
    def create(*args):
        page=cold.ColdPage(*args);page.witness='OTHER_FETCH';page.expected_binary=cold.prior.BINARY
        watch.manager=page.child;page.unit_watch=watch
        holders.append(page);return page
    svc.Wire=create
    barrier=False
    try:
        timeout=None
        try:
            svc.exercise(row)
        except subprocess.TimeoutExpired as exc:
            timeout=exc
            raise
        finally:
            unit=watch.snapshot(row,timeout)
        c.checked(verified_wait(unit),'CLEANUP')
        w=holders[0];refused=proof(row,w);cold.confirm_notice(row);barrier=True
        art=w.artifacts;result=cold.audit_artifacts(art, dict(profile=c.PROFILE["series"],product=row["chrome"],binary=row["binary"]))
        t=row['producer'];obs=result['observations']
        c.checked(obs['broker_operations']==obs['broker_acks']==obs['broker_terminals']==t['http'] and
                  obs['rum_refused']==refused and obs['observed_starts']==len(w.resources)+len(w.local)+refused<=400 and
                  result['version']=='13.6.0' and result['settingsDigest']=='e4a216ffab10c3f9bbb8202197b5586edf92523c7ab7ef27d7b92cf7be7d8d84' and
                  result.get('browserProof')==c.IDENTITY and result['traceFrameMatched'] is True and result['profile']==c.PROFILE['series'],'AUDIT_BOUNDARY')
        record=dict(binding=bind,settings=result['settingsDigest'],score=int(100*result['performance']+.5),
          performance=result['performance'],metrics=result['metrics'],observations=obs,
          uaProfile=[300,800,6],lighthouse=result['version'],chrome=row['chrome'],presentation=result['presentation'],
          markedPrefetch=t['marked'],peak=t['peak'],externalBytes=t['externalBytes'],brokerWaitUs=t['brokerWaitUs'],
          traceSha256=t['traceDigest'],traceBytes=row['trace_bytes'],logSha256=c.digest(data(art['log'])),clean=True)
        raw=data(record);c.checked(len(raw)<=16384,'REPORT_SIZE')
        outcome=dict(index=index,state='SCORED_AWAITING_OFFICIAL',report=c.digest(raw),clean=True,
                     retirement=c.retirement_facts(row))
        c.checked(c.completed_retirement(outcome),'CLEANUP')
        private(directory/'pending'/f'{index:03d}-1.json',raw)
        return dict(outcome,unitEvidence=unit)
    except Exception as exc:
        # A partial navigation cannot qualify as a score. Even an observed redirect is
        # not followed. Unknown process/protocol cleanliness stops all further starts.
        t=row.get('producer') or {}
        labels={'HTML_HEADING','HTML_LOCALE','HTML_CANONICAL','REDIRECT','HTTP_STATUS','RENDER_WITNESS','RENDER_GLYPHS',
                'DOCUMENT_SOURCE','DOCUMENT_DELIVERY','FONT_ROLE','AUDIT_BOUNDARY','TRACE_BIND','LH_REPORT','LH_ENGINE'}
        label=str(exc) if isinstance(exc,(cold.Stop,ValueError)) and str(exc) in labels|cold.prior.STOPS else 'UNKNOWN'
        denials=public_denials(t, index, labels|cold.prior.STOPS)
        return dict(index=index,state='REDIRECT_ONLY' if 'redirect' in t else 'FAILED',first=label,redirect=t.get('redirect'),
              retirement=c.retirement_facts(row),unitEvidence=unit,denials=denials[:1],denialLedger=denial_ledger(denials),
              projectedCount=len(denials),denialCount=len(t.get('denials',[])),coverage='OBSERVED_ONLY',unitCollected=row.get('unit_collected') is True,rootRemoved=row.get('root_removed') is True,clean=barrier and label in c.CLEAN_FAILURES)

def pilot():
    from native_closed import producer
    scope(producer.service);producer.service.admission()
    g=producer.identity()
    from resume import history, select
    selection=select(history(),c.SELECTION,g['run'])
    d=trusted_dir(g['run']);producer.use_once(d,g)
    reports=d/'reports';reports.mkdir(mode=0o700)
    pending=d/'pending';pending.mkdir(mode=0o700)
    from coordinator import open_ledger,batch
    db=open_ledger(d/"campaign.sqlite")
    def launch(index,number):
        c.checked(number==1,"PILOT_ATTEMPT")
        b=c.signed_binding(index,g['run'],g['head'])
        private(d/f'lease-{index}',data(dict(binding=b,issued=int(time.time()),closed=True,jit=True)))
        # Credentials are never inherited by the per-page process. Node receives a further reduced env.
        keys=('PATH','HOME','LANG','RUNNER_TEMP','GITHUB_EVENT_PATH','GITHUB_REPOSITORY','GITHUB_ACTIONS','GITHUB_REF','GITHUB_RUN_ATTEMPT','GITHUB_EVENT_NAME','GITHUB_SHA','GITHUB_RUN_ID','GITHUB_JOB','PB_HOSTED','RUNNER_OS','RUNNER_ARCH')
        env={k:os.environ[k] for k in keys if k in os.environ}
        try:
            x=subprocess.run(['/usr/bin/python3','-I','-B','tools/sitemap-series/runner.py','--page',str(index)],
                     env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=150,close_fds=True)
            c.checked(x.returncode==0 and 0<len(x.stdout)<=65536,'CHILD')
            receipt=json.loads(x.stdout);c.checked(receipt.get('index')==index,'CHILD')
            from unit_evidence import public, verified_wait
            unit=public(receipt.pop('unitEvidence',None))
            print(json.dumps(dict(index=index,unitEvidence=unit),separators=(',',':')),flush=True)
            if receipt.get('clean') is True:
                c.checked(verified_wait(unit),'CHILD_REPORT')
            if receipt.get('state')!='SCORED_AWAITING_OFFICIAL':
                receipt['unitEvidence']=unit
            else:
                name=f'{index:03d}-1.json'
                body=(pending/name).read_bytes()
                c.checked(c.completed_retirement(receipt) and len(body)<=16384 and c.digest(body)==receipt.get('report'),'CHILD_REPORT')
                private(reports/name,body)
        except subprocess.TimeoutExpired:
            receipt={'index':index,'state':'UNCERTAIN','first':'PAGE_TIMEOUT','clean':False}
        except (ValueError,OSError):
            receipt={'index':index,'state':'UNCERTAIN','first':'CHILD','clean':False}
        private(d/f'outcome-{index}',data(receipt))
        return receipt
    try:summary=batch(db,selection,g['run'],launch,time.monotonic()+17*60,explain=True)
    finally:db.close()
    private(reports/'coverage.json',data(dict(plan=c.PLAN,series=c.PROFILE['series'],run=g['run'],head=g['head'],outcomes=summary)))
    print(json.dumps(summary,separators=(',',':')),flush=True)
    return 0 if all(r['state']=='SCORED_AWAITING_OFFICIAL' for r in summary) else 1

def main():
    args=sys.argv[1:]
    if args==['--closed']:
        import native_closed
        return native_closed.main()
    if args==['--pilot']:return pilot()
    if len(args)==2 and args[0] in ('--inspect-page','--page') and re.fullmatch(r'0|[1-9][0-9]{0,2}',args[1]):
        print(json.dumps(command_page(int(args[1]),args[0]),separators=(',',':')));return 0
    return 1
if __name__=='__main__':
    try:sys.exit(main())
    except Exception:print('{"status":"ENTRY_STOP"}');sys.exit(1)
