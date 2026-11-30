"""Drive the real half receiver, timeout gate and cleanup accounting with inert IO."""
from pathlib import Path
import json
import sys
import time
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent))
from producer import service
from measure import Measure,DOC
from runtime import Stop

def receiver():
    row=service.receipt()
    w=Measure(SimpleNamespace(),row,{})
    w.session='s';w.loader='l';w.frame_key='f';w.owner.granted=True;w.navigation=DOC;w.trace_phase='ACTIVE'
    w.source=SimpleNamespace(child=SimpleNamespace(poll=lambda:0),send=lambda obj:(_ for _ in ()).throw(AssertionError('unexpected read')))
    return w
def half(w,i,pause=False,headers=None):
    url='https://staging.hirameki.dev/_nuxt/known.js'
    p={'request':{'url':url,'method':'GET','headers':headers or {}},'frameId':'f'}
    if pause:
        w.r['pauses']+=1
        p.update(requestId='h'+str(i),networkId='n'+str(i),resourceType='Script')
    else:p.update(requestId='n'+str(i),loaderId='l',type='Script',documentURL=DOC)
    w.stage_event('Fetch.requestPaused' if pause else 'Network.requestWillBeSent',p,'s')
def expect(code,fn):
    try:fn()
    except Stop as exc:assert str(exc)==code,(exc,code)
    else:raise AssertionError(code)
def main():
    for pause,expected in ((False,'REQUEST_TOTAL'),(True,'PAUSE_TOTAL')):
        w=receiver()
        for i in range(400):half(w,i,pause)
        expect(expected,lambda:half(w,400,pause));assert len(w.waits)==400 and not w.resources
    w=receiver();half(w,0,True);w.waits['n0']['born']=time.monotonic()-5
    expect('HALF_TIMEOUT',lambda:w.frame(b'\0',1048576))
    assert not w.resources and w.tally['denials'][0]['route']=='STAGING_NUXT_ASSET'
    w=receiver();half(w,0);expect('PY_REPEAT_START',lambda:half(w,0))
    w=receiver()
    for i in range(400):
        try:half(w,i,True,{'Referer':'x'*8000,'Origin':'y'*8000})
        except Stop as e:
            assert str(e)=='HALF_MEMORY' and w.half_bytes<=4*1024*1024 and not w.resources
            break
    else:raise AssertionError('memory')
    w=receiver()
    extra={'requestId':'n0','headers':{}}
    w.stage_event('Network.requestWillBeSentExtraInfo',extra,'s')
    assert not w.resources and len(w.waits)==1
    half(w,0,True);assert len(w.waits)==1 and not w.resources
    expect('REPLAY',lambda:w.stage_event('Network.requestWillBeSentExtraInfo',extra,'s'))
    w=receiver()
    expect('CREDENTIAL',lambda:w.stage_event('Network.requestWillBeSentExtraInfo',dict(extra,headers={'Cookie':'dummy'}),'s'))
    w=receiver();w.stage_event('Network.responseReceivedExtraInfo',dict(extra,statusCode=200),'s')
    w.waits['n0']['born']=time.monotonic()-5
    expect('HALF_TIMEOUT',lambda:w.frame(b'\0',1048576));assert not w.resources
    w=receiver();half(w,0);expect('NETWORK_GAP',lambda:w.stage_event('Network.dataReceived',{'requestId':'n0'},'s'))
    print(json.dumps({'passed':True,'start401':'REQUEST_TOTAL','pause401':'PAUSE_TOTAL','timeout':'HALF_TIMEOUT','memory':'HALF_MEMORY','unmatchedReads':0}))
if __name__=='__main__':main()
