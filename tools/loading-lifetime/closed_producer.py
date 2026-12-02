"""Two isolated invocations in one job. No scoring artifact exists on a failed gate."""
from pathlib import Path
import hashlib
import json
import math
import os
import re
import sys
import time

HERE=Path(__file__).resolve().parent.parent/"quoted-source"
sys.path.insert(0,str(HERE.parent/'blank-css'))
import closed
sys.path[:0]=[str(Path(__file__).resolve().parent),str(HERE.parent/"ja-font-roles"),str(HERE),str(HERE.parent/'brokered-staging')]
from measure import Broker,Measure
from burst import native_gate
from fixture_checks import QueueVisual
from passive_fixture import PassiveFixture
from local_measure import LocalMeasure,PercentFixture
from stage_single import auditor
from audit_entry import auditor as issuer_auditor
from authority import require
from runtime import Stop

from closed_projection import ProjectedMeasure
closed.collector.Measure=ProjectedMeasure

service=closed.service
service.HERE=HERE
service.DIR="tools/quoted-source/"
service.BRANCH="diag/quoted-source-ja-once-20261130"
service.PARENT="21b254963ffc0f61017eb1c37a894614cec0825a"
service.SUBJECT="measurement: verify the quoted SSR image source (20261130)"
service.WF=".github/workflows/quoted-source-ja-once-20261130.yml"
BINARY="08d5a3fba3197010b28113da201bd31a49b4439619dbf558f8040e4015c787bb"
SETTINGS="e4a216ffab10c3f9bbb8202197b5586edf92523c7ab7ef27d7b92cf7be7d8d84"
CHECKS="same_run_closed same_binary one_use_admission sandbox exact_scope request_policy egress_policy pause_limit shared_inflight_limit natural_prefetch denial_record_complete main_document visible_expected_page font_integrity trace_complete lhr_valid settings_verified physical_cleanup".split()
from pair_facts import PY_FAULTS, JS_FAULTS
STOPS={'FONT_ROLE','FONT_FILE','STYLE_DOCUMENT','STYLE_HINT','STYLE_MIME'}|closed.collector.LABELS|PY_FAULTS|JS_FAULTS|set("RUM_PROOF QUEUE_VISUAL LOCAL_OBSERVATION LOCAL_RENDER LOCAL_COMPLETION LOCAL_FIXTURE OP_TOTAL_LIMIT OP_ACTIVE_LIMIT FIRST_PREFETCH_PROOF BURST_PREFETCH_PROOF BURST_PROOF EXTRA_UNBOUND PAUSE_TOTAL REQUEST_TOTAL HALF_TIMEOUT HALF_MEMORY QUEUE_MEMORY QUEUE_DEADLINE PERMIT_DEADLINE PERMIT_STATE PAIR_MESSAGE DUPLICATE_MEMBER HEADER_DUPLICATE HEADER_SYNTAX HEADER_AUTHORITY HEADER_PURPOSE HEADER_SHAPE HEADER_COVERAGE ARGS READBACK JIT EXPIRED CONSUMED BIND VISIBLE REQUEST BODY METHOD REDIRECT MIME TLS HEADERS DNS STOPPED ORIGIN BEACON OWNER FRAME PAIR REPLAY LIMIT NAVIGATION CANCELLED BYTES RESPONSE_HEADERS ENCODING HTTP_STATUS HOP_HEADERS TRUNCATED REFERER UA UPGRADE TRANSPORT CONNECTION_LIMIT CREDENTIAL SCOPE CLEANUP NETWORK_GAP RESPONSE UNMATCHED BROKER_BIND BROKER_CLEANUP BROKER_IO BROKER_LIMIT PAGE_ERROR TRACE_BIND CLOSE_STATE CLOSE_UNSETTLED CLOSE_EVENT".split())
PROFILE_DIGEST=hashlib.sha256((HERE.parent/'ja-font-roles/profile.json').read_bytes()).hexdigest()

PRODUCT = "Chrome/158.0.8127.36"
IDENTITY = {}

