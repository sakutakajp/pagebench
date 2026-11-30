"""Only finite enums, booleans and absence cross the refusal boundary."""
from stage_config import DOC

PY_FAULTS=set('PY_RESOURCE_CLASS PY_NETWORK_ABSENT PY_NETWORK_INVALID PY_OWNER_LOADER PY_FRAME PY_NETWORK_REUSED PY_LOADER PY_DOCUMENT PY_REPEAT_START PY_REPEAT_PAUSE PY_HANDLE_INVALID PY_HANDLE_REUSED PY_TYPE PY_WITNESS PY_MARKER PY_URL PY_METHOD PY_PAIR_SCOPE'.split())
JS_FAULTS=set('JS_START_TYPE JS_PAUSE_TYPE JS_OWNER_SESSION JS_OWNER_FRAME JS_OWNER_LOADER JS_START_SESSION JS_PAUSE_SESSION JS_START_FRAME JS_PAUSE_FRAME JS_LOADER JS_HANDLE JS_NETWORK_ID JS_PAUSE_NETWORK_ID JS_NETWORK_EQUAL JS_URL JS_METHOD JS_DOCUMENT JS_TYPE JS_WITNESS JS_MARKER JS_PAIR_SCOPE JS_POLICY_KIND'.split())
TYPES=set('Document Stylesheet Image Media Font Script TextTrack XHR Fetch Prefetch EventSource WebSocket Manifest SignedExchange Ping CSPViolationReport Preflight FedCM Other'.split())
BASE='https://staging.hirameki.dev'
ROUTES={DOC:'DOCUMENT',BASE+'/_nuxt/future.js':'MARKED_LINK',BASE+'/_nuxt/burst.css':'STYLE',BASE+'/_nuxt/burst.woff2':'FONT',
        **{BASE+'/_nuxt/burst-'+str(i)+'.js':'ASYNC_SCRIPT' for i in range(8)},
        **{'https://image.hirameki.dev/burst-'+str(i)+'.svg':'IMAGE' for i in range(6)}}

def safe_type(v):
    return 'ABSENT' if v is None else v if isinstance(v,str) and v in TYPES else 'OTHER_ENUM'

def facts(a,b,frame,loader,session_owned,side,known,closed,fixture,url):
    def same(x,y):
        return None if x is None or y is None else x==y
    def field(row,k):
        return (row or {}).get(k)
    def request(row,k):
        return ((row or {}).get('request') or {}).get(k)
    headers=request(b,'headers')
    marks=[v for k,v in headers.items() if isinstance(k,str) and k.lower()=='sec-purpose'] if isinstance(headers,dict) and len(headers)<=128 else None
    return dict(side=side,pauseMarked=None if marks is None else marks==['prefetch'],networkType=safe_type(field(a,'type')),fetchType=safe_type(field(b,'resourceType')),
                sessionOwned=session_owned,startFrame=same(field(a,'frameId'),frame),pauseFrame=same(field(b,'frameId'),frame),
                loader=same(field(a,'loaderId'),loader),document=same(field(a,'documentURL'),DOC),
                network=same(field(a,'requestId'),field(b,'networkId')),url=same(request(a,'url'),request(b,'url')),
                method=same(request(a,'method'),request(b,'method')),priorPair=known,priorDisposition=closed,
                fixtureRoute=ROUTES.get(url,'UNLISTED') if fixture and isinstance(url,str) else 'NOT_CLASSIFIED')

def node_facts(v):
    flags={'startSession','pauseSession','startFrame','pauseFrame','loader','network','url','method','document'}
    if not isinstance(v,dict) or set(v)!=flags|{'networkType','fetchType'}:return None
    if any(v[k] is not None and type(v[k]) is not bool for k in flags):return None
    return {**{k:v[k] for k in flags},**{k:v[k] if v[k] in ('ABSENT','OTHER_ENUM') else safe_type(v[k]) for k in ('networkType','fetchType')}}
