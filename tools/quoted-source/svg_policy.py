"""Finite percent-encoded SVG language for data Image observations. No resolver or I/O."""
import re
import base64
import json
import shutil
import subprocess
from pathlib import Path
from urllib.parse import unquote_to_bytes
from xml.parsers import expat

NS='http://www.w3.org/2000/svg'
NUMBER=r'-?(?:0|[1-9][0-9]{0,3})(?:\.[0-9]{1,4})?'
TOKEN=re.compile(NUMBER)
MAX_LOCAL=16

class Unsupported(ValueError):pass

def need(ok,label):
    if not ok:raise Unsupported(label)

def numbers(text):
    need(re.fullmatch(NUMBER+'(?:(?: *, *| +)'+NUMBER+')*',text,re.ASCII),'GEOMETRY')
    values=[float(v) for v in TOKEN.findall(text)]
    need(len(values)<=128 and all(abs(v)<=2048 for v in values),'GEOMETRY')
    return values

def scalar(text,low,high):
    v=numbers(text)
    return len(v)==1 and low<=v[0]<=high

def path_data(text):
    # Explicit opcodes and arities only; no implicit repeats or URL-like operands.
    sizes={'M':2,'L':2,'H':1,'V':1,'Q':4,'C':6,'Z':0}
    need(0<len(text)<=2048 and text[0] in 'Mm','GEOMETRY')
    commands=list(re.finditer(r'[A-Za-z]',text))
    need(1<len(commands)<=64,'GEOMETRY')
    for i,c in enumerate(commands):
        arity=sizes.get(c[0].upper())
        need(arity is not None,'PATH_COMMAND')
        arg=text[c.end():commands[i+1].start() if i+1<len(commands) else None].strip()
        need((not arg and arity==0) or (arg and len(numbers(arg))==arity),'GEOMETRY')

PAINT={'fill','stroke','fill-rule','stroke-width','stroke-linecap','stroke-linejoin','opacity','fill-opacity','stroke-opacity'}
GEOM={'svg':{'width','height','viewBox'},'g':set(),'rect':{'x','y','width','height','rx','ry'},
      'circle':{'cx','cy','r'},'ellipse':{'cx','cy','rx','ry'},'path':{'d'},
      'line':{'x1','y1','x2','y2'},'polygon':{'points'},'polyline':{'points'}}
REQUIRED={'rect':{'width','height'},'circle':{'r'},'ellipse':{'rx','ry'},'path':{'d'},
          'line':{'x1','y1','x2','y2'},'polygon':{'points'},'polyline':{'points'}}

