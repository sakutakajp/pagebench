"""Compare candidate and inherited receiver; use inert CDP, a keyed broker reply and no sockets."""
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import launch
from destination import DestinationPage
from referrer import EvidencePage, EvidenceBroker, START, PAUSE, DOC, ORIGIN, spelling, policy
from half_controls import receiver
from runtime import Stop

PARENT = ORIGIN + '/_nuxt/parent.js'
CHILD = ORIGIN + '/_nuxt/lazy.js'
PRIVATE = 'opaque-private-fixture'
MISSING = object()


class Pipe(EvidenceBroker):
    def __init__(self):
        self.buf = bytearray()
        self.sent = []
        self.bound = False
        self.child = SimpleNamespace(poll=lambda:0)
    def send(self, obj):
        self.sent.append(obj)


def drive(cls, order, left, right, reason='REFERER', known='script', handle='childH'):
    w=receiver()
    w.__class__=cls
    w.local={}
    w.source=Pipe()
    w.r['page_bound']=True
    def halves(n, url, kind, refs, policies, order):
        for key in order:
            is_start=key=='n'
            ref = refs[not is_start]
            policy_value = policies[not is_start]
            req=dict(method='GET',url=url,headers={} if ref is MISSING else {'ReFeReR':ref})
            if policy_value is not MISSING:req['referrerPolicy']=policy_value
            p=dict(request=req,frameId='f',requestId=n if is_start else n+'H')
            if is_start:p.update(documentURL=DOC,loaderId='l',type=kind)
            else:p.update(resourceType=kind,networkId=n)
            w.event(START if is_start else PAUSE,p,'s')
    halves('doc',DOC,'Document',[MISSING,MISSING],[MISSING,MISSING],'nf')
    source_url=PARENT.replace('.js','.css') if known=='css' else PARENT
    if known!='absent':
        for n in (('parent','parent2') if known=='duplicate' else ('parent',)):
            kind='Stylesheet' if known=='css' else 'Script'
            halves(n,source_url,kind,[DOC,DOC],[MISSING,MISSING],'fn')
            r=w.resources[n]
            if known!='pending':
                r.update(ack=True,finished=True,response=True,mime='text/css' if known=='css' else 'text/javascript')
                w.closed_dispatch.add(r['handle'])
                w.broker_replies.add(r['handle'])
    halves('child',CHILD,'Script',[left,right],['strict-origin-when-cross-origin',MISSING],order)
    private=w.resources['child'].get('_refFacts')
    packet=dict(handle=handle,error=reason)
    w.source.buf.extend(json.dumps(packet).encode()+b'\0')
    try:w.process_broker()
    except Stop as e:assert e.args==(reason,)
    else:raise AssertionError('missing stop')
    first=w.tally.get('firstReferer')
    if first is not None:
        w.source.buf.extend(json.dumps(dict(handle='docH',error='REFERER')).encode()+b'\0')
        try:w.process_broker()
        except Stop:pass
        assert w.tally['firstReferer'] is first
        w.tally['denials'].pop()  # synthetic second fault above; compare first refusal independently
    tally=deepcopy(w.tally);tally.pop('firstReferer',None)
    return (tally,w.cut,w.source.sent), first, private


def main():
    scenarios=[(PARENT,PARENT,'script'),(PARENT,PARENT,'pending'),(PARENT,PARENT,'duplicate'),
               (PARENT,PARENT,'absent'),(PARENT.replace('.js','.css'),PARENT.replace('.js','.css'),'css'),
               (MISSING,PARENT,'script'),(PARENT,MISSING,'script'),('',PARENT,'script'),
               (DOC,ORIGIN+'/','absent'),(PARENT+'?'+PRIVATE+'#'+PRIVATE,PARENT+'?'+PRIVATE+'#'+PRIVATE,'absent')]
    for order in ('nf','fn'):
        for left,right,k in scenarios:
            old,_,_=drive(DestinationPage,order,left,right,known=k)
            cur,proof,_=drive(EvidencePage,order,left,right,known=k)
            assert cur==old and proof['join']=='EXACT_HANDLE'
            assert proof['network']['policy']=='strict-origin-when-cross-origin' and proof['fetch']['policy']=='ABSENT'
            assert proof['valuesEqual'] is (None if left is MISSING or right is MISSING else left==right)
            if left in (PARENT,PARENT.replace('.js','.css')):
                assert proof['network']['prior']==dict(script='DELIVERED_JS_SCRIPT',css='DELIVERED_STYLESHEET',
                    pending='MATCH_INCOMPLETE',duplicate='MULTIPLE_MATCHES',absent='NO_MATCH')[k]
            if left is not MISSING and '?' in left:
                assert proof['network']['queryDelimiter'] and proof['network']['fragmentDelimiter']
            assert all(proof[k] is True for k in ('pairSession','startFrame','pauseFrame','loader','document','sameNetwork','sameMethod','sameURL'))
            assert not proof['ackSeen'] and not proof['replySeen']
            out=json.dumps(proof); assert PRIVATE not in out and 'https:' not in out and 'childH' not in out
    for handle in ('unrelated',None):
        _,proof,_=drive(EvidencePage,'nf',PARENT,PARENT,handle=handle)
        assert proof==dict(site='BROKER_REFUSAL',join='UNOBSERVED')
    for reason in ('HEADER_SHAPE','ORIGIN','CREDENTIAL','SCOPE','UA'):
        old,_,_=drive(DestinationPage,'nf',PARENT,PARENT,reason)
        new,proof,_=drive(EvidencePage,'nf',PARENT,PARENT,reason)
        assert old==new and proof is None
    for value,want in [(None,'ABSENT'),('','EMPTY'),(DOC,'DOCUMENT'),(ORIGIN+'/','ORIGIN_ONLY'),
                       (PARENT,'SAME_ORIGIN_JS_PATH'),(ORIGIN+':443/a','SAME_ORIGIN_OTHER_SPELLING'),
                       ('https://other.invalid/'+PRIVATE,'OTHER_ORIGIN'),('private','UNCLASSIFIED'),
                       ('https://person@staging.hirameki.dev/x','USERINFO_PRESENT'),(ORIGIN+'/a','SAME_ORIGIN_OTHER')]:
        assert spelling(value)==want
    assert [policy(x) for x in ({},{'referrerPolicy':''},{'referrerPolicy':[]},{'referrerPolicy':PRIVATE})]==['ABSENT','EMPTY','OTHER','OTHER']
    print(json.dumps(dict(passed=True,mode='MODELED_RECEIVER_REAL_REJECTION_PATH',
                          pairedComparisons=20,unjoined=2,otherReasons=5,rawOutput=False)))

if __name__=='__main__':main()
