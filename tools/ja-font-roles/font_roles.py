"""Read the owned, settled page after tracing. No web-font load or page mutation."""
import base64
import hashlib
import json
import os
from pathlib import Path
import stat
from urllib.parse import quote

from protocol import Wire
from runtime import Stop, build as original_build, put

PLATFORM_SHA='34b41de3f65166440ea2ce40121eb1c9b9c2bb92d188bd32a8e6091cd92316db'
DOC='https://staging.hirameki.dev/ja/'
ORIGIN='https://staging.hirameki.dev'
TITLE='使いたいツールが、すぐ見つかる。'
SYSTEM='NotoSansJP-Regular'
HEADING='main#home-content section.home-intro h1#home-title'
# Selector, expected text, CSS face, fallback, OpenType PS name, URL, length, digest.
def sample(cl,text,family,fallback,ps,asset,n,digest):
    return ('main#home-content .featured-grid a.font-card span.font-sample.'+cl,
            text,family,fallback,ps,ORIGIN+quote('/font/'+asset),n,digest)
LIVE=(
    sample('sample-serif','一期一会','HomeSerif','serif','NotoSerifJP-Regular','NotoSerifJP_一期一会.woff',1976,'650443674a0921f23baf40f243b502bd8d13ccccdfb36d3ee13f4a641d3d270d'),
    sample('sample-sans','晴耕雨読','HomeSans','sans-serif','NotoSansJP-Regular','NotoSansJP_晴耕雨読.woff',2152,'5d0c1104dbe8b63d7a0bb29be22ea1fc51f04d19034b6250a5d476735fcc6f8d'),
    sample('sample-cursive','Hello','HomeCursive','cursive','Damion','Damion-Regular.ttf',44864,'3bc99d622fe2f7ce03cbaa572ea023c37fa305070e9d0479bd9147116e7e8a96'))
FIX=(('main#home-content span.font-sample.fixture-custom','ABC','Joint','sans-serif','DejaVuSans',
      ORIGIN+'/_nuxt/burst.woff2',258624,'a75044e4dab293c1ac7f8eba9f20df03f183f41b9319054f43b955959981632a'),)
NEG='main#home-content span.fixture-missing'

