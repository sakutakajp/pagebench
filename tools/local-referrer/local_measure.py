"""Private browser observations. Every outbound operation still belongs to Measure."""
import base64
import json
import hashlib
from measure import Measure, DOC
from local_headers import local_projection
from protocol import Wire
from authority import require
from owned import ident
from svg_policy import MAX_LOCAL, Unsupported, validate_source
from burst import MemoryBroker
from stage_single import auditor

# Runs only in a fresh isolated world after trace sealing and private broker shutdown.
# drawImage reads the existing image; it cannot assign src or cause a navigation.
PIXEL_READ="""(urls=>{if(document.images.length>4096)return [];const imgs=Array.from(document.images);return urls.map(url=>{
const matches=imgs.filter(i=>i.getAttribute('src')===url&&i.currentSrc===url);
if(matches.length!==1)return 0;const i=matches[0],b=i.getBoundingClientRect();
if(!i.complete||i.naturalWidth<=0||i.naturalHeight<=0||!i.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})||b.width<=0||b.height<=0)return 0;
const c=document.createElement('canvas');c.width=c.height=16;const x=c.getContext('2d');
x.drawImage(i,0,0,16,16);const a=x.getImageData(0,0,16,16).data;
return a.some((v,k)=>k%4===3&&v>0)?1:0;})})"""

