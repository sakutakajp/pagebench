"""Private, read-only inspector snapshot while one exact XHR is held."""
import base64
import re
import time
from owned import ident
from protocol import Wire
from module_page import live_document
from measure import DOC

CAP=96*1024
ORIGIN='https://staging.hirameki.dev'
BEACON=re.compile(r'https://static\.cloudflareinsights\.com(?::443)?/beacon\.min\.js(?:/v[0-9a-f]{32}[0-9]{13})?')

def beacon_url(url):
    return isinstance(url,str) and BEACON.fullmatch(url) is not None

class Issuer:
    def __init__(self,page):
        self.p=page
        self.phase='OFF'
        self.ids=set()
        self.unique=set()
        self.scripts=set()
        self.default=None
        self.parsed=None
        self.count=0
        self.size=0

    def bound(self):
        p=self.p
        p.need(live_document(p) and p.owner.granted and not p.owner.closing and not p.cut
               and p.trace_phase=='ACTIVE' and p.tally['stage']=='NAVIGATION'
               and p.source is not None and time.monotonic()-p.rum['born']<4,'ISSUER_BIND')

    def event(self,m,q,sender):
        p=self.p
        self.bound()
        self.count+=1
        self.size+=len(str(q))
        p.need(sender==p.session and self.phase not in ('OFF','DONE') and self.count<=768
               and self.size<=2*1024*1024,'ISSUER_INVENTORY')
        if m=='Runtime.executionContextCreated':
            c=q.get('context') or {};aux=c.get('auxData') or {}
            i,u=c.get('id'),c.get('uniqueId')
            p.need(type(i) is int and i>0 and ident(u) and i not in self.ids and u not in self.unique
                   and len(self.ids)<8 and aux.get('frameId')==p.frame_key,'ISSUER_CONTEXT')
            self.ids.add(i);self.unique.add(u)
            if aux.get('isDefault') is False and aux.get('type')=='isolated':
                return
            p.need(self.default is None and aux.get('type')=='default' and aux.get('isDefault') is True
                   and c.get('origin')==ORIGIN,'ISSUER_DEFAULT')
            self.default=dict(id=i,uniqueId=u,origin=c['origin'],auxData={k:aux[k] for k in ('isDefault','type','frameId')})
        elif m=='Debugger.scriptParsed':
            sid=q.get('scriptId')
            p.need(self.phase in ('DEBUG','SOURCE','HELD','DISABLING') and ident(sid) and sid not in self.scripts,'ISSUER_SCRIPT_ID')
            self.scripts.add(sid)
            url=p.resources[p.rum['issuer']]['url']
            if q.get('url')!=url and sid!=p.rum['top']:
                return
            p.need(self.parsed is None and q.get('url')==q.get('embedderName')==url and sid==p.rum['top']
                   and q.get('hasSourceURL',False) is False and q.get('isLiveEdit',False) is False
                   and q.get('isModule',False) is False and q.get('scriptLanguage')=='JavaScript'
                   and type(q.get('startLine')) is int and q['startLine']==0
                   and type(q.get('startColumn')) is int and q['startColumn']==0
                   and type(q.get('length')) is int and 0<q['length']<=CAP and type(q.get('executionContextId')) is int,'ISSUER_PARSE')
            self.parsed={k:q[k] for k in ('scriptId','url','embedderName','executionContextId','startLine','startColumn','length','scriptLanguage')}
            self.parsed.update({k:q.get(k,False) for k in ('hasSourceURL','isLiveEdit','isModule')})
        else:
            # Invalidation, suspended/debugger state, errors, and unsupported notifications stop.
            p.fault('ISSUER_EVENT')

    def command(self,method,args):
        self.bound()
        p=self.p
        permitted = {
            'CONTEXT': {'Runtime.enable': {}},
            'DEBUG': {'Debugger.enable': {'maxScriptsCacheSize': 2*1024*1024}},
            'SOURCE': {'Debugger.getScriptSource': {'scriptId': p.rum['top']}},
            'DISABLING': {'Debugger.disable': {}, 'Runtime.disable': {}},
        }
        p.need(method in permitted.get(self.phase,{}) and args==permitted[self.phase][method],'ISSUER_COMMAND')
        seq=Wire.send(p,method,args,p.session)
        while (v:=p.pump(seq,p.session)) is None:
            self.bound()
        self.bound()
        return v

    def attest(self):
        p=self.p
        self.bound()
        p.need(self.phase=='OFF' and p.frame_read(DOC)==(p.frame_key,p.loader),'ISSUER_FRAME')
        p.owner.prove(p.call,DOC)
        self.phase='CONTEXT'
        p.need(self.command('Runtime.enable',{})=={} and self.default is not None,'ISSUER_CONTEXT')
        self.phase='DEBUG'
        p.need(ident(self.command('Debugger.enable',{'maxScriptsCacheSize':2*1024*1024}).get('debuggerId')),'ISSUER_DEBUG')
        parsed=self.parsed
        p.need(parsed is not None and parsed['executionContextId']==self.default['id'],'ISSUER_WORLD')
        self.phase='SOURCE'
        result=self.command('Debugger.getScriptSource',{'scriptId':p.rum['top']})
        src=result.get('scriptSource')
        p.need(set(result)=={'scriptSource'} and isinstance(src,str) and 0<len(src)<=CAP,'ISSUER_SOURCE')
        try:
            data=src.encode('utf-8',errors='strict')
            units=len(src.encode('utf-16-le',errors='strict'))//2
        except UnicodeError:p.fault('ISSUER_ENCODING')
        p.need(units==parsed['length'] and data==p.beacon_bytes and not data.startswith(b'\xef\xbb\xbf')
               and b'\0' not in data,'ISSUER_BYTES')
        # Private pipe to the independent audit; never copied into a public receipt.
        p.rumWire['attribution']=dict(session=p.session,frame=p.frame_key,loader=p.loader,context=self.default,
            parsed=parsed,source=src,delivered=base64.b64encode(p.beacon_bytes).decode(),
            network=p.beacon_write[0],handle=p.beacon_write[1])
        self.phase='HELD'

    def close(self):
        p=self.p
        p.need(self.phase=='HELD' and p.rum_settled(),'ISSUER_CLOSE')
        self.phase='DISABLING'
        p.need(self.command('Debugger.disable',{})=={} and self.command('Runtime.disable',{})=={},'ISSUER_CLOSE')
        p.need(p.frame_read(DOC)==(p.frame_key,p.loader),'ISSUER_FRAME')
        p.owner.prove(p.call,DOC)
        self.phase='DONE'
        p.rumWire['attribution']['observerClosed']=True
        p.tally['issuerProof']='DEFAULT_CONTEXT_EXACT_DELIVERED_UTF8'
