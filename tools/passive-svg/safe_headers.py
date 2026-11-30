"""Bound the native CDP envelope before forwarding any public fields to the controller sidecar."""
import re
from urllib.parse import urlsplit

PUBLIC={'user-agent','origin','referer','purpose','sec-purpose'}
CREDENTIAL={'authorization','proxy-authorization','cookie','cookie2','x-api-key','x-goog-api-key'}
SYNTAX=re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]{1,128}")
VALUE=re.compile(r'[\x20-\x7e]{0,8192}')
ORIGINS={'https://staging.hirameki.dev','https://image.hirameki.dev','https://static.cloudflareinsights.com'}

def select_headers(headers,url):
    if not isinstance(headers,dict) or len(headers)>128:raise ValueError('HEADER_SYNTAX')
    seen=set(); public={}; size=0
    for name,value in headers.items():
        if not isinstance(name,str) or not SYNTAX.fullmatch(name) or not isinstance(value,str) or not VALUE.fullmatch(value):
            raise ValueError('HEADER_SYNTAX')
        size+=len(name)+len(value)
        if size>32768:raise ValueError('HEADER_SYNTAX')
        k=name.lower()
        if k in seen:raise ValueError('HEADER_DUPLICATE')
        seen.add(k)
        if k in CREDENTIAL:raise ValueError('CREDENTIAL')
        if k in {'content-length','transfer-encoding','proxy-connection','upgrade'}:raise ValueError('HEADER_SHAPE')
        if k=='host':
            try:authority=urlsplit(url).netloc
            except (ValueError,TypeError):raise ValueError('HEADER_AUTHORITY') from None
            if value!=authority:raise ValueError('HEADER_AUTHORITY')
        if k in PUBLIC:public[k]=value
    return public

class PathLabels:
    """Aliases are sequential within this one collection. No unknown destination is retained."""
    def __init__(self):self.paths={}
    def label(self,url):
        unknown={'pathRef':'UNKNOWN'}
        if not isinstance(url,str) or len(url)>8192:return unknown
        try:u=urlsplit(url)
        except ValueError:return unknown
        origin=u.scheme+'://'+u.netloc
        if origin not in ORIGINS or not u.path.startswith('/') or u.fragment:return unknown
        key=(origin,u.path)
        if key not in self.paths:
            if len(self.paths)>=400:return unknown
            self.paths[key]='P%03d'%(len(self.paths)+1)
        out={'pathRef':self.paths[key]}
        if origin=='https://staging.hirameki.dev' and u.path=='/ja/':out['publicPath']='/ja/'
        return out

def unique_members(pairs):
    # CDP's JSON writer emits unique object members. Retain this property before
    # a Python dictionary would silently overwrite the first occurrence.
    from runtime import Stop
    out={}
    for key,value in pairs:
        if key in out:raise Stop('HEADER_DUPLICATE' if key.lower() in PUBLIC else 'DUPLICATE_MEMBER')
        out[key]=value
    return out
