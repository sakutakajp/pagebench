"""Read-only evidence. Neither document bytes nor browser URL leave the controller."""
import base64
from html.parser import HTMLParser
import re
from urllib.parse import unquote_to_bytes

# Deliberately one closed constant, never an allowlist of arbitrary SVG markup.
PIXELS = b'<svg xmlns="http://www.w3.org/2000/svg" width="2" height="2"><rect width="2" height="2" fill="#318b4e"/></svg>'
FIXTURE_URL = 'data:image/svg+xml;base64,' + base64.b64encode(PIXELS).decode('ascii')
DOC_LIMIT = 256 * 1024
URL_LIMIT = 8192

def representation(url):
    if not isinstance(url,str) or len(url)>URL_LIMIT:
        return 'OUT_OF_BOUND',None
    prefix,comma,value=url.partition(',')
    if not comma or not value or prefix.lower().split(';')[0]!='data:image/svg+xml':
        return 'OTHER',None
    if prefix=='data:image/svg+xml;base64':
        try: decoded=base64.b64decode(value,validate=True)
        except ValueError:return 'AMBIGUOUS',None
        return ('BASE64',decoded) if base64.b64encode(decoded).decode()==value else ('AMBIGUOUS',None)
    if prefix not in ('data:image/svg+xml','data:image/svg+xml;charset=utf-8'):
        return 'OTHER_PARAMETERS',None
    if not value.isascii() or any(ord(c)<32 or c in '#?' for c in value):
        return 'AMBIGUOUS',None
    if '%' not in value:return 'PLAIN_ASCII',value.encode('ascii')
    if re.search(r'%(?![0-9a-fA-F]{2})',value):return 'AMBIGUOUS',None
    return 'PERCENT',unquote_to_bytes(value)

def shape(decoded):
    # Public diagnostic labels only. Never interpret or resolve XML, CSS or references.
    if decoded is None:return 'UNASSESSED'
    if decoded==PIXELS:return 'FIXTURE_RECT'
    if len(decoded)>URL_LIMIT or not decoded.isascii():return 'OTHER'
    if not re.fullmatch(rb'\s*<svg(?:\s[^<>]*)?>[^<>]*<(?:path|rect|circle|g)\b.{0,8192}</svg>\s*',decoded,re.DOTALL):
        return 'OTHER'
    tags=set(re.findall(rb'<([A-Za-z_:][\w.:-]*)\b',decoded))
    if tags=={b'svg',b'path'}:return 'SVG_AND_PATH_TAGS'
    if tags=={b'svg',b'rect'}:return 'SVG_AND_RECT_TAGS'
    return 'OTHER_SVG_TAGS'

class Locations(HTMLParser):
    def __init__(self,url):
        super().__init__(convert_charrefs=True)
        self.url=url
        self.found=set()
        self.decoded=representation(url)[1]
        self.same_bytes=False
        self.text_kind=None
    def handle_starttag(self,tag,attrs):
        self.text_kind=tag if tag in ('script','style') else None
        for name,v in attrs:
            if tag=='img' and name=='src' and self.decoded is not None and v!=self.url and representation(v)[1]==self.decoded:
                self.same_bytes=True
            if not v or self.url not in v:continue
            if tag=='img' and name=='src' and v==self.url and len([k for k,_ in attrs if k=='src'])==1:
                self.found.add('IMG_SRC')
            elif name=='style':self.found.add('STYLE_ATTRIBUTE')
            else:self.found.add('OTHER_ATTRIBUTE')
    def handle_endtag(self,tag):
        if self.text_kind==tag:self.text_kind=None
    def handle_data(self,data):
        if self.url in data:
            self.found.add({'script':'SCRIPT_TEXT','style':'STYLE_TEXT'}.get(self.text_kind,'TEXT'))

def classify(doc,url):
    encoding,decoded=representation(url)
    fact=dict(encoding=encoding,body='UNAVAILABLE' if decoded is None else
              'EXACT_FIXTURE_RECT' if decoded==PIXELS else 'OTHER_UNVERIFIED',
              document='UNAVAILABLE',location='UNASSESSED',imgEquivalent='UNASSESSED',
              shape=shape(decoded))
    if not isinstance(doc,bytes) or not doc or len(doc)>DOC_LIMIT or not isinstance(url,str) or not 0<len(url)<=URL_LIMIT:return fact
    try:
        text=doc.decode('utf-8','strict')
        parser=Locations(url);parser.feed(text);parser.close()
    except (UnicodeError,ValueError,AssertionError,RecursionError):
        fact['document']='UNINSPECTABLE';return fact
    fact['document']='FIRST_HTML_UTF8'
    fact['imgEquivalent']='ALTERNATE_SPELLING' if parser.same_bytes else 'NONE_OBSERVED'
    fact['location']=('MULTIPLE_CONTEXTS' if len(parser.found)>1 else next(iter(parser.found)) if parser.found
                      else 'LITERAL_ELSEWHERE' if url in text else 'NO_EXACT_SPELLING')
    return fact

def fixture_source(doc,url):
    return url==FIXTURE_URL and classify(doc,url)==dict(
        encoding='BASE64',body='EXACT_FIXTURE_RECT',document='FIRST_HTML_UTF8',location='IMG_SRC',
        imgEquivalent='NONE_OBSERVED',shape='FIXTURE_RECT')
