"""Counterfactuals at the real collector entry. All inbound payloads are synthetic."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json,sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from producer import use_once, require_prefetch_views
from half_controls import receiver,expect
from stage_config import DOC
from types import SimpleNamespace
from pair_facts import node_facts
from runtime import Stop

def run():
    url='https://staging.hirameki.dev/_nuxt/future.js'
    def staged():
        w=receiver();w.fixture_burst=True;w.witness='OTHER_FETCH'
        w.resources['main']={'handle':'doc','type':'Document'}
        sends=[]
        w.source=SimpleNamespace(bound=True,child=SimpleNamespace(poll=lambda:0),send=sends.append)
        req=lambda:{'url':url,'method':'GET','headers':{'Sec-Purpose':'prefetch'}}
        a=dict(requestId='n',request=req(),loaderId='l',frameId='f',documentURL=DOC,type='Other')
        b=dict(requestId='h',networkId='n',request=req(),frameId='f',resourceType='Fetch')
        return w,sends,a,b
    cases=[
        ('PY_RESOURCE_CLASS',lambda w,a,b:a.update(type='private-secret')),('PY_TYPE',lambda w,a,b:a.update(type='Prefetch')),('PY_WITNESS',lambda w,a,b:setattr(w,'witness','STRICT')),
        ('PY_MARKER',lambda w,a,b:b['request'].update(headers={'Purpose':'prefetch'})),
        ('PY_PAIR_SCOPE',lambda w,a,b:[p['request'].update(url=url.replace('future','unlisted-private')) for p in (a,b)]),
        ('PY_URL',lambda w,a,b:a['request'].update(url=url+'?private-secret')),
        ('PY_METHOD',lambda w,a,b:b['request'].update(method='HEAD')),
        ('PY_DOCUMENT',lambda w,a,b:a.update(documentURL=DOC+'private-secret')),
        ('PY_LOADER',lambda w,a,b:a.update(loaderId='private-secret')),('PY_FRAME',lambda w,a,b:b.update(frameId='private-secret')),
        ('PY_NETWORK_ABSENT',lambda w,a,b:b.pop('networkId')),('PY_NETWORK_INVALID',lambda w,a,b:b.update(networkId='')),
        ('PY_HANDLE_INVALID',lambda w,a,b:b.update(requestId='')),('PY_HANDLE_REUSED',lambda w,a,b:w.handles.add('h'))]
    def send(w,p,side):
        w.stage_event('Fetch.requestPaused' if side else 'Network.requestWillBeSent',p,'s')
    for code,change in cases:
        w,sends,a,b=staged();change(w,a,b)
        expect(code,lambda:(send(w,a,False),send(w,b,True)))
        assert not sends and 'private-secret' not in json.dumps(w.tally) and 'https:' not in json.dumps(w.tally)
        assert w.tally['pairFacts']['sessionOwned'] is True
        if code=='PY_MARKER':assert w.tally['pairFacts']['pauseMarked'] is False
        if code=='PY_TYPE':assert w.tally['pairFacts']['pauseMarked'] is True
    for reverse in (False,True):
        w,sends,a,b=staged()
        for p,side in ([(b,True),(a,False)] if reverse else [(a,False),(b,True)]):send(w,p,side)
        assert len(sends)==1 and w.resources['n']['type']=='Other' and w.resources['n']['pauseType']=='Fetch'
        expect('PY_NETWORK_REUSED',lambda:send(w,b,True))
        assert len(sends)==1 and w.tally['pairFacts']['priorPair'] and w.tally['pairFacts']['priorUrl']
    assert node_facts({'url':'private-secret'}) is None
    first={'network':'Other','fetch':'Fetch','pauseMarked':True}
    require_prefetch_views(first)
    for delta in ({'network':'Prefetch'},{'pauseMarked':False},{'fetch':'Other'}):
        expect('FIRST_PREFETCH_PROOF',lambda:require_prefetch_views({**first,**delta}))
    scope=dict(run='1',job='staging',attempt=1,closed=True,head='a'*40)
    for x,y,expected in [('STRICT','STRICT',None),('OTHER_FETCH','OTHER_FETCH','OTHER_FETCH'),
                         ('STRICT','OTHER_FETCH',None),('invalid','invalid',None),(None,None,None)]:
        with TemporaryDirectory() as t:
            d=Path(t)
            for n,obs in [('closed',x),('jit',y)]:
                v=dict(scope,inlineControl="PERCENT_AND_RECT_RENDERED")
                if obs is not None:v['pairWitness']=obs
                if n=='jit':v['issued']=int(time.time()*1000)
                (d/(n+'.json')).write_text(json.dumps(v))
            if expected:assert use_once(d,scope)==expected
            else:expect('JIT',lambda:use_once(d,scope));assert not (d/'consumed').exists()
    print(json.dumps(dict(passed=True,deniedBeforeSidecar=len(cases),acceptedOrders=2,witnessEnvelopeCases=5,rawOutput=False)))
if __name__=='__main__':run()
