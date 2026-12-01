"""Drive the concrete refusal receiver through event(), command serialization and pump()."""
import sys,json,time,io
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
from hashlib import sha256
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import launch
from fourth import Fourth
from rum import START,PAUSE,FAILED

BEACON='https://static.cloudflareinsights.com/beacon.min.js'
URL='https://staging.hirameki.dev/cdn-cgi/rum?fixture'
BODY=(HERE.parent/'rum-closed'/'fixture-beacon.js').read_bytes()
from half_controls import receiver
from measure import DOC
from runtime import Stop

def build():
    w=receiver()
    w.__class__=Fourth
    w.rum=None;w.beacon_write=('js','jh');w.rumWire={'events':[]}
    w.refusal_complete=False;w.local={};w.r['page_bound']=True
    w.tally['stage']='NAVIGATION'
    a=w.owner;a.page='page';a.context='ctx';a.session='s';a.rows={'page':'page'};a.created={'page'};a.attached={'page':'s'};a.urls={DOC}
    w.navigate_sent=True;w.initial_loader='blank';w.command_binding=w.frame_binding=w.document_identity()
    w.first_html_id='doc';w.first_html=b'fixture'
    facts=dict.fromkeys('sessionOwned startFrame pauseFrame loader document network url method'.split(),True)
    for n,h,u,k,m,b in [('doc','dh',DOC,'Document','text/html',w.first_html),('js','jh',BEACON,'Script','text/javascript',BODY)]:
        w.resources[n]=dict(network=n,handle=h,url=u,method='GET',type=k,pauseType=k,mime=m,bytes=len(b),ack=True,response=True,
                            finished=True,documentBodyDigest=sha256(b).hexdigest(),pairFacts=facts)
        w.broker_replies.add(h);w.closed_dispatch.add(h);w.handles.add(h);w.handle_ids[h]=n
    w.child.stdin=io.BytesIO()
    w.source.child=SimpleNamespace(poll=lambda:0)
    return w

def case(order,tail,change=None):
    w=build()
    req=dict(method='POST',url=URL,headers={},hasPostData=True,postData='fixture')
    a=dict(requestId='N',frameId='f',loaderId='l',documentURL=DOC,type='XHR',request=deepcopy(req),
           initiator={'type':'script','stack':{'callFrames':[{'url':BEACON,'scriptId':'82'}]}})
    b=dict(networkId='N',requestId='H',frameId='f',resourceType='XHR',request=deepcopy(req))
    sender='s'
    if change=='wrong frame':b['frameId']='other'
    if change=='foreign':sender='other'
    if change=='redirect':b['redirectResponse']={}
    if change=='wrong owner':w.owner.closing=True
    if change=='unknown caller':a['initiator']['stack']['callFrames'][0]['url']=DOC
    if change=='missing issuer ack':w.resources['js']['ack']=False
    if change=='body':b['request']['hasPostData']=False
    if change=='flags':del b['request']['postData']
    if change=='credential':b['request']['headers']['Cookie']='fixture'
    if change=='other query':b['request']['url']=URL+'2'
    if change=='other post':a['request']['url']=DOC
    if change=='foreign id':b['networkId']='N2'
    if change=='stale':w.beacon_write=None
    if change=='unexpected handle':b['requestId']='jh'
    failed=dict(requestId='N',type='XHR',errorText='net::ERR_BLOCKED_BY_CLIENT.Inspector',canceled=False,blockedReason='inspector')
    if change=='canceled':failed['canceled']=True
    if change=='network failure':failed['errorText']='net::ERR_FAILED'
    try:
        for c in order:
            if c=='a':w.event(START,a,sender)
            else:w.event(PAUSE,b,sender)
        w.frame_read=lambda url: ('f','l') if change!='frame read' else ('f','other')
        w.owner.prove=lambda *args: None
        w.advance_issuer()
        if change=='timeout':w.rum['born']-=5
        if change=='response':w.event('Network.responseReceived',{'requestId':'N'},sender)
        for c in tail:
            if c=='t':w.event(FAILED,failed,sender)
            else:
                rep={'id':w.rum['cmd'],'sessionId':sender,'result':{}}
                if change=='unexpected ack':rep['result']={'unknown':True}
                w.frame=lambda *_:json.dumps(rep).encode()
                w.pump()
        w.advance_issuer()
        return w.rum_ok()
    except Stop:
        return False
    finally:
        writes=[json.loads(x) for x in w.child.stdin.getvalue().split(b'\0') if x]
        assert len(writes)<=1 and all(c['method']=='Fetch.failRequest' and c['params']['errorReason']=='BlockedByClient' for c in writes)
        assert w.tally['http']==0 and w.tally['pairMessagesWritten']==0 and w.tally['ack']==0

if __name__=='__main__':
    cases=['wrong frame','foreign','redirect','wrong owner','unknown caller','missing issuer ack','body','flags',
           'credential','other query','other post','foreign id','stale','unexpected handle','canceled','network failure',
           'timeout','response','unexpected ack','frame read']
    for o in ('ab','ba'):
        for e in ('tk','kt'):
            assert case(o,e),(o,e)
            for c in cases:assert not case(o,e,c),(o,e,c)
            for bad in (e[0],e+e[0]):assert not case(o,bad)
    print(json.dumps(dict(mode='MODELED_CDP_REAL_COMMAND_PIPE_FORMAT',positive=4,negative=4*(len(cases)+2),upstreamPOST=0)))
