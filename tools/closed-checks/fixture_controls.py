"""Closed fixture proof and bundled-failure controls. No hosted/browser evidence."""
import contextlib
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from controls import drive
import producer as app
from burst import native_gate
from fixture_checks import checks,only_visual,QueueVisual
from runtime import Stop
import subprocess

def simulate(row,case):
    row.update(binary=app.BINARY,inside_boundary=True)
    drive(app.service.Wire,row,case)
    row.update(unit_collected=True,root_removed=True,unit_exit='CLEAN',path_coverage='FIXTURE_SESSION_RECONCILED')

def peer_cases():
    receipts={}
    for case,reason in [('burst','PASS'),('burst_no_font','QUEUE_VISUAL'),('burst_not_visible','QUEUE_VISUAL'),
                        ('burst_bad_font','FONT'),('burst_cancel','CANCELLED')]:
        row=app.service.receipt()
        with patch.object(app.service,'exercise',lambda row:simulate(row,case)):
            try:
                native_gate(app.service,app.BINARY,row,'OTHER_FETCH')
                label='PASS'
            except Stop as e:
                label=str(e)
        assert label==reason,(case,label,row.get('fixtureChecks'))
        if label=='PASS':canonical=deepcopy(row)
        if label=='QUEUE_VISUAL':
            assert row['serviceReturned'] and only_visual(row['fixtureChecks'],row['producer']['queueVisual'])
            app.audit_shutdown(row)
        if label in ('FONT','CANCELLED'):assert not row['serviceReturned']
        receipts[case]={'label':label,'returned':row['serviceReturned'],'faults':[k for k,v in row['fixtureChecks'].items() if v is not True]}
    return canonical,receipts

def exit_projection(canonical):
    results={}
    for n in (0,1,17,139,225):
        manager=subprocess.Popen([sys.executable,'-I','-c',f'raise SystemExit({n})'])
        def simulate_exit(row):
            app.service.Wire(manager)
            manager.wait(timeout=3)
            row.update(deepcopy(canonical))
            row['unit_exit']={0:'CLEAN',1:'FAILURE',225:'NETWORK'}.get(n,'OTHER')
        row={}
        with patch.object(app.service,'exercise',simulate_exit):
            try:
                native_gate(app.service,app.BINARY,row,'OTHER_FETCH',lambda p:SimpleNamespace())
                result='PASS'
            except Stop as exc:result=str(exc)
        receipt=app.fixture_receipt(row,result)
        assert result==('BURST_PROOF' if n else 'PASS') and receipt['managerWaitStatus']==n
        results[str(n)]=dict(label=result,unitExit=receipt['unitExit'])
    return results

def bit_cases(row):
    truth=checks(row,app.BINARY)
    assert all(truth.values())
    # Change every input separately. Require every output bit to be falsified and
    # also to observe every individual missing input (including queue equality).
    covered={key:set() for key in ('missing','false')}
    for prefix in [(),('producer',),('shutdown',),('producer','burstLink')]:
        src=row
        for key in prefix:src=src[key]
        for k in src:
            if isinstance(src[k],dict) and k!='paths':continue
            for mode in covered:
                other=deepcopy(row);obj=other
                for key in prefix:obj=obj[key]
                if mode=='missing':del obj[k]
                else:obj[k]=object()
                bits=checks(other,app.BINARY)
                bad={name for name,v in bits.items() if v is not True}
                if not bad:continue
                covered[mode].update(bad)
                assert not only_visual(bits,row['producer']['queueVisual'])
    assert all(v==set(truth) for v in covered.values()),[set(truth)-v for v in covered.values()]
    for bit in truth:
        for bad in (False,None):
            changed={**truth,bit:bad}
            assert not only_visual(changed,{'rendered':True,'custom_font':True})
    return {'predicates':len(truth),'allIndividuallyFalse':len(covered['false']),'allIndividuallyMissing':len(covered['missing'])}

def service_cases():
    # Run the shipped Python service manager with substituted host/manager/pipe.
    # Directory removal, finally edges, exception chaining and gate are real.
    service=app.service
    out={}
    for rc,fault in [(0,None),(1,None),(225,None),(1,'FONT'),(0,'CLOSE_EVENT')]:
        row=service.receipt()
        proc=SimpleNamespace(stdin=io.BytesIO(),stdout=io.BytesIO(),wait=lambda timeout:rc)
        class Peer:
            def frame(self,*args):return b'PB1 ISOLATED'
            def exercise(self):
                if fault:raise Stop(fault)
            def drain(self):pass
            def ended(self):return True
        with contextlib.ExitStack() as stack:
            def stub(name,v):stack.enter_context(patch.object(service,name,v))
            for k in ['host','compile_native','manager_proof']:stub(k,lambda *a,**kw:None)
            stub('absent',lambda:True);stub('sentinels',contextlib.nullcontext)
            stub('boundary_record',lambda *a:{});stub('catalog',lambda *a:{})
            stub('build',lambda *a:app.BINARY);stub('unit_args',lambda *a:[])
            stub('Wire',lambda *a:Peer());stack.enter_context(patch.object(service.subprocess,'Popen',return_value=proc))
            try:service.exercise(row);result='RETURNED'
            except Stop as e:result=str(e)
        assert result==(fault or 'RETURNED') and row['unit_collected'] and row['root_removed']
        assert row['unit_exit']=={0:'CLEAN',1:'FAILURE',225:'NETWORK'}[rc]
        out[f'{rc}_{fault or "COMPLETE"}']={'service':result,'unitExit':row['unit_exit']}
    return out

if __name__=='__main__':
    canonical,peers=peer_cases()
    import bundle_controls
    print(json.dumps(dict(mode='MODELED_CDP_REAL_MEMORY_BROKER',peers=peers,bits=bit_cases(canonical),
                          service=service_cases(),waitStatus=exit_projection(canonical),bundled=bundle_controls.run(canonical))))