def install_font(root):
    # Existing checked private root only. No host fontconfig change or font mount.
    target=Path('/usr/share/fonts/NotoSansJP-Regular.otf')
    parent=root/target.parent.relative_to('/')
    if parent.resolve()!=parent or not parent.is_dir():raise Stop('FONT_FILE')
    font_path=Path(__file__).with_name(target.name)
    with os.fdopen(os.open(font_path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        src=os.fstat(f.fileno())
        if not stat.S_ISREG(src.st_mode) or src.st_size!=4548208:raise Stop('FONT_FILE')
        data=f.read(src.st_size+1)
    if len(data)>5000000 or hashlib.sha256(data).hexdigest()!=PLATFORM_SHA:raise Stop('FONT_FILE')
    dest=put(root,target,data)
    st=dest.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)!=0o444:
        raise Stop('FONT_FILE')

def build_root(root,native,evidence):
    result=original_build(root,native,evidence)
    install_font(root)
    return result

def capture(w,rec,packet):
    if rec.get('type')!='Font':return
    for _,_,_,_,_,url,n,_ in (FIX if w.fixture_burst else LIVE):
        if rec.get('url')==url and rec.get('method')=='GET' and rec['bytes']==n:
            retained=getattr(w,'_retained_font_urls',None)
            if retained is None:w._retained_font_urls=retained=set()
            if url in retained:return  # delivered() still rejects duplicate observations.
            retained.add(url)
            rec['fontBody']=packet['body']  # bounded known size; never included in report or log

def delivered(w,spec):
    _,_,_,_,_,url,n,sha=spec
    rows=[r for r in w.resources.values() if r.get('url')==url and r.get('type')=='Font']
    if len(rows)!=1:return False
    r=rows[0];h=r['handle']
    if not (r.get('pauseType')=='Font' and r.get('method')=='GET' and r.get('bytes')==n
            and r.get('ack') is True and r.get('finished') is True and r.get('response') is True
            and h in w.closed_dispatch and h in w.broker_replies and 'fontBody' in r):return False
    body=base64.b64decode(r['fontBody'],validate=True)
    return len(body)==n and hashlib.sha256(body).hexdigest()==sha

def glyphs(rows,ps,custom,lo,hi,allow_spaces=False):
    if not isinstance(rows,list) or not 1<=len(rows)<=16:return False
    matched=spaces=0
    for r in rows:
        if not isinstance(r,dict) or type(r.get('glyphCount')) is not int or not 0<=r['glyphCount']<=64:return False
        count=r['glyphCount']
        if count==0:continue
        if r.get('isCustomFont') is not custom:return False
        if r.get('postScriptName')==ps:matched+=count
        elif allow_spaces and r.get('postScriptName')=='DejaVuSans':spaces+=count
        else:return False
    return lo<=matched<=hi and spaces<=2

def audit_rows(rows):
    # Called only after exact role verification. Do not retain arbitrary Chrome font metadata.
    return [{k:r[k] for k in ('isCustomFont','glyphCount','postScriptName')}
            for r in rows if r['glyphCount']>0]

def expression(fixture):
    specs=FIX if fixture else LIVE
    items=[[HEADING,TITLE,'','']]+[list(x[:4]) for x in specs]
    if fixture:items.append([NEG,'使','Joint','sans-serif'])
    return """(()=>{const specs=SPEC;const family=v=>v.trim().replace(/^["']|["']$/g,'').toLowerCase();
const stack=v=>v.split(',').map(family).join(',');
if(location.href!==TARGET||document.documentElement.lang!=='ja'||document.visibilityState!=='visible')return 'DOCUMENT';
if(document.fonts.status!=='loaded'||Array.from(document.fonts).some(f=>f.status==='error'))return 'FONTS_STATE';
for(const [selector,text,face,last] of specs){
 const nodes=document.querySelectorAll(selector);if(nodes.length!==1)return 'NODE_COUNT';
 const n=nodes[0],heading=face==='';if(n.textContent.replace(/\\s+/g,'')!==text||(!heading&&n.childElementCount!==0)||
 (heading&&!(n.childElementCount===1&&n.firstElementChild.tagName==='BR')))return 'TEXT';
 const box=n.getBoundingClientRect();if(!n.checkVisibility({opacityProperty:true,visibilityProperty:true,contentVisibilityAuto:true})||
 !(box.width>0&&box.height>0))return 'VISIBILITY';
 const actual=stack(getComputedStyle(n).fontFamily);
 if(heading){if(actual!=='system-ui,-apple-system,blinkmacsystemfont,segoe ui,sans-serif')return 'HEADING_STACK';}
 else{if(actual!==face.toLowerCase()+','+last)return 'SAMPLE_STACK';
 if(!Array.from(document.fonts).some(f=>family(f.family)===face.toLowerCase()&&f.status==='loaded'))return 'FACE_STATE';}
}return 'MATCH';})()""".replace('SPEC',json.dumps(items)).replace('TARGET',json.dumps(DOC))

def verify_render(w,root,heading):
    fixture=w.fixture_burst;specs=FIX if fixture else LIVE
    fact=w.tally['fontPresentation']=dict(result='IN_PROGRESS',heading=False,customSamples=0,deliveredSamples=0)
    def need(ok,label):
        if not ok:
            fact['result']=label
            raise Stop('FONT_ROLE')
    def owned():
        need(w.trace_phase=='SEALED' and w.owner.granted and not w.owner.closing and w.owner.session==w.session
             and w.frame_read(DOC)==(w.frame_key,w.loader),'OWNER')
    owned()
    cmd=Wire.send(w,'Page.createIsolatedWorld',{'frameId':w.frame_key,'worldName':'PagebenchFontRolesV2'},w.session)
    while (res:=w.pump(cmd,w.session)) is None:pass
    ctx=res.get('executionContextId');need(type(ctx) is int and ctx>0,'WORLD')
    reply=w.call('Runtime.evaluate',{'contextId':ctx,'returnByValue':True,'timeout':2000,
        'allowUnsafeEvalBlockedByCSP':False,'expression':expression(fixture)},w.session)
    value=reply.get('result',{}).get('value')
    labels=('DOCUMENT','FONTS_STATE','NODE_COUNT','TEXT','VISIBILITY','HEADING_STACK','SAMPLE_STACK','FACE_STATE')
    need('exceptionDetails' not in reply and value=='MATCH',value if value in labels else 'EVALUATION')
    def node(selector):
        result=w.call('DOM.querySelector',{'nodeId':root,'selector':selector},w.session)
        n=result.get('nodeId');need(type(n) is int and n>0,'NODE_LOOKUP');return n
    def platform(n):
        return w.call('CSS.getPlatformFontsForNode',{'nodeId':n},w.session).get('fonts')
    need(node(HEADING)==heading,'HEADING_NODE')
    heading_fonts=platform(heading)
    need(glyphs(heading_fonts,SYSTEM,False,len(TITLE),len(TITLE)+2,True),'HEADING_GLYPHS')
    w.font_evidence={'fixture':fixture,'heading':audit_rows(heading_fonts),'samples':[]}
    stable_nodes=[(HEADING,heading)]
    fact['heading']=True
    for spec in specs:
        need(delivered(w,spec),'SAMPLE_DELIVERY');fact['deliveredSamples']+=1
        target=node(spec[0]);rows=platform(target)
        need(glyphs(rows,spec[4],True,len(spec[1]),len(spec[1])),'SAMPLE_GLYPHS')
        record=next(r for r in w.resources.values() if r['url']==spec[5] and r['type']=='Font')
        w.font_evidence['samples'].append(dict(network=record['network'],body=record.pop('fontBody'),fonts=audit_rows(rows)))
        stable_nodes.append((spec[0],target))
        fact['customSamples']+=1
    if fixture:
        neg=platform(node(NEG))
        need(glyphs(neg,SYSTEM,False,1,1) and not glyphs(neg,FIX[0][4],True,1,1),'NEGATIVE_CONTROL')
    need(all(node(selector)==key for selector,key in stable_nodes),'NODE_CHANGED')
    repeat=w.call('Runtime.evaluate',{'contextId':ctx,'returnByValue':True,'timeout':2000,
        'allowUnsafeEvalBlockedByCSP':False,'expression':expression(fixture)},w.session)
    need('exceptionDetails' not in repeat and repeat.get('result',{}).get('value')=='MATCH','DOM_CHANGED')
    owned()
    fact['result']='FIXTURE_VERIFIED' if fixture else 'STAGE_VERIFIED'
    return True
