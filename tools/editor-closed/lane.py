"""One offline-memory browser per case. No release, storage, network client or JIT entry."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
NAV = HERE.parent/'navigation-performance'
sys.path[:0] = [str(NAV),str(HERE.parent/'sitemap-series')]
import campaign as c

PARENT = '6817e036f508b349e89603bb2c26d86271b79ae3'
BRANCH = 'diag/editor49-owner-closed-once-20261203'
WORKFLOW = '.github/workflows/nav196-visible-closed-once.yml'
SUBJECT = 'measurement: bind editor49-owner-closed-once-20261203'
CASES = ('reference','paint','blank','wrong','missing','covered','pattern','hidden','duplicate','late')
PROFILE = 'EDITOR49'
FILES = ('lane.py','fixture.mjs','memory.mjs','paint.mjs','controls.mjs','admission_test.py')
FONT = 'tools/ja-font-roles/NotoSansJP-Regular.otf'
FONT_SHA = '34b41de3f65166440ea2ce40121eb1c9b9c2bb92d188bd32a8e6091cd92316db'
ANALYSIS = ('DEPENDENCY','TRACE_OWNER','TRACE_FCP','TRACE_LCP','FRAME_STREAM','FRAME_TAIL','FRAME_ENCODING',
            'JPEG_DECODE','FRAME_DIMENSIONS','REFERENCE','READ','EARLY','SIZE','BASELINE','NAV_MISSING','NAV_DUPLICATE',
            'NAV_FRAME','NAV_LOADER','NAV_BOUNDARY','LH_PROCESS','LH_ORIGIN','LH_FCP','LH_LCP')
LABELS = set(ANALYSIS) | set('ADMISSION IMPORT CLOSED CLEANUP CONTROL FONT_PACKET FONT_JOIN MODULE VIEW COUNT HIDDEN GEOMETRY FONT EXPRESSION PROCESS VERDICT TIMEOUT NATIVE'.split())

def scope(service):
    service.BRANCH,service.PARENT,service.SUBJECT = BRANCH,PARENT,SUBJECT
    service.HERE,service.DIR,service.WF = c.HERE,'tools/sitemap-series/',WORKFLOW
    def admission():
        git=service.git
        event=Path(os.environ['GITHUB_EVENT_PATH'])
        c.checked(event.stat().st_size<=4_000_000,'ADMISSION')
        payload=json.loads(event.read_bytes())
        c.checked(payload['repository']['id']==1461221435 and os.environ.get('GITHUB_JOB')=='staging'
                  and service.admitted(os.environ,payload,git('rev-parse','HEAD')),'ADMISSION')
        c.checked(git('show','-s','--format=%P')==PARENT and git('show','-s','--format=%s')==SUBJECT
                  and not git('status','--porcelain','--untracked-files=all'),'ADMISSION')
        prefix='tools/editor-closed/'
        pins=json.loads((HERE/'pins.json').read_bytes())
        expected={prefix+f for f in FILES}|{WORKFLOW}
        c.checked(set(pins)==expected,'ADMISSION')
        changed={line.split('\t')[1]:line.split('\t')[0].split()[:2]
                 for line in git('diff','--raw','--no-renames',PARENT,'HEAD').splitlines()}
        delta={prefix+f for f in ('controls.mjs','paint.mjs','lane.py','pins.json')}|{WORKFLOW}
        c.checked(set(changed)==delta and all(modes==[':100644','100644']
                  for modes in changed.values()),'ADMISSION')
        base='09928acaa6d7a57dd8f770be3187f2301aabff03'
        prior={}
        # The first diagnostic pinned physical.py; its successor pinned just the changed subset.
        for revision,path in ((base,'tools/sitemap-series/pins.json'),
                              (base,'tools/navigation-performance/pins.json'),
                              (base+'^','tools/navigation-performance/diagnostic-pins.json'),
                              (base,'tools/navigation-performance/diagnostic-pins.json')):
            prior.update(json.loads(git('show',revision+':'+path)))
        c.checked(c.digest(Path(FONT).read_bytes())==FONT_SHA,'FONT_PACKET')
        c.checked(all(c.digest(Path(p).read_bytes())==v for p,v in (prior|pins).items()),'ADMISSION')
    service.admission=admission

def invoke(file,args,body=None):
    result=subprocess.run([shutil.which('node'),str(HERE/file),*map(str,args)],input=body,
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=50,cwd='/',close_fds=True,
        env={'PATH':'/usr/bin:/bin','LANG':'C'})
    if 40<=result.returncode<40+len(ANALYSIS):
        raise ValueError(ANALYSIS[result.returncode-40])
    c.checked(result.returncode==0 and 0<len(result.stdout)<65536,
              'EXPRESSION' if args==['expression'] else 'PROCESS')
    return result.stdout

def one(index,name,baseline):
    c.checked(index==49 and name in CASES,'ADMISSION')
    sys.argv[1:]=['--inspect-page',str(index)]   # native import selects the document; OS argv remains closed
    from runner import native_module,proof,data,trusted_dir
    cold=native_module()
    c.checked(all(getattr(sys.modules.get(module),'DOC',None)==cold.DOC
        for module in ('measure','stage_config','history_page','module_page','rum','local_headers','notice','accounting','seal'))
        and Path(sys.modules['accounting'].__file__).resolve()==c.HERE/'native/accounting.py'
        and Path(sys.modules['notice'].__file__).resolve()==c.HERE/'native/notice.py'
        and Path(sys.modules['protocol'].__file__).resolve()==HERE.parent/'loading-lifetime/protocol.py','IMPORT')
    from navigation_page import NavigationPage
    from loading_check import basic
    from signed_runtime import configure
    from unit_evidence import UnitWatch,verified_wait
    configure(cold.prior)
    service=cold.prior.service
    scope(service);service.admission()
    ident=cold.prior.identity()
    record=trusted_dir(ident['run'])/'closed.json'
    c.checked(cold.INDEX==index and cold.DOC==c.target(index)['target'] and record.is_file() and
              json.loads(record.read_bytes())==basic(ident),'CLOSED')
    class Memory(cold.ModuleLive):
        def __init__(self):
            self.child=subprocess.Popen([shutil.which('node'),str(HERE/'memory.mjs'),name],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                env={'PATH':'/usr/bin:/bin','LANG':'C'},cwd='/',close_fds=True)
            self.buf=bytearray();self.bound=False
    class View(NavigationPage):
        broker_class=Memory
        closed_control=True
        def send(self,method,params,session=None):
            if method=='Fetch.fulfillRequest' and session==self.session:
                r=self.resources.get(self.handle_ids.get(params['requestId']),{})
                if r.get('type')=='Font':
                    import base64
                    raw=base64.b64decode(params['body'],validate=True)
                    c.checked(params is self._delivery_packet and self.trace_phase=='ACTIVE' and
                        self.owner.granted and not self.cut and r['url']==cold.DOC.split('/ja/')[0]+'/font/NotoSansJP-Regular.otf'
                        and r['pauseType']=='Font' and r['method']=='GET' and r['mime']=='font/otf' and
                        params['responseCode']==200 and len(raw)==r['bytes']==4548208 and c.digest(raw)==FONT_SHA
                        and not hasattr(self,'font_network'),'FONT_PACKET')
                    self.font_network=r['network']
            return super().send(method,params,session)
    row=service.receipt();watch=UnitWatch();created=[]
    def create(*args):
        page=View(*args);page.witness='OTHER_FETCH';page.expected_binary=cold.prior.BINARY
        page.nav_script=invoke('paint.mjs',['expression']).decode()
        page.unit_watch=watch;watch.manager=page.child;created.append(page)
        return page
    service.Wire=create
    timeout=None
    try: service.exercise(row)
    except subprocess.TimeoutExpired as exc:
        timeout=exc
        raise
    finally: unit=watch.snapshot(row,timeout)
    c.checked(verified_wait(unit) and len(created)==1,'CLEANUP')
    page=created[0];proof(row,page);cold.confirm_notice(row)
    c.checked(page.nav_evaluations==1 and row['reads']==3 and row['cdp_denied']==0 and
        c.completed_retirement({'clean':True,'retirement':c.retirement_facts(row)}),'CONTROL')
    art=page.artifacts
    rows=[r for r in art['brokerDeliveries'] if r['id']==getattr(page,'font_network',None)]
    c.checked(len(rows)==1 and all(rows[0][k] is True for k in ('reply','ack','terminal','response','disposed')),'FONT_JOIN')
    c.checked(page.presentation.get('closedModule') is True,'MODULE')
    state=page.presentation.get('closedNav')
    expected={'duplicate':'COUNT','hidden':'HIDDEN'}.get(name,'BOUND')
    c.checked(state==expected,state if state in ('VIEW','COUNT','HIDDEN','GEOMETRY','FONT') else 'VERDICT')
    if expected!='BOUND':return {'reject':expected}
    return json.loads(invoke('paint.mjs',[name],data(dict(trace=art['trace'],frame=art['frame'],loader=art['loader'],base=baseline))))

def run(output):
    base=child('reference',None)
    c.checked(set(base)=={'w','h','bins'} and len(base['bins'])==108,'REFERENCE')
    for name in CASES[1:]:
        answer=child(name,base)
        if name in ('hidden','duplicate'):
            c.checked(answer=={'reject':{'hidden':'HIDDEN','duplicate':'COUNT'}[name]},name+'/VERDICT')
        else:
            c.checked(answer=={'w':base['w'],'h':base['h'],'match':name=='paint'},name+'/VERDICT')
        os.write(output,('EDITOR49 '+name.upper()+' VERIFIED\n').encode())
    os.write(output,f"EDITOR49 CLOSED {base['w']}x{base['h']}\n".encode())
    return 0

def child(name,baseline):
    index=49
    # The inherited service needs the hosted identity; no broker token or database credentials.
    names=('PATH','HOME','LANG','RUNNER_TEMP','GITHUB_EVENT_PATH','GITHUB_REPOSITORY','GITHUB_ACTIONS',
           'GITHUB_REF','GITHUB_RUN_ATTEMPT','GITHUB_EVENT_NAME','GITHUB_SHA','GITHUB_RUN_ID',
           'GITHUB_JOB','PB_HOSTED','RUNNER_OS','RUNNER_ARCH')
    result=subprocess.run(['/usr/bin/python3','-IB',str(HERE/'lane.py'),'--memory',str(index),name],
        env={k:os.environ[k] for k in names if k in os.environ},input=json.dumps(baseline).encode(),
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=150,close_fds=True)
    if result.returncode!=0:
        label=result.stdout.decode('ascii','ignore').strip()
        raise ValueError(name+'/'+(label if label in LABELS else 'NATIVE'))
    c.checked(0<len(result.stdout)<=1024,'PROCESS')
    return json.loads(result.stdout)

def main(args,output):
    if args==['--closed']:
        import native_closed
        native_closed.BRANCH,native_closed.PARENT,native_closed.SUBJECT,native_closed.WORKFLOW=BRANCH,PARENT,SUBJECT,WORKFLOW
        scope(native_closed.producer.service)
        return native_closed.main()
    if args==['--matrix']:
        import native_closed
        scope(native_closed.producer.service);native_closed.producer.service.admission()
        return run(output)
    if len(args)==3 and args[:2]==['--memory','49'] and args[2] in CASES:
        buf=sys.stdin.buffer.read(1025);c.checked(len(buf)<=1024,'BASELINE')
        answer=one(49,args[2],json.loads(buf))
        os.write(output,json.dumps(answer,allow_nan=False,separators=(',',':')).encode())
        return 0
    return 1

if __name__=='__main__':
    out=os.dup(1)
    with open(os.devnull,'wb') as sink:
        os.dup2(sink.fileno(),1);os.dup2(sink.fileno(),2)
    try: code=main(sys.argv[1:],out)
    except Exception as exc:
        code=1; reason=str(exc)
        allowed=LABELS | {name+'/'+label for name in CASES for label in LABELS}
        if isinstance(exc,subprocess.TimeoutExpired):reason='TIMEOUT'
        os.write(out,((reason if reason in allowed else 'NATIVE')+'\n').encode('ascii'))
    os.close(out);sys.exit(code)