def identity():
    run=os.environ.get('GITHUB_RUN_ID','')
    require(re.fullmatch('[1-9][0-9]{0,14}',run) and os.environ.get('GITHUB_JOB')=='staging','ADMISSION')
    return {'run':run,'head':os.environ['GITHUB_SHA'],'attempt':1,'job':'staging','closed':True,**IDENTITY}

def private_write(path,body):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as f:
        f.write(body);f.flush();os.fsync(f.fileno())
    require(path.read_bytes()==body,'READBACK')

def require_prefetch_views(views):
    require(views=={'network':'Other','fetch':'Fetch','pauseMarked':True},'FIRST_PREFETCH_PROOF')

def valid_closed(result):
    p,m=result['probe'],result['measurement']
    for row in (p,m):
        require(row['binary']==BINARY and row['chrome']==PRODUCT and
                all(row[k] is True for k in ('inside_boundary','page_bound','clean_protocol','unit_collected','root_removed'))
                and row['unit_exit']=='CLEAN' and row['shutdown']['eof'] and not any(row['paths'].values()),'PROCESS_BARRIER')
    require(p['renderer_sandbox'] and not p['reads'] and m['trace_closed'] and m['trace_bytes']>0 and
            m['reads']==m['acks']==m['finished']==m['terminals']==m['pauses']==5 and m.get('headerProjection')=={'pairs':5,'marked':1} and m['marked']==1 and m['custom_font']
            and m['source_closed'] and m['source_removed'] and closed.collector.valid_report(result['fixture']),'REPORT_BOUNDARY')

def use_once(directory,scope):
    require((directory/'closed.json').is_file() and (directory/'jit.json').is_file(),'JIT')
    closed_record=json.loads((directory/'closed.json').read_bytes())
    witness=closed_record.get('pairWitness')
    require(witness=='OTHER_FETCH' and closed_record=={**scope,'pairWitness':witness,'inlineControl':'CLOSED_JA_FONT_ROLES_AND_ENDPOINT'},'JIT')
    grant=json.loads((directory/'jit.json').read_bytes())
    issued=grant.pop('issued',None)
    require(grant==closed_record and type(issued) is int and 0<=time.time()*1000-issued<=30000,'JIT')
    try:private_write(directory/'consumed',b'1')
    except FileExistsError:raise Stop('CONSUMED') from None
    return witness

def audit_shutdown(row):
    # A separate offline check after service.exercise has returned. Only fixed bits cross.
    physical=('source_closed','source_removed','clean_protocol','unit_collected','root_removed')
    protocol=('disposeAck','contextsEmpty','inventoryEmpty','rootSelf','ack','eof')
    receipt={k:row.get(k) for k in physical}
    receipt.update({k:row['shutdown'].get(k) for k in protocol})
    receipt.update(unitExit=row.get('unit_exit'), brokerClosed=row['producer'].get('brokerClosed'),
                   cleanPaths=not any(row['paths'].values()), dispositions=row.get('cdp_denied'),
                   denials=len(row['producer']['denials']))
    require(auditor('--finish',receipt)=={'clean':True},'PROCESS_BARRIER')