class LocalMeasure(Measure):
    def __init__(self,*args):
        super().__init__(*args)
        self.local={}
    def send(self,method,params,session=None):
        command=super().send(method,params,session)
        if method=='Fetch.fulfillRequest' and session==self.session:
            record=self.resources.get(self.handle_ids.get(params.get('requestId')),{})
            if record.get('url')==DOC and record.get('type')=='Document' and record.get('bytes',262145)<=262144:
                # Private audit commitment to the bytes in the actual successful CDP write.
                # This value never enters the public tally, result JSON or writer.
                record['documentBodyDigest']=hashlib.sha256(base64.b64decode(params['body'],validate=True)).hexdigest()
        return command

    def stage_event(self,m,p,s):
        n=p.get('networkId' if m=='Fetch.requestPaused' else 'requestId')
        req=p.get('request') or {}
        url=req.get('url') if isinstance(req,dict) else None
        if not ((ident(n) and n in self.local) or isinstance(url,str) and url.lower().startswith('data:image/svg+xml')):
            return super().stage_event(m,p,s)
        def check(ok,reason):
            if not ok:
                self.tally['localFault']=dict(reason=reason,known=ident(n) and n in self.local,
                    stage=m if m in ('Network.requestWillBeSent','Fetch.requestPaused','Network.requestServedFromCache',
                    'Network.responseReceived','Network.dataReceived','Network.loadingFinished') else 'OTHER')
                self.deny('LOCAL_OBSERVATION',s,{},'Image')
        check(s==self.session and self.owner.granted and not self.owner.closing and self.source is not None
              and self.trace_phase=='ACTIVE' and self.navigation==DOC and not self.cut and ident(n),'OWNER')
        if m=='Network.requestWillBeSent':
            check(n not in self.waits and n not in self.resources and n not in self.local,'IDENTITY')
            check(len(self.local)<MAX_LOCAL and all(row['url']!=url for row in self.local.values()),'MULTIPLICITY')
            check(p.get('type')=='Image' and req.get('method')=='GET' and p.get('frameId')==self.frame_key
                  and p.get('loaderId')==self.loader and p.get('documentURL')==DOC,'START')
            main=self.resources.get(getattr(self,'first_html_id',None),{})
            check(main.get('ack') is True and main.get('type')=='Document' and main.get('url')==DOC,'DOCUMENT_ACK')
            try:body=validate_source(getattr(self,'first_html',None),url)
            except Unsupported as exc:check(False,str(exc))
            try:
                self.tally['localHeaderView']=local_projection(req)
            except ValueError as exc:
                check(False,str(exc))
            # No pending pause exists. Reuse every inherited START/credentials/size/owner check.
            super().stage_event(m,p,s)
            self.local[n]=dict(url=url,length=len(body),data=0,cache=False,response=False,finished=False)
            self.progress()
            return
        check(n in self.local,'UNBOUND')
        v=self.local[n]
        check(not v['finished'] and n in self.waits and n not in self.resources,'LIFETIME')
        if m=='Network.requestServedFromCache':
            check(not v['cache'] and not v['response'],'MARKER_ORDER');v['cache']=True
        elif m=='Network.responseReceived':
            r=p.get('response') or {}
            check(v['cache'] and not v['response'] and p.get('frameId')==self.frame_key
                  and p.get('loaderId')==self.loader and p.get('type')=='Image','RESPONSE_OWNER')
            check(r.get('url')==v['url'] and r.get('status')==200 and r.get('mimeType')=='image/svg+xml'
                  and r.get('protocol','') in ('','data') and not p.get('hasExtraInfo') and not any(r.get(k) for k in ('fromDiskCache','fromServiceWorker',
                  'fromPrefetchCache','remoteIPAddress','remotePort','serviceWorkerResponseSource','securityDetails')),'RESPONSE_SOURCE')
            headers=r.get('headers')
            check(isinstance(headers,dict) and len(headers)==len({k.lower() for k in headers}) and
                  all(k.lower() in ('content-type','content-length') for k in headers),'RESPONSE_HEADERS')
            for key,value in headers.items():
                if key.lower()=='content-length':check(value==str(v['length']),'RESPONSE_LENGTH')
                if key.lower()=='content-type':
                    check(type(value) is str and value.lower().replace(' ','') in (
                          'image/svg+xml','image/svg+xml;charset=utf-8'),'RESPONSE_MIME')
            v['response']=True
        elif m=='Network.dataReceived':
            size=p.get('dataLength')
            check(v['response'] and type(size) is int and 0<=size<=v['length']-v['data'],'DATA')
            v['data']+=size
        elif m=='Network.loadingFinished':
            size=p.get('encodedDataLength')
            check(v['response'] and type(size) in (int,float) and 0<=size<=len(v['url']) and int(size)==size,'TERMINAL')
            self.half_bytes-=self.waits.pop(n)['bytes'];v['finished']=True
            self.retired_local+=1
        else:check(False,'UNSUPPORTED_EVENT')
        self.progress()

    def progress(self):
        self.tally['localCounts']=dict(starts=len(self.local),markers=sum(v['cache'] for v in self.local.values()),
            responses=sum(v['response'] for v in self.local.values()),terminals=self.retired_local)

    def collect(self):
        super().collect()
        urls=[v['url'] for v in self.local.values()]
        require(all(v['finished'] for v in self.local.values()) and not set(self.local)&(set(self.resources)|set(self.handle_ids.values()))
                and self.source is None and self.cut and self.tally['brokerClosed'] and self.trace_phase=='SEALED','LOCAL_COMPLETION')
        if urls:
            require(self.frame_read(DOC)==(self.frame_key,self.loader) and self.owner.granted and not self.owner.closing,'LOCAL_RENDER')
            self.owner.prove(self.call,DOC)
            self.tally['localStep']='ISOLATED_WORLD'
            cmd=Wire.send(self,'Page.createIsolatedWorld',{'frameId':self.frame_key,'worldName':'PagebenchPassiveImageV4'},self.session)
            while (result:=self.pump(cmd,self.session)) is None:pass
            context=result.get('executionContextId')
            require(type(context) is int and context>0,'LOCAL_RENDER')
            pixel_read=PIXEL_READ
            if self.fixture_burst:
                pixel_read=pixel_read.replace('a.some((v,k)=>k%4===3&&v>0)',
                    'a.every((v,k)=>v===[49,139,78,255][k%4])')
            self.tally['localStep']='EXISTING_PIXEL_READ'
            read=self.call('Runtime.evaluate',{'contextId':context,'returnByValue':True,'timeout':2000,
                'expression':pixel_read+'('+json.dumps(urls,separators=(',',':'))+')'},self.session)
            values=read.get('result',{}).get('value')
            require('exceptionDetails' not in read and isinstance(values,list) and len(values)==len(urls)
                    and all(type(x) is int and x==1 for x in values) and self.frame_read(DOC)==(self.frame_key,self.loader),'LOCAL_RENDER')
            self.owner.prove(self.call,DOC)
        self.progress()
        self.tally['localCounts']['rendered']=len(urls)
        self.artifacts['brokerDeliveries']=[dict(id=n,handle=r['handle'],ack=r.get('ack') is True,
            terminal=r.get('finished') is True,response=r.get('response') is True,reply=r['handle'] in self.broker_replies,
            disposed=r['handle'] in self.closed_dispatch,documentBodyDigest=r.get('documentBodyDigest')) for n,r in self.resources.items()]
        require(not self.pending and not self.waits and not self.active
                and set(self.handle_ids)==self.closed_dispatch==self.broker_replies
                and self.handles==self.closed_dispatch and self.r['pauses']==len(self.resources),'LOCAL_COMPLETION')
        self.artifacts['localEvidence']=[dict(id=n,url=v['url'],length=v['length'],rendered=True) for n,v in self.local.items()]
        self.artifacts['documentForLocal']=base64.b64encode(self.first_html).decode() if urls else None

class PercentMemory(MemoryBroker):
    args=('--percent-fixture',)

class PercentFixture(LocalMeasure):
    fixture_burst=True
    broker_class=PercentMemory
    def collect(self):
        super().collect()
        self.tally['localStep']='FULL_AUDIT'
        report=auditor('--audit',self.artifacts)
        obs=report['observations']
        require(obs['local_images']==1 and obs['observed_starts']==19 and obs['broker_operations']==18
                and self.tally['localCounts']['rendered']==1,'LOCAL_COMPLETION')
        self.tally['joinedProof']=dict(local=1,network=18,starts=19,fixtureRGBA=True,actualLighthouse=report.get('version')=='13.6.0' and report.get('traceFrameMatched') is True)
