"""Counterfactuals at the normal controller entry; output contains no request value."""
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import launch,measure
from half_controls import receiver
from style_scope import STYLE_FIXTURE,scope_facts
from runtime import Stop

def attempt(uri,method='GET',ack=True,reverse=False,mark=True):
    w=receiver();w.witness='OTHER_FETCH';writes=[]
    w.source=SimpleNamespace(bound=True,child=SimpleNamespace(poll=lambda:0),send=writes.append)
    w.first_html_id='d';w.first_html=b'fixture'
    w.resources['d']=dict(handle='dh',type='Document',url=measure.DOC,ack=ack);w.broker_replies.add('dh')
    r=dict(url=uri,method=method,headers={'Sec-Purpose':'prefetch'} if mark else {})
    a=dict(type='Other',requestId='n',frameId='f',loaderId='l',documentURL=measure.DOC,request=deepcopy(r))
    b=dict(resourceType='Fetch',requestId='h',networkId='n',frameId='f',request=deepcopy(r))
    seq=[('Network.requestWillBeSent',a),('Fetch.requestPaused',b)]
    try:
        for kind,q in reversed(seq) if reverse else seq:w.stage_event(kind,q,'s')
    except Stop as e:return str(e),len(writes),w.tally.get('prefetchScope')
    return 'PASS',len(writes),None

u=STYLE_FIXTURE
for rev in (False,True):
    assert attempt(u,reverse=rev)[:2]==('PASS',1)
    assert attempt(u.replace('.css','.js'),reverse=rev)[:2]==('PASS',1)
    assert attempt(u,ack=False,reverse=rev)[:2]==('STYLE_DOCUMENT',0)
    assert attempt(u,mark=False,reverse=rev)[:2]==('PY_MARKER',0)
for uri,verb,key,val in [(u,'HEAD','method','HEAD'),(u+'?v=abc','GET','query','PRESENT'),(u+'?','GET','query','EMPTY_DELIMITER'),
    (u+'#private','GET','fragment','PRESENT'),(u+'#','GET','fragment','EMPTY_DELIMITER'),(u.replace('https:','http:'),'GET','https',False),
    (u.replace('staging.','image.'),'GET','authority',False),(u.replace('/_nuxt/','/other/'),'GET','nuxtPrefix',False),
    (u.replace('.css','.json'),'GET','extension','JSON'),(u.replace('future','sub/future'),'GET','flatStyle',False)]:
    reason,n,facts=attempt(uri,verb)
    assert reason=='PY_PAIR_SCOPE' and n==0 and facts[key]==val
    assert 'private' not in json.dumps(facts) and '/' not in json.dumps(facts)
print(json.dumps(dict(mode='synthetic',bothOrders=2,positiveCSSAndJS=4,markerAndAckDenials=4,refusalAxisControls=10)))
