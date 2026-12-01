"""Drive the fixed terminal projector and real event receiver with inert private fixtures."""
import json,sys
from pathlib import Path
from importlib.util import module_from_spec,spec_from_file_location
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import launch
from terminal import terminal_view
from runtime import Stop
from rum import START,PAUSE,FAILED
from issuer_controls import commands
spec=spec_from_file_location('owned_controls',HERE/'controls.py');c=module_from_spec(spec);spec.loader.exec_module(c)
canonical=dict(type='XHR',errorText='net::ERR_BLOCKED_BY_CLIENT.Inspector',blockedReason='inspector',canceled=False)
cases=[('type','TYPE',[None,'Other']),('errorText','ERROR',[None,'net::ERR_BLOCKED_BY_CLIENT','net::ERR_ABORTED']),
       ('blockedReason','BLOCKED',[None,'other','csp']),('canceled','CANCELED',[None,True,0]),
       ('corsErrorStatus','CORS',[{},None,False])]
def exercise(ack_before,change=None,kind=None,foreign=False):
    w=c.build()
    req=dict(method='POST',url=c.URL,headers={},hasPostData=True,postData='fixture')
    a=dict(requestId='N',frameId='f',loaderId='l',documentURL=c.DOC,type='XHR',request=req,
           initiator={'type':'script','stack':{'callFrames':[{'url':c.BEACON,'scriptId':'82'}]}})
    b=dict(networkId='N',requestId='H',frameId='f',resourceType='XHR',request=req)
    w.event(START,a,'s');w.event(PAUSE,b,'s');commands(w);w.advance_issuer()
    def ack():
        rep=dict(id=w.rum['cmd'],sessionId='s',result={})
        w.frame=lambda *_:json.dumps(rep).encode()
        w.pump()
    if ack_before:ack()
    event=dict(canonical,requestId='N')
    if change:event.update(change)
    if kind=='absent':del event[next(iter(change))]
    try:
        w.event(FAILED,event,'other' if foreign else 's')
        if kind=='duplicate':w.event(FAILED,event,'s')
        if not ack_before:ack()
        w.advance_issuer();ok=w.rum_ok()
    except Stop:ok=False
    assert not w.tally['pairMessagesWritten'] and not w.tally['http']
    assert len(w.child.stdin.getvalue().split(b'\0'))==2
    return ok,w.tally['rumTerminal']
bad=0
for ack_before in (False,True):
    ok,v=exercise(ack_before);assert ok and v['reason']=='MATCH' and v['ackSeen'] is ack_before
    for k,reason,values in cases:
        for val in values:
            ok,v=exercise(ack_before,{k:val})
            assert not ok and v['reason']==reason and v['ackSeen'] is ack_before;bad+=1
        if k!='corsErrorStatus':
            ok,v=exercise(ack_before,{k:''},'absent');assert not ok and v['reason']==reason;bad+=1
    for label,opts in [('SESSION',dict(foreign=True)),('DUPLICATE',dict(kind='duplicate')),('LINK',dict(change={'requestId':'unrelated'}))]:
        ok,v=exercise(ack_before,**opts);assert not ok and v['reason']==label;bad+=1
assert terminal_view(canonical,True,True,False,False,False)['reason']=='COMMAND'
print(json.dumps(dict(accepted=2,rejected=bad,missingCommandProjection=True,upstreamOps=0,simulated=True)))
