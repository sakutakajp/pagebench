"""One offline-memory browser per case. No release, storage, network client or JIT entry."""
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
NAV = HERE.parent/'navigation-performance'
sys.path[:0] = [str(NAV),str(HERE.parent/'sitemap-series')]
import campaign as c

PARENT = '09928acaa6d7a57dd8f770be3187f2301aabff03'
BRANCH = 'diag/document-five-registered-closed-once-20261203'
WORKFLOW = '.github/workflows/nav196-visible-closed-once.yml'
SUBJECT = 'measurement: bind document-five-registered-closed-once-20261203'
ORDER = (197,200,198,202,203)
EXTRA = ('pattern','blank','error','input','inert','wrong','lostInput')
PROFILE = 'pagebench-closed-document-registration-v1'
FILES = ('public.json','lane.py','fixture.mjs','expression.mjs','memory.mjs','paint.mjs',
         'analyze.mjs','controls.mjs','admission_test.py')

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
        prefix='tools/document-closed/'
        pins=json.loads((HERE/'pins.json').read_bytes())
        expected={prefix+f for f in FILES}|{WORKFLOW}
        c.checked(set(pins)==expected,'ADMISSION')
        changed={line.split('\t')[1]:line.split('\t')[0].split()[:2]
                 for line in git('diff','--raw','--no-renames',PARENT,'HEAD').splitlines()}
        c.checked(set(changed)==expected|{prefix+'pins.json'} and all(
            modes==([':100644','100644'] if path==WORKFLOW else [':000000','100644'])
            for path,modes in changed.items()),'ADMISSION')
        prior={}
        # The first diagnostic pinned physical.py; its successor pinned just the changed subset.
        for revision,path in ((PARENT,'tools/sitemap-series/pins.json'),
                              (PARENT,'tools/navigation-performance/pins.json'),
                              (PARENT+'^','tools/navigation-performance/diagnostic-pins.json'),
                              (PARENT,'tools/navigation-performance/diagnostic-pins.json')):
            prior.update(json.loads(git('show',revision+':'+path)))
        c.checked(all(c.digest(Path(p).read_bytes())==v for p,v in (prior|pins).items()),'ADMISSION')
    service.admission=admission

def invoke(file,args,body=None):
    result=subprocess.run([shutil.which('node'),str(HERE/file),*map(str,args)],input=body,
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=50,cwd='/',close_fds=True,
        env={'PATH':'/usr/bin:/bin','LANG':'C'})
    c.checked(result.returncode==0 and 0<len(result.stdout)<65536,'NODE')
    return result.stdout

def valid_boxes(boxes):
    return type(boxes) is list and 3<=len(boxes)<=5 and all(
        type(b) is list and len(b)==4 and all(type(x) in (float,int) and math.isfinite(x) for x in b)
        and min(b[:2])>=0 and min(b[2:])>=8 and b[0]+b[2]<=412 and b[1]+b[3]<=823 for b in boxes)

def one(index,name,boxes,baseline):
    c.checked(index in ORDER and (name in ('flow','reference') or name=='wrong' or index==202 and name=='lostMethod' or index==197 and name in EXTRA),'ARGS')
    c.checked(valid_boxes(boxes) if name=='reference' else boxes is None,'REGISTER')
    if name in ('blank','pattern','wrong','lostInput','lostMethod'):
        c.checked(type(baseline) is dict and set(baseline)=={'width','height','masks'} and
            all(type(baseline[k]) is int and 100<=baseline[k]<=2048 for k in ('width','height')) and
            type(baseline['masks']) is list and 3<=len(baseline['masks'])<=5 and
            all(type(v) is str and re.fullmatch('[0-9a-f]{64}',v) for v in baseline['masks']),'BASELINE')
    else: c.checked(baseline is None,'BASELINE')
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
            r,w=os.pipe()
            try:
                with os.fdopen(w,'wb') as f: f.write(data(boxes))
                self.child=subprocess.Popen([shutil.which('node'),str(HERE/'memory.mjs'),str(index),name],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,pass_fds=(r,),
                    env={'PATH':'/usr/bin:/bin','LANG':'C','REGISTER_FD':str(r)},cwd='/',close_fds=True)
            finally: os.close(r)
            self.buf=bytearray();self.bound=False
    class View(NavigationPage):
        broker_class=Memory
        closed_control=True
    row=service.receipt();watch=UnitWatch();created=[]
    def create(*args):
        page=View(*args);page.witness='OTHER_FETCH';page.expected_binary=cold.prior.BINARY
        page.nav_script=invoke('expression.mjs',[index]).decode()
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
    c.checked(page.nav_evaluations==1 and row['reads']==2 and row['cdp_denied']==0 and
        c.completed_retirement({'clean':True,'retirement':c.retirement_facts(row)}) and
        page.presentation.get('closedModule') is True,'CONTROL')
    reading=page.presentation['closedNav']
    if name in ('input','error'):
        c.checked(reading=={'state':'REJECT'},'DOCUMENT')
        return {'rejected':True}
    c.checked(reading.get('state')=='READ' and valid_boxes(reading.get('boxes')),'READ')
    art=page.artifacts
    sample=json.loads(invoke('analyze.mjs',[index,name],data(dict(trace=art['trace'],
        frame=art['frame'],loader=art['loader'],boxes=reading['boxes'],baseline=baseline))))
    c.checked(type(sample) is dict and set(sample)=={'width','height','masks'} and
        type(sample['width']) is int and 160<=sample['width']<=1024 and type(sample['height']) is int and
        300<=sample['height']<=2048 and type(sample['masks']) is list and len(sample['masks'])==len(reading['boxes']) and
        all(x is None or type(x) is str and re.fullmatch('[0-9a-f]{64}',x) for x in sample['masks']),'PAINT')
    return {**sample,'boxes':reading['boxes']}

