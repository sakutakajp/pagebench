"""Synthetic inputs at the actual paired-half collector. No sockets or Chrome."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode
import sys, json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import launch,measure
from half_controls import receiver
from runtime import Stop
from content_scope import content_url
assert Path(measure.__file__).parent==Path(__file__).resolve().parent
url='https://staging.hirameki.dev/api/_content/query/fixture.json?'+urlencode({'_params':json.dumps(
    {'first':True,'sort':[{'_stem':1,'$numeric':True}],'where':[{'_path':'/ja'}]})})
def exercise(mutation,reverse=False):
    w=receiver(); assert isinstance(w,measure.Measure)
    w.resources['main']={'handle':'doc','type':'Document'}
    sends=[];w.source=SimpleNamespace(bound=True,child=SimpleNamespace(poll=lambda:0),send=sends.append)
    req=dict(url=url,method='GET',headers={})
    a=dict(type='Fetch',requestId='n',frameId='f',loaderId='l',documentURL=measure.DOC,request=deepcopy(req))
    b=dict(resourceType='XHR',requestId='h',networkId='n',frameId='f',request=deepcopy(req))
    mutation(a,b)
    steps=[('Network.requestWillBeSent',a),('Fetch.requestPaused',b)]
    try:
        for m,p in reversed(steps) if reverse else steps:
            w.stage_event(m,p,'foreign' if p.get('foreign') else 's')
    except Stop:return len(sends),False
    return len(sends),'contentPause' in w.resources.get('n',{})
changes=[
 lambda a,b:(a.update(type='XHR'),b.update(resourceType='Fetch')),lambda a,b:b.update(frameId='x'),
 lambda a,b:a.update(loaderId='x'),lambda a,b:b.update(networkId='x'),lambda a,b:a.update(documentURL='x'),
 lambda a,b:a.update(foreign=True),lambda a,b:a['request'].update(method='HEAD'),
 lambda a,b:b['request'].update(hasPostData=True),lambda a,b:b['request'].update(headers={'Cookie':'fixture'}),
 lambda a,b:a['request'].update(headers={'Purpose':'prefetch'}),lambda a,b:b['request'].update(headers={'Sec-Purpose':'prefetch'}),
 lambda a,b:[p['request'].update(url=measure.DOC) for p in (a,b)],
 lambda a,b:[p['request'].update(url=url+'&other=1') for p in (a,b)]]
for reverse in (True,False):
    assert exercise(lambda a,b:None,reverse)==(1,True)
    for index,change in enumerate(changes):assert exercise(change,reverse)==(0,False),(index,reverse)
assert content_url(url) and not content_url(url.replace('%2Fja','%2Fnonexistent'))
# Cross-check all three existing registry categories with punctuation and optional encoding.
from urllib.parse import quote
from content_scope import DIRECTORY_WHERE,ROUTES
for where,opts in (([{'_path':next(p for p in ROUTES if p!='/ja')}],{'first':True}),
                   (DIRECTORY_WHERE,{'only':['_path','title','description','category']})):
    body=json.dumps({**opts,'sort':[{'_file':1,'$numeric':True}],'where':where})
    for encoded in (body,quote(body,safe='')):
        assert content_url(url.split('?')[0]+'?'+urlencode({'_params':encoded}))
print(json.dumps(dict(mode='synthetic',positiveOrders=2,zeroPairWrites=2*len(changes),registryVariants=4)))