def artifact(row,report,art,scope):
    t=row['producer'];o=report['observations'];n=o['pauses']
    local=t.get('localCounts',{})
    require(set(o)==set("pauses expected_fonts complete_fonts broker_operations local_images local_terminals local_rendered broker_acks broker_terminals observed_starts rum_refused rum_fail_writes rum_fail_acks rum_failed_terminals rum_broker_ops rum_http_responses".split()) and all(type(x) is int and 0<=x<=400 for x in o.values()),'REPORT_BOUNDARY')
    require(type(o.get('local_images')) is int and 0<=o['local_images']<=16
            and local==dict.fromkeys(('starts','markers','responses','terminals','rendered'),o['local_images'])
            and o['local_terminals']==o['local_rendered']==o['local_images'] and o['broker_acks']==o['broker_terminals']==n
            and o['broker_operations']==n and o['observed_starts']==n+o['local_images']+1<=400
            and all(type(o.get(k)) is int and o[k]==v for k,v in {'rum_refused':1,'rum_fail_writes':1,'rum_fail_acks':1,'rum_failed_terminals':1,'rum_broker_ops':0,'rum_http_responses':0}.items()),'REPORT_BOUNDARY')
    require(all(row[k] is True for k in ('inside_boundary','page_bound','rendered','custom_font','trace_closed',
            'clean_protocol','unit_collected','root_removed','source_closed','source_removed')) and row['unit_exit']=='CLEAN'
            and row['shutdown']['eof'] and row['binary']==BINARY and row['chrome']==PRODUCT
            and row['trace_bytes']>0 and row['paths']=={'fixed':1,'redacted':0,'missing':0} and row['cdp_denied']==1
            and t.get('rumCounts')==dict(start=1,pause=1,ack=1,terminal=1) and t.get('endpointProof')=='OWNED_EXACT_ENDPOINT_FAILURE'
            and t['brokerClosed'] and t['denials']==[] and t['http']==t['ack']==t['finished']==row['reads']==n and row['pauses']==n+1
            and 1<=n<=400 and 1<=t['peak']<=6 and 1<=o['complete_fonts']==o['expected_fonts']<=n
            and report['version']=='13.6.0' and report['traceFrameMatched'] and report['settingsDigest']==SETTINGS
            and report['profile']=='STAGING_BROKERED_MOBILE_SIMULATED_JA_FONT_ROLES_V2'
            and (report['rttMs'],report['throughputKbps'],report['cpuSlowdownMultiplier'])==(300,800,6),'REPORT_BOUNDARY')
    require(t.get('pageContent')=='ORIGINAL_VISIBLE' and t.get('fontPresentation')==dict(result='STAGE_VERIFIED',heading=True,customSamples=3,deliveredSamples=3)
            and o['complete_fonts']>=3 and report.get('fontRoles')=='STAGE_VERIFIED','REPORT_BOUNDARY')
    metric={'first-contentful-paint':'fcp_ms','largest-contentful-paint':'lcp_ms','speed-index':'speed_index_ms',
            'total-blocking-time':'tbt_ms','cumulative-layout-shift':'cls'}
    score=report['performance']
    require(type(score) in (int,float) and 0<=score<=1 and set(report['metrics'])==set(metric)
            and all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in report['metrics'].values()),'LH_METRIC')
    return dict(repository='sakutakajp/pagebench',target='STAGING_JA',method='STAGING_BROKERED_MOBILE_SIMULATED_JA_FONT_ROLES_V2',
                kind='PAGEBENCH_CLI_STAGED_JA_FONT_ROLES_V2',attempt=1,run_id=scope['run'],job_key=scope['job'],head_sha=scope['head'],
                measured_utc=art['fetchTime'],performance_raw=score,performance_100=math.floor(score*100+.5),
                metrics={metric[k]:v for k,v in report['metrics'].items()},checks={k:'PASS' for k in CHECKS},
                observations=dict(main_navigations=1,main_http=200,**o,peak_inflight=t['peak'],refusals=1,browser_pauses=n+1,unexplained_refusals=0,pending=0,unaccounted=0),
                font_presentation='JA_SYSTEM_HEADING_AND_THREE_DELIVERED_FONT_SAMPLES_V1',condition='EXACT_ENDPOINT_POST_BLOCKED_V1',issuer_identity='NOT_ATTESTED',
                scenario_sha256=PROFILE_DIGEST,settings_sha256=SETTINGS,lighthouse=report['version'],chrome=row['chrome'],chrome_sha256=BINARY,
                trace_sha256=t['traceDigest'],trace_bytes=row['trace_bytes'],upstream_bytes=t['externalBytes'],
                broker_wait_us_sum=t['brokerWaitUs'],marked_prefetch=t['marked'],revision_status='UNKNOWN',revision=None)

