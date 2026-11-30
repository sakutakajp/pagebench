"""Exercise the real receiver and FIFO with local pipes, modeled CDP and memory bodies."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from controls import drive, entry
from burst import BurstMeasure, MemoryBroker
from half_controls import receiver, expect
from measure import DOC

class WideBroker(MemoryBroker):
    def __init__(self):
        self.child=subprocess.Popen([shutil.which('node'),str(Path(__file__).with_name('burst-source.mjs')),'--model35'],
              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,close_fds=True,cwd='/',
              env={'PATH':'/usr/bin:/bin'})
        self.buf=bytearray();self.bound=False

class WideMeasure(BurstMeasure):
    broker_class=WideBroker
    witness='OTHER_FETCH'

def priority(n='secret-id',stamp=1,value='High'):
    return {'requestId':n,'timestamp':stamp,'newPriority':value}

def controls():
    row=entry.service.receipt()
    drive(WideMeasure,row,'observer35')
    t=row['producer']
    assert t['pairMessagesWritten']==t['http']==t['ack']==t['finished']==35
    assert t['priorityReconciled']==34 and t['observedPeak']>=34 and t['httpPeak']==t['peak']==6
    assert t['queued']==t['resumed']>0 and t['marked']==t['pairedPrefetchViews']==1
    assert t['brokerClosed'] and row['shutdown']['eof'] and not t['denials']
    results={}
    def run(name,method,p,branch,setup=lambda w:None,session='s',reason='NETWORK_GAP'):
        w=receiver();setup(w);expect(reason,lambda:w.stage_event('Network.'+method,p,session))
        f=w.tally['observationFault']
        assert f['branch']==branch and w.tally['pairMessagesWritten']==w.tally['http']==0
        assert 'secret' not in json.dumps(w.tally) and 'https:' not in json.dumps(w.tally)
        results[name]=[f['event'],f['branch'],f['idState']]
    n='secret-id';idp={'requestId':n}
    def early(w):w.stage_event('Network.resourceChangedPriority',priority(),'s')
    def response(w):
        w.resources[n]={'handle':'h','response':True};w.active.add(n);w.broker_replies.add('h')
    run('absent','responseReceived',{},'ID_REQUIRED')
    run('invalid','loadingFinished',{'requestId':[]},'ID_REQUIRED')
    run('unpaired_response','responseReceived',idp,'BEFORE_PAIR',early)
    run('unpaired_terminal','loadingFinished',idp,'BEFORE_PAIR')
    run('inactive','responseReceived',idp,'NOT_ACTIVE',lambda w:w.resources.update({n:{'handle':'h'}}))
    run('no_source_reply','responseReceived',idp,'BEFORE_BROKER_REPLY',
        lambda w:(w.resources.update({n:{'handle':'h'}}),w.active.add(n)))
    run('unknown_data','dataReceived',idp,'DATA_BEFORE_PAIR')
    run('data_before_response','dataReceived',idp,'DATA_BEFORE_RESPONSE',lambda w:w.resources.update({n:{'handle':'h'}}))
    run('late_data','dataReceived',idp,'DATA_AFTER_FINISH',
        lambda w:(response(w),w.resources[n].update(finished=True)))
    run('late_priority','resourceChangedPriority',priority(),'PRIORITY_AFTER_FINISH',
        lambda w:(response(w),w.resources[n].update(finished=True)))
    run('unsupported','secret-method',idp,'UNSUPPORTED_EVENT')
    run('cache','requestServedFromCache',idp,'CACHE_WITHOUT_BROKER_PROOF',response)
    run('early_hints','responseReceivedEarlyHints',idp,'EARLY_HINTS_UNSUPPORTED')
    run('owner','resourceChangedPriority',priority(),'INACTIVE_OR_FOREIGN',early,session='secret-session',reason='NETWORK_OWNER')
    run('priority_value','resourceChangedPriority',priority(value='secret-priority'),'PRIORITY_SHAPE')
    run('priority_reverse','resourceChangedPriority',priority(stamp=.5),'PRIORITY_ORDER',early)
    run('early_response_source','responseReceived',dict(idp,response={'fromDiskCache':True}),'RESPONSE_SOURCE',response,reason='RESPONSE')
    run('priority_missing_id','resourceChangedPriority',{'newPriority':'High','timestamp':1},'ID_REQUIRED')
    run('extra_status','responseReceivedExtraInfo',dict(idp,headers={},statusCode=304),'EXTRA_STATUS',reason='RESPONSE')
    run('extra_duplicate','requestWillBeSentExtraInfo',dict(idp,headers={}),'EXTRA_DUPLICATE',
        lambda w:w.stage_event('Network.requestWillBeSentExtraInfo',dict(idp,headers={}),'s'),reason='REPLAY')
    run('extra_shape','requestWillBeSentExtraInfo',idp,'EXTRA_HEADERS_SHAPE')
    run('extra_cookie','requestWillBeSentExtraInfo',dict(idp,headers={'Cookie':'secret'}),'EXTRA_CREDENTIAL',reason='CREDENTIAL')
    start=dict(idp,loaderId='l',frameId='f',documentURL=DOC,type='Document',timestamp=2,
               request={'url':DOC,'headers':{},'method':'GET','initialPriority':'Low'})
    run('priority_contradiction','requestWillBeSent',start,'PRIORITY_VALUE_CONFLICT',early)
    run('unproven_order','requestWillBeSent',dict(start,timestamp=.5),'PRIORITY_TIME_CONFLICT',early)
    run('response_shape','responseReceived',dict(idp,response=99),'RESPONSE_SHAPE',response,reason='RESPONSE')
    w=receiver();early(w)
    ok=dict(start,request=dict(start['request'],initialPriority='High'))
    w.stage_event('Network.requestWillBeSent',ok,'s')
    assert w.tally['priorityReconciled']==1 and not w.resources and w.tally['pairMessagesWritten']==0
    bad_pause=dict(requestId='h',networkId=n,frameId='foreign',resourceType='Document',request=ok['request'])
    expect('PY_FRAME',lambda:w.stage_event('Fetch.requestPaused',bad_pause,'s'))
    assert not w.resources and w.tally['pairMessagesWritten']==0
    w=receiver()
    for i in range(400):w.stage_event('Network.resourceChangedPriority',priority(str(i)),'s')
    expect('REQUEST_TOTAL',lambda:w.stage_event('Network.resourceChangedPriority',priority('overflow'),'s'))
    assert len(w.waits)==400 and not w.resources
    w=receiver();early(w);w.waits[n]['born']=time.monotonic()-5
    expect('HALF_TIMEOUT',lambda:w.frame(b'\0',1048576))
    assert w.tally['expiredHalf']==dict(start=False,pause=False,extra=False,priority=True) and not w.resources
    print(json.dumps({'mode':'MODELED_CDP_REAL_PIPE_MEMORY_SOURCE','responses':35,'acks':35,'finished':35,
        'corroboratedPriorities':34,'peak':6,'queued':t['queued'],'drained':t['resumed'],'marked':t['marked'],
        'eof':True,'negativePredicates':results,'identifier401':'REQUEST_TOTAL','unjoined':'HALF_TIMEOUT'}))

if __name__=='__main__':controls()
