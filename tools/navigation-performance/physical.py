"""Each physical control has a new sandboxed Chrome and an in-memory-only broker."""
import json, os, shutil, subprocess, sys, time
from pathlib import Path
import campaign as c
import release
from loading_check import basic, physical_record
from runner import data, private, proof, trusted_dir
from unit_evidence import UnitWatch, verified_wait
CASES=('visible','inertCopy','blank','error','obscured','nonempty','unpainted')

def run():
    import native_closed
    svc=native_closed.producer.service
    release.scope(svc);svc.admission()
    g=native_closed.producer.identity()
    base=trusted_dir(g['run'])
    c.checked(json.loads((base/'closed.json').read_bytes())==basic(g),'CLOSED')
    folder=base.parent/('pagebench-reading197-v1-'+g['run'])
    folder.mkdir(mode=0o700)
    for name in CASES:
        proc=subprocess.run(['/usr/bin/python3','-I','-B',str(release.HERE/'entry.py'),'--fixture',name],
            env={k:v for k,v in os.environ.items() if k in
                 ('PATH','HOME','LANG','RUNNER_TEMP','GITHUB_EVENT_PATH','GITHUB_REPOSITORY','GITHUB_ACTIONS','GITHUB_REF',
                  'GITHUB_RUN_ATTEMPT','GITHUB_EVENT_NAME','GITHUB_SHA','GITHUB_RUN_ID','GITHUB_JOB','PB_HOSTED','RUNNER_OS','RUNNER_ARCH')},
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=150,close_fds=True)
        if proc.returncode!=0 or proc.stdout!=b'PHYSICAL_CONTROL_PASS\n':
            codes={b'PHYSICAL_PAINT',b'PHYSICAL_REJECT',b'PHYSICAL',b'CLEANUP',b'PROCESS_BARRIER',b'RENDER_WITNESS'}
            found=proc.stdout.strip()
            print('CLOSED_196_'+name.upper()+'_'+(found.decode() if found in codes else 'STOP'),flush=True)
            return 1
        print('CLOSED_196_'+name.upper(),flush=True)
    # Four inherited native controls were checked above. Each of the five owned
    # document fixtures retires in a separate process before this receipt exists.
    from ordinary_matrix import run_matrix
    run_matrix(g,base)
    private(folder/'closed.json',data(physical_record(g)))
    return 0

def one(name, diagnostic=None, ordinary=None, observer=None):
    if observer is not None:
        c.checked(diagnostic is None and ordinary in (None, 197), "ARGS")
    mark = observer.mark if observer is not None else lambda stage: None
    mark("ADMISSION")
    c.checked(diagnostic is None or name == "visible", "ARGS")
    if ordinary is None:
        c.checked(name in CASES and sys.argv[1:]==['--fixture',name],'ARGS')
    else:
        from ordinary_matrix import cases
        c.checked(ordinary in release.SELECTION and name in cases(ordinary) and diagnostic is None and
                  sys.argv[1:]==['--ordinary-fixture',str(ordinary),name],'ARGS')
    # Select an immutable stage_config for the inherited wire only. No stage capability
    # exists here. The OS process argv is --fixture, which the HTTPS broker rejects.
    sys.argv[1:]=['--inspect-page',str(ordinary if ordinary is not None else 196)]
    from runner import native_module
    cold=native_module()
    from navigation_page import NavigationPage,node
    from signed_runtime import configure
    configure(cold.prior)
    svc=cold.prior.service
    (observer.scope if observer is not None else release.scope if diagnostic is None else diagnostic.scope)(svc)
    svc.admission()
    g=cold.prior.identity()
    mark('RECEIPT')
    c.checked(json.loads((trusted_dir(g['run'])/'closed.json').read_bytes())==basic(g),'CLOSED')
    class Memory(cold.ModuleLive):
        def __init__(self):
            command=([str(release.HERE/'ordinary-memory.mjs'),str(ordinary),name] if ordinary is not None
                     else [str(release.HERE/'memory.mjs'),name])
            self.child=subprocess.Popen([shutil.which('node'),*command],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,close_fds=True,
                env={'PATH':'/usr/bin:/bin','LANG':'C'},cwd='/')
            self.buf=bytearray();self.bound=False
    class View(NavigationPage):
        broker_class=Memory
        closed_control=True
    row=svc.receipt();watch=UnitWatch();created=[]
    def create(*args):
        w=View(*args);w.witness='OTHER_FETCH';w.expected_binary=cold.prior.BINARY
        if diagnostic is not None:
            status, script = node('diagnostic-expression.mjs')
            c.checked(status == 0 and 0 < len(script) < 65536, 'RENDER_WITNESS')
            w.nav_script = script.decode()
        w.unit_watch=watch;watch.manager=w.child;created.append(w);return w
    svc.Wire=create
    timeout=None
    mark("NATIVE")
    try:svc.exercise(row)
    except subprocess.TimeoutExpired as e:
        timeout=e
        raise
    finally:unit=watch.snapshot(row,timeout)
    if diagnostic is not None:
        diagnostic.capture(row, created, cold.DOC)
    mark('UNIT')
    c.checked(verified_wait(unit) and len(created)==1,'CLEANUP')
    w=created[0]
    mark('PROOF')
    proof(row,w)
    mark('NOTICE')
    cold.confirm_notice(row)
    if diagnostic is not None: diagnostic.site = 'CONTROL'
    mark('PHYSICAL')
    def required(stage, condition):
        if not condition:
            mark(stage)
        return condition
    c.checked(required('EVALUATION', w.nav_evaluations==1) and
              required('RETIREMENT', c.completed_retirement({'clean':True,'retirement':c.retirement_facts(row)})) and
              required('TWO_READS', row['reads']==2) and required('CDP_DENIED', not row['cdp_denied']) and
              required('MODULE', w.presentation.get('closedModule') is True),'PHYSICAL')
    mark('DOCUMENT')
    reading=w.presentation['closedNav']
    if ordinary is not None:
        from ordinary_matrix import check_read
        check_read(ordinary,name,reading,w,observer)
        print('PHYSICAL_CONTROL_PASS')
        return 0
    if name in ('visible','inertCopy','unpainted'):
        if diagnostic is not None: diagnostic.site = 'READ'
        c.checked(reading['state']=='READ' and reading['documentURL']==cold.DOC,'PHYSICAL')
        a=w.artifacts
        if diagnostic is not None: diagnostic.site = 'PIXEL'
        status,out=node('closed-paint.mjs',body=data(dict(trace=a['trace'],frame=a['frame'],loader=a['loader'],view=reading['navigationView'])))
        c.checked(status==0 and out==(b'REJECT' if name=='unpainted' else b'PAINT'),'PHYSICAL_PAINT')
    else:c.checked(reading=={'state':'REJECT'},'PHYSICAL_REJECT')
    print('PHYSICAL_CONTROL_PASS')
    return 0