def fixture_receipt(row,status):
    # All names are fixed in the controller. No Chrome payload is copied here.
    exit_class=row.get('unit_exit')
    unit_exits=('CLEAN','FAILURE','EXEC','CHROOT','GROUP','USER','NETWORK','NAMESPACE','SECCOMP','OTHER','UNOBSERVED')
    return dict(result=status,returned=row.get('serviceReturned'),checks=row.get('fixtureChecks'),
                finishVerified=row.get('finishVerified'),managerWaitStatus=row.get('managerWaitStatus'),
                unitExit=exit_class if exit_class in unit_exits else 'UNKNOWN')

def main(native_failure=None):
    row=None;closed_proof=None;status='UNKNOWN';phase='ADMISSION'
    first_closed_fault=None;fixtures={}
    try:
        require(len(sys.argv)==2 and sys.argv[1] in ('--closed','--staging'),'ARGS')
        service.admission();scope=identity();directory=Path(os.environ['RUNNER_TEMP'])/('pagebench-staging-'+scope['run'])
        if sys.argv[1]=='--closed':
            directory.mkdir(mode=0o700);phase='CLOSED_NATIVE';result={}
            checkpoint = "COLLECT"
            closed.collector.collect(result)
            checkpoint = "VALIDATE"
            valid_closed(result)
            m=result['measurement'];closed_proof={'rendererSandbox':True,'sameBinary':True,'reads':m['reads'],'acks':m['acks'],
                'terminals':m['terminals'],'prefetch':m['marked'],'customGlyphs':m['custom_font'],'traceBytes':m['trace_bytes'],'bothClean':True,'headerProjection':m['headerProjection']}
            phase='CLOSED_QUEUE'
            views=m['prefetchViews'];closed_proof['prefetchViews']=views
            require_prefetch_views(views)
            row=service.receipt()
            try:
                closed_proof['burst']=native_gate(service,BINARY,row,'OTHER_FETCH')
            except QueueVisual:
                # Every nonvisual bit and both explicit visual results were checked.
                # Independent finish verifier must confirm revocation and physical exit.
                require(row.get('serviceReturned') is True,'PROCESS_BARRIER')
                first_closed_fault={'phase':phase,'status':'QUEUE_VISUAL'}
                row['finishVerified']=False
                audit_shutdown(row)
                row['finishVerified']=True
            fixtures[phase]=fixture_receipt(row,'QUEUE_VISUAL' if first_closed_fault else 'PASS')
            row=None
            phase='CLOSED_INLINE'
            row=service.receipt()
            native_gate(service,BINARY,row,'OTHER_FETCH',PassiveFixture)
            closed_proof['inline']=row['producer']['localObservation']
            closed_proof['constantHeaderView']=row['producer'].get('constantHeaderView')
            local=closed_proof['inline']
            require(type(local.get('cacheMarkers')) is int and local['cacheMarkers'] in (0,1)
                    and local==dict(starts=1,cacheMarkers=local['cacheMarkers'],responses=1,terminals=1,
                                    source='FIRST_HTML_EXACT_FIXTURE_BYTES',pixels='MATCH',brokerOperations=0,dispositions=0),
                    'LOCAL_FIXTURE')
            fixtures[phase]=fixture_receipt(row,'PASS')
            phase='CLOSED_PERCENT'
            row=service.receipt()
            native_gate(service,BINARY,row,'OTHER_FETCH',PercentFixture)
            from fourth import finish
            percent=row['producer'].get('joinedProof')
            require(percent==dict(local=1,network=18,starts=20,fixtureRGBA=True,actualLighthouse=True),'LOCAL_COMPLETION')
            row['finishVerified']=False
            finish(row)
            row['finishVerified']=True
            require(row['producer'].get('pixelResult')=='MATCH','LOCAL_RENDER')
            require(row['producer'].get('sourceForm')=='QUOTED_HTML_REF','LOCAL_COMPLETION')
            closed_proof['percentSource']='QUOTED_HTML_REF'
            closed_proof['percentPixels']='NATIVE_SIZE_TWO_COLORS_MATCH'
            closed_proof['percent']=percent
            require(row['producer'].get('endpointProof')=='OWNED_EXACT_ENDPOINT_FAILURE','LOCAL_COMPLETION')
            closed_proof['endpointProof']=row['producer']['endpointProof']
            closed_proof['rumCondition']=row['producer']['rumCondition']
            closed_proof['rumCounts']=row['producer']['rumCounts']
            closed_proof['rumBrokerOperations']=closed_proof['rumResponses']=0
            closed_proof['percentHeaderView']=row['producer']['localHeaderView']
            fixtures[phase]=fixture_receipt(row,'PASS')
            row=None
            if first_closed_fault:
                phase=first_closed_fault['phase']
                raise Stop('QUEUE_VISUAL')
            require(fixtures['CLOSED_PERCENT'].get('moduleFixture')=='DYNAMIC_LITERAL_LOADED','LOCAL_FIXTURE')
            scope['inlineControl']='CLOSED_JA_FONT_ROLES_AND_ENDPOINT'
            row=None
            # Live can use the directional projection only after BOTH independent native fixtures prove it.
            scope['pairWitness']='OTHER_FETCH'
            private_write(directory/'closed.json',json.dumps(scope,separators=(',',':')).encode())
        else:
            phase='JIT';witness=use_once(directory,scope)
            phase='STAGING';Broker.grant={**scope,'binary':BINARY,'pairWitness':witness,'moduleWitness':'DYNAMIC_LITERAL_LOADED','endpointWitness':'CLOSED_JA_FONT_ROLES_AND_ENDPOINT'};row=service.receipt();holder=[]
            def create(*args):
                w=LocalMeasure(*args);w.witness=witness;holder.append(w);return w
            service.Wire=create;service.exercise(row)
            from fourth import finish
            phase='AUDIT';finish(row);art=holder.pop().artifacts
            record=artifact(row,issuer_auditor('--audit',art),art,scope)
            del art
            data=json.dumps(record,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')
            require(0<len(data)<=16384,'REPORT_BOUNDARY')
            private_write(directory/'pagebench-cli-ja-font-roles-v2.json',data)
        status='PASS'
    except Exception as e:
        status=str(e) if isinstance(e,Stop) and str(e) in STOPS else 'UNKNOWN'
        if row is not None and phase.startswith('CLOSED_'):
            fixtures[phase]=fixture_receipt(row,status)
            chain=[];cause=e
            while cause is not None and len(chain)<4:
                chain.append(str(cause) if isinstance(cause,Stop) and str(cause) in STOPS else 'UNKNOWN')
                cause=cause.__context__
            fixtures[phase]['faultChainOuterFirst']=chain
    # Only controller-generated enums/aggregates are projected; never browser strings.
    safe={'phase':phase,'status':status}
    if native_failure and phase == 'CLOSED_NATIVE' and status == 'PROCESS_BARRIER':
        try:
            safe['nativeBarrier'] = native_failure(checkpoint, result, BINARY, PRODUCT)
        except Exception:
            safe['nativeBarrier'] = {'observation': 'UNAVAILABLE'}
    if closed_proof:safe['closedProof']=closed_proof
    if fixtures:safe['closedFixtures']=fixtures
    if first_closed_fault:safe['firstClosedFault']=first_closed_fault
    if row:
        safe['dispositionsSent']=row.get('cdp_denied');safe['paths']=row.get('paths')
        safe['pathCoverage']='RECONCILED' if status=='PASS' else 'OBSERVED_ONLY'
        safe['unitCollected']=row.get('unit_collected');safe['rootRemoved']=row.get('root_removed')
        if type(row.get('producer')) is dict:safe['network']={k:v for k,v in row['producer'].items() if k!='traceDigest'}
    print(json.dumps(safe,separators=(',',':')),flush=True)
    return int(status!='PASS')

if __name__=='__main__':sys.exit(main())
