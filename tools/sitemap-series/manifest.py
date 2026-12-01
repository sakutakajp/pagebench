"""One bounded staging sitemap read. No page or asset transport."""
from collections import Counter, deque
import hashlib
import json
import re
import signal
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit, unquote_to_bytes
import xml.etree.ElementTree as ET

ORIGIN = 'https://staging.hirameki.dev'
ROOT = ORIGIN + '/sitemap.xml'
PRODUCTION = 'https://hirameki.dev'
NS = '{http://www.sitemaps.org/schemas/sitemap/0.9}'
DOCS, EACH, TOTAL, ROWS = 32, 4*1024*1024, 16*1024*1024, 50000

def serialized(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False).encode('ascii')

def digest(data):
    return hashlib.sha256(data).hexdigest()

def classification(value):
    if not isinstance(value,str) or not value or len(value.encode('utf8'))>2048 or any(ord(c)<33 or ord(c)>126 for c in value):
        return 'INVALID_SPELLING',None
    try:u=urlsplit(value)
    except ValueError:return 'INVALID_URI',None
    if u.username is not None or u.password is not None:return 'USERINFO',None
    if '?' in value or '#' in value:return 'QUERY_OR_FRAGMENT',None
    origin=u.scheme+'://'+u.netloc
    if origin not in (ORIGIN,PRODUCTION):return 'FOREIGN_ORIGIN',None
    p=u.path
    if not p.startswith('/') or '//' in p or origin+p!=value:return 'NONCANONICAL',None
    if not re.fullmatch(r'/[a-zA-Z0-9_./~%-]*',p) or re.search(r'%(?![0-9A-F]{2})',p):return 'UNSUPPORTED_PATH',None
    try:decoded=unquote_to_bytes(p).decode('utf8','strict')
    except UnicodeError:return 'UNSUPPORTED_ENCODING',None
    if any(s in ('.','..') for s in decoded.split('/')) or any(c in decoded for c in ('\\','?','#','%')) or decoded.count('/')!=p.count('/') or any(ord(c)<33 or ord(c)==127 for c in decoded):
        return 'UNSAFE_PATH',None
    return ('STAGING' if origin==ORIGIN else 'PRODUCTION_LOCATION'),p

def entries(raw):
    text=raw.decode('utf8','strict')
    if re.search(r'<!\s*(?:ENTITY|DOCTYPE)',text,re.I):raise ValueError('XML_DECLARATION')
    root=ET.fromstring(text)
    # The served XML uses singular /schema/. Preserve the discrepancy. Recognize this
    # spelling only for inventory; it grants no destination or navigation authority.
    ns = NS if root.tag in (NS+'urlset',NS+'sitemapindex') else '{http://www.sitemaps.org/schema/sitemap/0.9}'
    if root.tag not in (ns+'urlset',ns+'sitemapindex'):raise ValueError('XML_ROOT')
    index=root.tag==ns+'sitemapindex'
    if any(not isinstance(e.tag,str) or not e.tag.startswith(ns) for e in root.iter()):raise ValueError('MIXED_NAMESPACE')
    return ns,index,root

def locations(ns,index,root):
    for child in root:
        if child.tag!=ns+('sitemap' if index else 'url'):raise ValueError('XML_ENTRY')
        loc=child.findall(ns+'loc')
        yield index,loc[0].text if len(loc)==1 and not len(loc[0]) and not loc[0].attrib else None

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def get_xml(url,budget):
    kind,path=classification(url)
    if kind!='STAGING' or not path.endswith('.xml'):raise ValueError('XML_DESTINATION')
    client=urllib.request.build_opener(NoRedirect())
    client.addheaders=[]
    req=urllib.request.Request(url,headers={'Accept':'application/xml,text/xml','Accept-Encoding':'identity'},method='GET')
    with client.open(req,timeout=8) as response:
        h=response.headers
        if (response.status!=200 or response.url!=url or h.get_content_type() not in ('application/xml','text/xml') or
            len(h.get_all('Content-Type',[]))!=1 or h.get('Content-Encoding','identity').lower()!='identity' or
            any(h.get_all(k) for k in ('Set-Cookie','Location','WWW-Authenticate','Upgrade'))):raise ValueError('XML_RESPONSE')
        data=response.read(min(EACH,budget)+1)
        if len(data)>min(EACH,budget) or not data or h.get('Content-Length') not in (None,str(len(data))):raise ValueError('XML_SIZE')
        return data

def collect(load):
    queue=deque([ROOT]);scheduled={ROOT};documents=[];total=0;seen=0;counts=Counter()
    unique_urls=set();staging=[];excluded=[];missing=Counter();index_exclusions=Counter()
    while queue:
        url=queue.popleft()
        raw=load(url,TOTAL-total)
        if not 0<len(raw)<=min(TOTAL-total,EACH):raise ValueError('XML_SIZE')
        total+=len(raw);n=0
        ns,index,root=entries(raw)
        for index,loc in locations(ns,index,root):
            seen+=1;n+=1
            if seen>ROWS:raise ValueError('ENTRY_LIMIT')
            k,p=classification(loc)
            if index:
                if k!='STAGING' or not p.endswith('.xml'):
                    index_exclusions[k if k!='STAGING' else 'NON_XML']+=1;continue
                if loc in scheduled:counts['REPEATED_INDEX']+=1;continue
                if len(scheduled)>=DOCS:raise ValueError('DOCUMENT_LIMIT')
                scheduled.add(loc);queue.append(loc);continue
            counts['URL_ENTRIES']+=1
            if p is None:missing[k]+=1;continue
            if loc in unique_urls:counts['DUPLICATES']+=1;continue
            unique_urls.add(loc)
            if k=='STAGING':staging.append(loc)
            else:excluded.append(loc)
        documents.append({'url':url,'sha256':digest(raw),'bytes':len(raw),'entries':n,'namespace':'STANDARD' if ns==NS else 'NONSTANDARD_SINGULAR_SCHEMA'})
    manifest={'format':'pagebench-sitemap-manifest-v1','origin':ORIGIN,'root':ROOT,
              'eligible':sorted(staging),'excluded_production':sorted(excluded),
              'other_excluded_entries':dict(missing),'skipped_index_entries':dict(index_exclusions),
              'duplicates':counts['DUPLICATES'],'repeated_indexes':counts['REPEATED_INDEX'],
              'url_entries':counts['URL_ENTRIES']}
    return manifest,documents

if __name__=='__main__':
    from pathlib import Path
    def deadline(*unused):raise TimeoutError('DEADLINE')
    signal.signal(signal.SIGALRM,deadline);signal.alarm(45)
    if len(sys.argv)!=2:raise SystemExit('output directory required')
    m,docs=collect(get_xml);signal.alarm(0)
    dest=Path(sys.argv[1]);dest.mkdir(exist_ok=False)
    buf=serialized(m)
    (dest/'manifest.json').write_bytes(buf)
    (dest/'sources.json').write_bytes(serialized(docs))
    print(json.dumps({'manifest_sha256':digest(buf),'eligible':len(m['eligible']),'production':len(m['excluded_production']),
          'unique_recognized':len(m['eligible'])+len(m['excluded_production']),'raw_entries':m['url_entries'],'duplicates':m['duplicates'],
          'other':m['other_excluded_entries'],'skipped_indexes':m['skipped_index_entries'],'docs':len(docs),'bytes':sum(d['bytes'] for d in docs)}))
