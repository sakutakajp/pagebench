"""Finite observations after a cache refusal. No authority or access to a transport."""
from urllib.parse import urlsplit
from stage_config import DOC
from pair_facts import safe_type

ORIGINS = {'staging.hirameki.dev':'STAGING','image.hirameki.dev':'IMAGE',
           'static.cloudflareinsights.com':'BEACON'}
RASTER = {'image/png','image/jpeg','image/gif','image/webp','image/avif'}

def destination(url,route):
    if not isinstance(url,str) or not 0<len(url)<=8192 or any(ord(c)<33 or ord(c)==127 for c in url):
        return 'UNKNOWN','UNKNOWN'
    if url[:5].lower()=='data:':
        prefix,comma,_=url[5:].partition(',')
        if not comma or len(prefix)>96:return 'DATA','OTHER_DATA'
        mime=prefix.partition(';')[0].lower()
        if mime in RASTER:return 'DATA','RASTER_DECLARED'
        if mime=='image/svg+xml':return 'DATA','SVG_DECLARED'
        return 'DATA','OTHER_DATA'
    try:u=urlsplit(url)
    except ValueError:return 'UNKNOWN','UNKNOWN'
    if u.scheme=='https':
        host=next((h for h in ORIGINS if u.netloc in (h,h+':443')),None)
        if host and not u.fragment and '\\' not in url:
            return ORIGINS[host],route(url)
        return 'OTHER_HTTPS','UNKNOWN'
    if u.scheme in ('blob','file','about'):return 'OTHER_LOCAL_SCHEME','UNKNOWN'
    return 'OTHER_SCHEME','UNKNOWN'

def pending_start_facts(n,frame,loader,waits,rows,replies,route):
    out=dict(start='ABSENT',destination='UNKNOWN',route='UNKNOWN',resourceType='UNKNOWN',
             method='UNKNOWN',priorExact='UNASSESSED',otherPendingStarts='UNASSESSED',bodySource='UNVERIFIED')
    a=waits.get(n,{}).get('start')
    if not a:return out
    if (a.get('requestId')!=n or a.get('frameId')!=frame or a.get('loaderId')!=loader or
            a.get('documentURL')!=DOC):
        out['start']='OWNER_CONFLICT'
        return out
    r=a.get('request') or {}
    url=r.get('url');method=r.get('method');kind=a.get('type')
    domain,category=destination(url,route)
    out.update(start='OWNED_NETWORK_START',destination=domain,route=category,
               resourceType=safe_type(kind),method=method if method in ('GET','HEAD') else 'UNKNOWN')
    exact=[v for k,v in rows.items() if k!=n and v.get('url')==url and
           v.get('method')==method and v.get('type')==kind]
    pending=0
    for k,w in waits.items():
        b=w.get('start')
        if k==n or not b or b.get('requestId')!=k or b.get('frameId')!=frame or b.get('loaderId')!=loader or b.get('documentURL')!=DOC:
            continue
        req=b.get('request') or {}
        if b.get('type')==kind and req.get('url')==url and req.get('method')==method:pending+=1
    out['otherPendingStarts']='NONE' if not pending else 'ONE' if pending==1 else 'MULTIPLE'
    if not exact:state='NONE'
    elif len(exact)>1:state='MULTIPLE'
    else:
        v=exact[0]
        if v.get('handle') not in replies:state='PAIRED_ONLY'
        elif v.get('ack') and v.get('response') and v.get('finished'):state='COMPLETED'
        elif v.get('ack'):state='FULFILL_ACK'
        else:state='BROKER_REPLY'
    out['priorExact']=state
    return out
