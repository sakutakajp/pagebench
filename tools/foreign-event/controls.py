"""Compare the same Slot 86 receiver and producer with and without refusal evidence."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import launch
from event_evidence import ObservedPage
from local_measure import LocalMeasure
from half_controls import receiver
from controls import drive, FixtureBroker
from runtime import Stop

CANARY = 'private-test-value'
METHOD = 'Page.frameAttached'

def outcome(w, method, params, sender):
    try:
        w.event(method, params, sender)
    except Stop as exc:
        return str(exc)
    return 'RETURN'

def unit_controls():
    # Class identity matters to the catch-site proof. Assert the pinned implementation.
    import single
    assert hashlib.sha256(Path(single.__file__).read_bytes()).hexdigest() == 'b6678b34e41409b8ac508c53b6dabda35985e384d81b99fac48ba5ff379f35bd'
    cases = [
        (METHOD,'s',True,False,'FOREIGN_EVENT','OWNED_PAGE'),
        ('Page.frameDetached','s',True,False,'FOREIGN_EVENT','OWNED_PAGE'),
        ('Page.navigatedWithinDocument','s',True,False,'FOREIGN_EVENT','OWNED_PAGE'),
        ('Inspector.targetCrashed','s',True,False,'FOREIGN_EVENT','OWNED_INSPECTOR'),
        ('Tracing.dataCollected','s',True,False,'FOREIGN_EVENT','OWNED_TRACING'),
        ('Inspector.'+CANARY,'s',True,False,'FOREIGN_EVENT','OWNED_INSPECTOR'),
        ('Page.frameAttached'+CANARY,'s',True,False,'FOREIGN_EVENT','OWNED_PAGE'),
        (METHOD,None,True,False,'FOREIGN_EVENT','SESSION_GUARD'),
        (METHOD,'',True,False,'FOREIGN_EVENT','SESSION_GUARD'),
        (METHOD,CANARY,True,False,'FOREIGN_EVENT','SESSION_GUARD'),
        ('CSS.styleSheetAdded','s',False,False,'FOREIGN_EVENT','SESSION_GUARD'),
        (CANARY,'s',True,True,'FOREIGN_EVENT','SESSION_GUARD'),
        ('DOM.documentUpdated','s',True,False,'RETURN',None),
        ('Page.frameStoppedLoading','s',True,False,'RETURN',None),
        ('Inspector.detached','s',True,True,'RETURN',None),
        ('Tracing.tracingComplete','s',True,False,'TRACE_STREAM',None),
        ('Page.frameStartedNavigating','s',True,False,'NAVIGATION',None),
        ('Page.lifecycleEvent','s',True,False,'FRAME',None),
        ('Network.dataReceived',CANARY,True,False,'NETWORK_OWNER',None),
        ('Target.targetDestroyed',None,True,False,'EARLY_DESTROY',None),
    ]
    for method,sender,granted,closing,want,branch in cases:
        results=[]
        for cls in [LocalMeasure, ObservedPage]:
            w=receiver();w.__class__=cls;w.local={};w.owner.granted=granted;w.owner.closing=closing
            w.tally['stage']='NAVIGATION'
            payload={'frameId':CANARY,'parentFrameId':'f','reason':'target_closed','targetId':CANARY,
                     'name':'load','url':CANARY,'opaque':CANARY}
            assert outcome(w,method,payload,sender)==want,(method,want)
            first=w.tally.get('firstForeignEvent')
            if cls is ObservedPage and branch:
                assert first['branch']==branch and first['stage']=='NAVIGATION'
                assert first['method']==('OTHER' if CANARY in method else method)
                assert first['sender']==({None:'ABSENT','':'INVALID','s':'EXPECTED'}.get(sender,'OTHER'))
                assert first['granted']==granted and first['closing']==closing and first['pageSessionBound']
                assert CANARY not in json.dumps(first)
                if method==METHOD:assert first['frame']=='OTHER' and first['parentFrame']=='EXPECTED'
            else:assert first is None
            assert not w.resources and not w.handles and not w.tally['pairMessagesWritten']
            results.append(w.log)
        assert results[0]==results[1]
    w=receiver();w.__class__=ObservedPage;w.local={};w.tally['stage']=CANARY
    assert outcome(w,METHOD,{'frameId':'f','parentFrameId':{}},'s')=='FOREIGN_EVENT'
    first=w.tally['firstForeignEvent'].copy()
    assert (first['stage'],first['frame'],first['parentFrame'])==('UNKNOWN','EXPECTED','INVALID')
    assert outcome(w,'Inspector.detached',{},None)=='FOREIGN_EVENT' and w.tally['firstForeignEvent']==first
    return len(cases)

def staged_model(instrumented,inject,cleanup_failure=False):
    entry=launch.producer
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(PATH=os.environ['PATH'],RUNNER_TEMP=tmp,GITHUB_RUN_ID='123',GITHUB_JOB='staging',GITHUB_SHA='a'*40)
        with patch.dict(os.environ,env,clear=True):
            scope=entry.identity();directory=Path(tmp)/'pagebench-staging-123';directory.mkdir()
            for name,row in [('closed',{}),('jit',{'issued':int(time.time()*1000)})]:
                entry.private_write(directory/(name+'.json'),json.dumps({**scope,'inlineControl':'PERCENT_AND_RECT_RENDERED','pairWitness':'OTHER_FETCH',**row}).encode())
            def exercise(row):
                # Memory broker + actual peer subprocess. Inject only into this test, after
                # an owned handle exists and its broker read is still unsettled.
                factory=entry.service.Wire
                def make(*args):
                    w=factory(*args)
                    assert type(w) is (ObservedPage if instrumented else LocalMeasure)
                    w.broker_class=FixtureBroker
                    original=w.event
                    def event(method,p,s):
                        result=original(method,p,s)
                        if inject and method=='Fetch.requestPaused' and w.handles-w.closed_dispatch:
                            return original(METHOD,{'frameId':CANARY,'parentFrameId':w.frame_key},s)
                        return result
                    w.event=event
                    return w
                row.update(binary=entry.BINARY,inside_boundary=True)
                try:
                    drive(make,row,'positive')
                    assert row['shutdown']['eof'] and row['source_removed'] and row['clean_protocol']
                finally:
                    row.update(unit_exit='CLEAN',unit_collected=True,root_removed=not cleanup_failure) # modeled host
                    if cleanup_failure:raise Stop('UNIT_CLEANUP')
            out=io.StringIO()
            with patch.object(entry.service,'admission',return_value=None),patch.object(entry.service,'exercise',exercise),patch.object(entry,'LocalMeasure',LocalMeasure),patch.object(sys,'argv',['launch.py','--staging']),contextlib.redirect_stdout(out):
                code=launch.main() if instrumented else entry.main()
            result=json.loads(out.getvalue())
            assert CANARY not in out.getvalue() and not (directory/'pagebench-cli-measurement-v2.json').exists()
            assert code==1 and result['network']['brokerClosed']
            return result

def main():
    count=unit_controls()
    receipts={}
    for inject in (False,True):
        a=staged_model(False,inject);b=staged_model(True,inject)
        detail=b['network'].pop('firstForeignEvent',None)
        if inject:
            assert detail and detail['branch']=='OWNED_PAGE' and detail['method']==METHOD
            assert b['status']=='FOREIGN_EVENT' and b['dispositionsSent']>0
        else:
            assert detail is None and b['status']=='TRACE_BIND' and b['network']['finished']==5
        # Interprocess timings can vary. All other public outcomes including
        # counts, refusal projections, cleanup and artifact absence must agree.
        for row in (a,b):row['network'].pop('brokerWaitUs');row['network'].pop('queueWaitUs',None)
        assert a==b,(a['status'],b['status'])
        receipts['injected' if inject else 'ordinary']=dict(status=b['status'],dispositions=b['dispositionsSent'],
            finished=b['network']['finished'],brokerClosed=True,hostCleanupModeled=True,detail=detail)
    fault=staged_model(True,True,cleanup_failure=True)
    baseline=staged_model(False,True,cleanup_failure=True)
    assert fault['status']==baseline['status']=='UNIT_CLEANUP'
    assert not fault['rootRemoved'] and not baseline['rootRemoved']
    assert fault['network']['firstForeignEvent']==receipts['injected']['detail']
    assert fault['dispositionsSent']==baseline['dispositionsSent']==1
    print(json.dumps(dict(passed=True,pairedEventCases=count,firstOnly=True,stagedEntry=receipts,
        ordinaryPipeEOF=True,overridingCleanupFailure=fault['status'])))
if __name__=='__main__':main()