def passive_bytes(url):
    need(type(url) is str and len(url)<=8192,'URL_LIMIT')
    head,sep,s=url.partition(',')
    need(head in ('data:image/svg+xml','data:image/svg+xml;charset=utf-8') and sep and '%' in s,'PERCENT_FORM')
    need(re.fullmatch(r"(?:[A-Za-z0-9._~!$'()*+,;=:/@-]|%[0-9a-fA-F]{2})+",s,re.ASCII),'PERCENT_FORM')
    data=unquote_to_bytes(s)
    need(0<len(data)<=4096 and all(32<=b<127 or b in (9,10,13) for b in data),'DECODE_LIMIT')
    need(b'<!' not in data and b'<?' not in data and b'&' not in data,'DECLARATION_OR_ENTITY')
    parser=expat.ParserCreate(namespace_separator='|')
    stack=[];count=leaves=declarations=0
    def namespace(prefix,uri):
        nonlocal declarations
        declarations+=1
        need(not stack and declarations==1 and prefix is None and uri==NS,'NAMESPACE')
    def start(name,attrs):
        nonlocal count,leaves
        count+=1
        need(count<=48 and len(stack)<6 and len(attrs)<=18,'STRUCTURE_LIMIT')
        need(name.startswith(NS+'|'),'NAMESPACE')
        tag=name[len(NS)+1:]
        need(tag in GEOM,'ELEMENT')
        need((not stack and tag=='svg') or (stack and stack[-1] in ('svg','g') and tag!='svg'),'NESTING')
        need(set(attrs)<=GEOM[tag]|PAINT,'ATTRIBUTE')
        need(REQUIRED.get(tag,set())<=set(attrs),'GEOMETRY')
        if tag=='svg':
            need(('width' in attrs)==('height' in attrs) and ('viewBox' in attrs or 'width' in attrs),'GEOMETRY')
        elif tag!='g':leaves+=1
        for k,v in attrs.items():
            if k in ('fill','stroke'):need(v in ('none','black','white') or re.fullmatch(r'#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?',v),'PAINT')
            elif k=='fill-rule':need(v in ('evenodd','nonzero'),'PAINT')
            elif k=='stroke-linecap':need(v in ('butt','square','round'),'PAINT')
            elif k=='stroke-linejoin':need(v in ('round','miter','bevel'),'PAINT')
            elif k.endswith('opacity'):need(scalar(v,0,1),'PAINT')
            elif k=='stroke-width':need(scalar(v,0,64),'PAINT')
            elif k=='d':path_data(v)
            elif k=='viewBox':
                a=numbers(v);need(len(a)==4 and min(a[2:])>0,'GEOMETRY')
            elif k=='points':
                a=numbers(v);need(len(a)>= (6 if tag=='polygon' else 4) and len(a)%2==0,'GEOMETRY')
            elif k in ('width','height','rx','ry','r'):need(scalar(v,0,1024) and (tag!='svg' or float(v)>0),'GEOMETRY')
            else:need(scalar(v,-2048,2048),'GEOMETRY')
        stack.append(tag)
    parser.StartNamespaceDeclHandler=namespace
    parser.StartElementHandler=start
    parser.EndElementHandler=lambda name:stack.pop()
    parser.CharacterDataHandler=lambda t:need(not t.strip(),'TEXT')
    try:parser.Parse(data,True)
    except expat.ExpatError:raise Unsupported('XML') from None
    need(declarations==1 and leaves>0 and not stack,'STRUCTURE')
    return data

SOURCE_FORMS={'QUOTED_LITERAL','QUOTED_HTML_REF'}
SOURCE_ERRORS={'DOCUMENT','SOURCE_LIMIT','HTML_PARSE','SOURCE_MISSING','AMBIGUOUS_SOURCE',
               'SOURCE_CONTEXT','SOURCE_TOKEN','SOURCE_REFERENCE','SOURCE_SPELLING'}

def source_proofs(doc,urls,node=None):
    need(type(doc) is bytes and 0<len(doc)<=262144,'DOCUMENT')
    need(0<len(urls)<=MAX_LOCAL and len(set(urls))==len(urls),'AMBIGUOUS_SOURCE')
    bodies=[passive_bytes(url) for url in urls]
    images=[dict(url=u,bytes=base64.b64encode(v).decode('ascii')) for u,v in zip(urls,bodies)]
    packet=json.dumps(dict(document=base64.b64encode(doc).decode('ascii'),images=images),separators=(',',':')).encode()
    need(len(packet)<=524288,'SOURCE_LIMIT')
    exe=node or shutil.which('node')
    need(bool(exe),'SOURCE_PARSER')
    try:
        reply=subprocess.run([exe,'--max-old-space-size=96',str(Path(__file__).with_name('html-source.cjs'))],
            input=packet,capture_output=True,close_fds=True,timeout=2,cwd='/',env={'LANG':'C'})
        need(0<len(reply.stdout)<=1024,'SOURCE_PARSER')
        result=json.loads(reply.stdout)
    except (OSError,subprocess.TimeoutExpired,UnicodeError,json.JSONDecodeError):
        raise Unsupported('SOURCE_PARSER') from None
    if reply.returncode:
        reason=result.get('error') if isinstance(result,dict) else None
        raise Unsupported(reason if reason in SOURCE_ERRORS else 'SOURCE_PARSER')
    forms=result.get('forms') if isinstance(result,dict) else None
    need(type(forms) is list and len(forms)==len(urls) and all(f in SOURCE_FORMS for f in forms),'SOURCE_PARSER')
    return list(zip(bodies,forms))

def validate_source(doc,url):
    return source_proofs(doc,[url])[0][0]