def run(invoke_case,announce,pause):
    for pos,index in enumerate(ORDER):
        if pos: pause(5)
        target=invoke_case(index,'flow',None,None)
        expected=invoke_case(index,'reference',target['boxes'],None)
        c.checked(expected==target and all(target['masks']),'REGISTERED_TEXT')
        for name in (EXTRA if index==197 else ('wrong','lostMethod') if index==202 else ('wrong',)):
            prior={k:target[k] for k in ('width','height','masks')} if name in ('blank','pattern','wrong','lostInput','lostMethod') else None
            result=invoke_case(index,name,None,prior)
            if name in ('input','error'): c.checked(result=={'rejected':True},'NEGATIVE')
            else:
                c.checked(all(result[k]==target[k] for k in ('width','height','boxes')),'GEOMETRY')
                if name=='inert':c.checked(result['masks']==target['masks'],'INERT')
                elif name in ('wrong','lostInput','lostMethod'):
                    changed=[j for j,(a,b) in enumerate(zip(result['masks'],target['masks'])) if a!=b]
                    c.checked(changed==({'wrong':[0,1],'lostInput':[2],'lostMethod':[len(target['masks'])-1]}[name]),'WRONG_TEXT')
                elif name=='blank':c.checked(all(h is None for h in result['masks']),'BLANK')
                else:c.checked(all(x!=y for x,y in zip(result['masks'],target['masks'])),'COVER')
        announce(index,target['width'],target['height'])
    return 0

def child(index,name,boxes,baseline):
    # The inherited service needs the hosted identity; no broker token or database credentials.
    names=('PATH','HOME','LANG','RUNNER_TEMP','GITHUB_EVENT_PATH','GITHUB_REPOSITORY','GITHUB_ACTIONS',
           'GITHUB_REF','GITHUB_RUN_ATTEMPT','GITHUB_EVENT_NAME','GITHUB_SHA','GITHUB_RUN_ID',
           'GITHUB_JOB','PB_HOSTED','RUNNER_OS','RUNNER_ARCH')
    result=subprocess.run(['/usr/bin/python3','-IB',str(HERE/'lane.py'),'--memory',str(index),name],
        env={k:os.environ[k] for k in names if k in os.environ},input=json.dumps([boxes,baseline]).encode(),
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=150,close_fds=True)
    if result.returncode!=0:
        label=result.stdout.decode('ascii','ignore').strip()
        allowed={'ADMISSION','IMPORT','CLOSED','CLEANUP','CONTROL','DOCUMENT','READ','NODE','REGISTER','BASELINE','PAINT'}
        raise ValueError(f'{index}/{name}/'+(label if label in allowed else 'MEMORY'))
    c.checked(0<len(result.stdout)<=1024,'MEMORY')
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
        return run(child,lambda i,w,h:os.write(output,f'{PROFILE} CLOSED {i} {w}x{h}\n'.encode()),time.sleep)
    if len(args)==3 and args[0]=='--memory' and args[1] in map(str,ORDER):
        buf=sys.stdin.buffer.read(513);c.checked(len(buf)<=512,'REGISTER')
        answer=one(int(args[1]),args[2],*json.loads(buf))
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
        valid={'ADMISSION','IMPORT','CLOSED','CLEANUP','CONTROL','DOCUMENT','READ','NODE','REGISTER','BASELINE',
               'PAINT','REGISTERED_TEXT','ARGS','NEGATIVE','GEOMETRY','INERT','WRONG_TEXT','BLANK','COVER'}
        service_error=re.fullmatch(r'(197|200|198|202|203)/(flow|reference|pattern|blank|error|input|inert|wrong|lostInput|lostMethod)/(ADMISSION|IMPORT|CLOSED|CLEANUP|CONTROL|DOCUMENT|READ|NODE|REGISTER|BASELINE|PAINT|MEMORY)',reason)
        os.write(out,((reason if reason in valid or service_error else 'CLOSED_STOP')+'\n').encode('ascii'))
    os.close(out);sys.exit(code)
