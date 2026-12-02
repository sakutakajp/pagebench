"""The controller alone can dispatch a paired upstream operation or fulfill a paused request."""
import base64
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import select
import shutil
import subprocess
import time
from urllib.parse import urlsplit
from content_scope import content_url
from style_scope import style_url, scope_facts, STYLE_FIXTURE

from authority import require
from owned import ident
from runtime import Stop
from protocol import Wire
from pair_facts import facts, node_facts, safe_type, PY_FAULTS, JS_FAULTS
from cache_facts import pending_start_facts
from inline_image import DOC_LIMIT, classify
from safe_headers import select_headers, PathLabels, unique_members
from stage_config import DOC
from stage_retire import Measure as RetiringMeasure
from stage_single import auditor

VISIBLE = """(()=>{const h=document.querySelector('main#home-content h1#home-title');
return location.href==='https://staging.hirameki.dev/ja/'&&document.visibilityState==='visible'&&
h?.checkVisibility()===true&&h.getBoundingClientRect().height>0&&document.body.getBoundingClientRect().height>0&&
document.fonts.status==='loaded'&&!Array.from(document.fonts).some(f=>f.status==='error')})()"""
SENSITIVE = {'authorization','proxy-authorization','cookie','cookie2','x-api-key','x-goog-api-key'}
KNOWN_TYPES = {'Document','Font','Script','Fetch','Other','Stylesheet','Image','XHR','Media','TextTrack','Prefetch'}

# Names come from the pinned Network domain. Unknown methods never escape as text.
NETWORK_EVENTS = frozenset('''dataReceived eventSourceMessageReceived loadingFailed loadingFinished requestServedFromCache
requestWillBeSent resourceChangedPriority signedExchangeReceived responseReceived webSocketClosed
webSocketCreated webSocketFrameError webSocketFrameReceived webSocketFrameSent webSocketHandshakeResponseReceived
webSocketWillSendHandshakeRequest webTransportCreated webTransportConnectionEstablished webTransportClosed directTCPSocketCreated
directTCPSocketOpened directTCPSocketAborted directTCPSocketClosed directTCPSocketChunkSent directTCPSocketChunkReceived
directUDPSocketJoinedMulticastGroup directUDPSocketLeftMulticastGroup directUDPSocketCreated directUDPSocketOpened directUDPSocketAborted
directUDPSocketClosed directUDPSocketChunkSent directUDPSocketChunkReceived requestWillBeSentExtraInfo responseReceivedExtraInfo
responseReceivedEarlyHints trustTokenOperationDone policyUpdated reportingApiReportAdded reportingApiReportUpdated
reportingApiEndpointsChangedForOrigin deviceBoundSessionsAdded deviceBoundSessionEventOccurred'''.split())
PRIORITIES = ('VeryLow','Low','Medium','High','VeryHigh')

def event_class(method):
    domain, _, name = method.partition('.')
    if domain == 'Network' and name in NETWORK_EVENTS:
        return name
    if domain == 'Fetch' and name in ('requestPaused','authRequired'):
        return name
    return 'OTHER'

def monotonic_stamp(value):
    return type(value) in (int,float) and 0 <= value <= 1e12 and math.isfinite(value)

def safe_route(url):
    if not isinstance(url,str) or not url:return 'UNKNOWN'
    if url==DOC:return 'DOCUMENT'
    try:
        u=urlsplit(url)
        origin={'staging.hirameki.dev':'STAGING','image.hirameki.dev':'IMAGE',
                'static.cloudflareinsights.com':'CLOUDFLARE'}.get(u.hostname)
        if not origin or u.scheme!='https' or u.netloc not in (u.hostname,u.hostname+':443') or u.fragment:return 'OTHER_ORIGIN'
        if u.path=='/beacon.min.js':kind='BEACON'
        elif u.path.startswith('/beacon.min.js/'):kind='BEACON_SUBPATH'
        elif u.path.startswith('/api/_content/query/'):kind='CONTENT_QUERY'
        elif u.path.startswith('/api/'):kind='OTHER_API'
        elif u.path.startswith('/_nuxt/'):kind='NUXT_ASSET'
        elif u.path.lower().endswith(('.woff2','.woff','.ttf','.otf')):kind='FONT'
        elif u.path.lower().endswith(('.js','.mjs','.css')):kind='SCRIPT_OR_STYLE'
        elif u.path.lower().endswith(('.png','.svg','.jpg','.webp','.avif','.ico')):kind='IMAGE_ASSET'
        else:kind='OTHER_PATH'
        return origin+'_'+kind
    except (TypeError,ValueError):return 'UNKNOWN'


class Broker:
    grant=None
    def __init__(self):
        # Private stdin and a separate read-only launch pipe are controller capabilities.
        # The browser inherits neither. The child has no token or job environment.
        grant=self.grant
        require(grant and grant['job']=='staging','JIT')
        read_fd,write_fd=os.pipe()
        with os.fdopen(write_fd,'wb') as writer:writer.write(json.dumps(grant).encode())
        try:self.child = subprocess.Popen([shutil.which('node'),str(Path(__file__).with_name('broker.mjs'))],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,close_fds=True,
            cwd='/',pass_fds=(read_fd,),env={'PATH':'/usr/bin:/bin','LANG':'C','PB_GRANT_FD':str(read_fd)})
        finally:os.close(read_fd)
        self.buf=bytearray()
        self.bound=False

    def ready(self):
        end=time.monotonic()+5
        while 0 not in self.buf:
            require(time.monotonic()<end and select.select([self.child.stdout],[],[],max(0,end-time.monotonic()))[0],'BROKER_IO')
            self.read()
        require(self.pop()=={'ready':True} and not self.buf,'BROKER_BIND')

    def send(self, obj):
        msg=json.dumps(obj,separators=(',',':')).encode()
        require(len(msg)<=524288,'BROKER_LIMIT')
        # A stopped or stalled broker must not leave the controller in a blocking write.
        fd=self.child.stdin.fileno();os.set_blocking(fd,False)
        pending=memoryview(msg+b'\n');end=time.monotonic()+2
        while pending:
            left=end-time.monotonic()
            require(left>0 and select.select([],[fd],[],left)[1],'BROKER_IO')
            try:count=os.write(fd,pending)
            except BlockingIOError:continue
            except OSError:raise Stop('BROKER_IO') from None
            require(count>0,'BROKER_IO')
            pending=pending[count:]

    def read(self):
        data=os.read(self.child.stdout.fileno(),65536)
        require(bool(data),'BROKER_IO')
        self.buf.extend(data)
        require(len(self.buf)<=12*1024*1024,'BROKER_LIMIT')

    def pop(self):
        at=self.buf.index(0); packet=json.loads(self.buf[:at]);del self.buf[:at+1]
        return packet

    def close(self,expected=None):
        result=None
        try:
            if expected is None and self.child.poll() is None:
                self.child.terminate()
            if expected is not None:
                self.send({'op':'close'})
                self.child.stdin.close()
                end=time.monotonic()+3
                while 0 not in self.buf:
                    require(time.monotonic()<end and select.select([self.child.stdout],[],[],max(0,end-time.monotonic()))[0],'BROKER_CLEANUP')
                    self.read()
                result=self.pop()
                require(result.get('closed') is True and result['ops']==expected and not self.buf,'BROKER_CLEANUP')
        finally:
            if not self.child.stdin.closed:self.child.stdin.close()
            try:self.child.wait(timeout=3)
            except subprocess.TimeoutExpired:self.child.kill();self.child.wait()
            self.child.stdout.close()
        require(expected is None or self.child.returncode==0,'BROKER_CLEANUP')
        return result

class Measure(RetiringMeasure):
    sample_pin=(139932,'22e288dff809f7f0a476d8e48f8117fbbc9c6a3883956cc90160c24036bdfc34')
    broker_class=Broker
    witness='STRICT'
    fixture_burst=False
    def __init__(self,*args):
        super().__init__(*args)
        self.retired_local=0
        self.waits={};self.resources={};self.active=set();self.handle_ids={};self.broker_replies=set()
        self.tally=self.r['producer']={'denials':[],'peak':None,'observedPeak':0,'http':0,'ack':0,'finished':0,
                        'pairMessagesWritten':0,'priorityReconciled':0,'externalAttempts':None,'denialAcksObserved':None,
                        'pairedPrefetchViews':0,'unconfirmedDispositions':0,'externalBytes':0,'brokerWaitUs':0,'marked':0,'stage':'BIND','brokerClosed':False}
        self.path_labels=PathLabels()
        self.half_bytes=0
        self.cut=False
        self.closed_dispatch=set()
        self.last_activity=time.monotonic()

    def send(self,method,params,session=None):
        # Keep the published command set. Only its fixed navigation destination differs.
        if method=='Page.navigate':
            require(self.close_phase is None and self.role=='MEASURE' and self.owner.granted
                    and not self.owner.closing and session==self.session and self.loader is None,'COMMAND_OWNER')
            require(self.source is not None and self.navigation==DOC and params=={'url':DOC}
                    and not getattr(self,'navigate_sent',False),'NAVIGATION')
            self.navigate_sent=True
            return Wire.send(self,method,params,session)
        return super().send(method,params,session)

    def deny(self,reason,session,event,kind=None):
        self.cut=True
        if self.source is not None and self.source.child.poll() is None:self.source.child.terminate()
        r=event.get('request') or event.get('response') or {}
        if not isinstance(r,dict):r={}
        entry={'reason':reason,'phase':'REFUSAL',**self.path_labels.label(r.get('url')),'route':safe_route(r.get('url')),'type':kind if kind in KNOWN_TYPES else 'UNKNOWN'}
        self.tally.update(observedPauses=self.r['pauses'],unmatched=len(self.waits),paired=len(self.resources))
        self.tally['denials'].append(entry)
        self.r['paths']['fixed' if entry['route']=='DOCUMENT' else 'redacted' if r.get('url') else 'missing']+=1
        raise Stop(reason)

    def sample_digest(self,p):
        require(p['responseCode']==200 and p['mime']=='font/woff2','MIME')
        length,expected=self.sample_pin
        require(p['bytes']==length and len(p['body'])==4*((length+2)//3),'BYTES')
        raw=base64.b64decode(p['body'],validate=True)
        observed=hashlib.sha256(raw).hexdigest()
        require(len(raw)==length and raw.startswith(b'wOF2') and observed==expected,'BYTES')
        return observed

    def process_broker(self):
        p=self.source.pop()
        if 'error' in p:
            # Sidecar faults expose fixed labels only. An outstanding exact handle can
            # only be named on a keyed reply. Failure never authorizes another read.
            cap=p.get('capacity')
            if isinstance(cap,dict) and set(cap)=={'permitPeak','httpPeak','queued','resumed'} and all(type(v) is int for v in cap.values()) and 0<=cap['httpPeak']<=cap['permitPeak']<=6 and 0<=cap['resumed']<=cap['queued']<=400:
                self.tally.update(peak=cap['permitPeak'],httpPeak=cap['httpPeak'],queued=cap['queued'],resumed=cap['resumed'])
            code=p['error'] if p['error'] in JS_FAULTS or p['error'] in {'HEADER_DUPLICATE','HEADER_SYNTAX','HEADER_AUTHORITY','HEADER_PURPOSE','HEADER_SHAPE','OP_TOTAL_LIMIT','OP_ACTIVE_LIMIT','PAUSE_TOTAL','REQUEST_TOTAL','HALF_TIMEOUT','HALF_MEMORY','QUEUE_MEMORY','QUEUE_DEADLINE','PERMIT_DEADLINE','PERMIT_STATE','PAIR_MESSAGE','HEADER_COVERAGE','STYLE_HINT','STYLE_DOCUMENT','STYLE_MIME','REQUEST','BODY','METHOD','REDIRECT','MIME','TLS','HEADERS','DNS','STOPPED','ORIGIN','BEACON','OWNER','FRAME','PAIR','REPLAY','LIMIT','NAVIGATION','CANCELLED','BYTES','RESPONSE_HEADERS','ENCODING','HTTP_STATUS','HOP_HEADERS','TRUNCATED','REFERER','UA','UPGRADE','TRANSPORT','CONNECTION_LIMIT','CREDENTIAL','SCOPE','CLEANUP'} else 'UNKNOWN'
            n=self.handle_ids.get(p.get('handle'));rec=self.resources.get(n,{})
            if rec.get('cross'):
                self.tally.setdefault('prefetchScope',scope_facts(rec['url'],rec['method'],self.fixture_burst))
            if code in JS_FAULTS:
                self.tally['pairFacts']={**rec.get('pairFacts',{}),'side':'BROKER','node':node_facts(p.get('pairEvidence'))}
            self.deny(code,self.session,{'request':{'url':rec.get('url')}},rec.get('type'))
        h=p.get('handle')
        require(h in self.handle_ids and h not in self.broker_replies and not self.cut and self.owner.granted,'BROKER_BIND')
        n=self.handle_ids[h];rec=self.resources[n]
        require(p['responseCode']==200 and isinstance(p['bytes'],int) and 0<=p['bytes']<=8388608
                and len(p['body'])==4*((p['bytes']+2)//3),'BROKER_BIND')
        if 'samplePause' in rec:
            rec['sampleDigest']=self.sample_digest(p)
        self.broker_replies.add(h)
        if rec['cross']:self.tally['pairedPrefetchViews']+=1
        rec.update(mime=p['mime'],bytes=p['bytes'])
        self.tally['externalBytes']+=p['bytes'];self.tally['http']+=1
        self.tally['brokerWaitUs']+=(time.monotonic_ns()-rec['dispatched'])//1000
        self.closed_dispatch.add(h)  # A failed/uncertain write must never get a second disposition.
        packet=dict(requestId=h,**{k:p[k] for k in ('responseCode','responseHeaders','body')})
        from font_roles import capture
        capture(self,rec,packet)
        self._delivery_packet=packet
        try:
            cmd=self.send('Fetch.fulfillRequest',packet,self.session)
        finally:
            self._delivery_packet=None
        self.pending[cmd]=h
        if rec['url']==DOC and rec['type']=='Document' and rec['method']=='GET' and p['mime']=='text/html' and p['bytes']<=DOC_LIMIT:
            data=base64.b64decode(p['body'],validate=True)
            require(len(data)==p['bytes'] and not hasattr(self,'first_html'),'BROKER_BIND')
            self.first_html=data
            self.first_html_id=n

    def fail(self,reason):
        if 'firstCloseFault' not in self.tally:
            from close_facts import failure
            self.tally['firstCloseFault']=failure(self,reason)
        super().fail(reason)

    def frame(self,delimiter,cap):
        if self.source is None:
            # root_reply delegates an already observed packet to the original lifecycle parser.
            if self.close_phase and hasattr(self,'_parsed_frame'):
                raw=self._parsed_frame
                del self._parsed_frame
                return raw
            if self.close_phase:
                self.close_packet=None
            try:
                raw=super().frame(delimiter,cap)
            except Stop as exc:
                if self.close_phase:
                    self.close_packet={'kind':{'PIPE_TIMEOUT':'TIMEOUT','PIPE_LIMIT':'TOO_LARGE',
                                               'UNIT_OR_BROWSER_EXIT':'EOF'}.get(str(exc),'READ_ERROR')}
                raise
            if self.close_phase and delimiter==b'\0':
                from close_facts import packet_view
                from shutdown import unique,nonfinite
                try:
                    packet=json.loads(raw,object_pairs_hook=unique,parse_constant=nonfinite)
                    if not isinstance(packet,dict):raise ValueError()
                    method=packet.get('method','')
                    if not isinstance(method,str):raise ValueError()
                    p=packet.get('params',{})
                    if not isinstance(p,dict):raise ValueError()
                except (ValueError,UnicodeError,RecursionError):
                    self.close_packet={'kind':'INVALID'}
                    self.fail('FORMAT')
                self.close_packet=packet_view(packet,self.owner,self.frame_key,self.loader)
                if self.close_packet['kind']=='EVENT':
                    trail=self.tally.setdefault('retirementTrail',[])
                    # An event delegated a second time must only be counted once.
                    trail.append(dict(phase=self.close_phase,**self.close_packet))
                    del trail[:-6]
                if method.startswith(('Network.','Fetch.')):
                    rid=p.get('requestId')
                    item=p.get('request') or p.get('response') or (self.resources.get(rid,{}) if isinstance(rid,str) else {})
                    if not isinstance(item,dict):self.fail('FORMAT')
                    kind=p.get('resourceType',p.get('type'))
                    self.tally['denials'].append({'reason':'AFTER_REVOCATION','phase':'REVOKED_OBSERVATION',**self.path_labels.label(item.get('url')),'route':safe_route(item.get('url')),
                                                 'type':kind if kind in KNOWN_TYPES else 'UNKNOWN'})
            return raw
        while True:
            now=time.monotonic()
            if self.waits and min(x['born'] for x in self.waits.values())+4<=now:
                data=min(self.waits.values(),key=lambda x:x['born'])
                ev=data.get('pause') or data.get('start') or {}
                self.tally['expiredHalf']={'start':'start' in data,'pause':'pause' in data,
                                           'extra':bool(data.get('extras')),'priority':'earlyPriority' in data}
                self.deny('HALF_TIMEOUT',self.session,ev,ev.get('resourceType',ev.get('type')))
            if delimiter in self.buf:return super().frame(delimiter,cap)
            if 0 in self.source.buf:self.process_broker();continue
            end=min(self.deadline, min((x['born']+4 for x in self.waits.values()),default=self.deadline))
            ready=select.select([self.child.stdout,self.source.child.stdout],[],[],max(0,end-now))[0]
            if not ready:
                require(time.monotonic()<self.deadline,'PIPE_TIMEOUT');continue
            # A queued Chrome cancellation takes precedence over a broker completion.
            if self.child.stdout in ready:
                data=os.read(self.child.stdout.fileno(),65536);require(bool(data),'CDP_COMMAND')
                self.buf.extend(data);require(len(self.buf)<=cap+65536,'PIPE_LIMIT')
            else:self.source.read()

    def pump(self,expected=None,owner=None):
        pkt=json.loads(self.frame(b'\0',1048576),object_pairs_hook=unique_members)
        if 'id' not in pkt:
            self.event(pkt['method'],pkt.get('params',{}),pkt.get('sessionId'));return None
        if pkt['id'] in self.pending:
            require(pkt.get('result')=={} and 'error' not in pkt and pkt.get('sessionId')==self.session,'FULFILL_ACK')
            h=self.pending.pop(pkt['id']);n=self.handle_ids[h];self.resources[n]['ack']=True;self.tally['ack']+=1;self.release(n)
            return None
        require(expected is not None and expected==pkt['id'] and pkt.get('sessionId')==owner and 'result' in pkt and 'error' not in pkt,'CDP_COMMAND')
        return pkt['result']

    def release(self,n):
        r=self.resources[n]
        if r.get('ack') and r.get('finished'):
            require(n in self.active,'PERMIT_STATE')
            if self.fixture_burst and r['url'] in ('https://staging.hirameki.dev/_nuxt/future.js',STYLE_FIXTURE):
                self.tally['burstLink']={'network':r['type'],'fetch':r['pauseType'],'pauseMarked':r['pauseMarked'],
                                        'responseType':r['responseType']}
            self.active.remove(n)
            self.source.send({'op':'release','handle':r['handle'],'network':n})
        self.last_activity=time.monotonic()

    def refuse_handle(self,handle,session):
        # Reserve first; a partially written command is never repeated.
        self.closed_dispatch.add(handle)
        try:self.send('Fetch.failRequest',{'requestId':handle,'errorReason':'BlockedByClient'},session)
        except (Stop,OSError):
            self.tally['unconfirmedDispositions']+=1
            return
        self.r['cdp_denied']+=1

    def event(self,m,p,s):
        if m=='Runtime.exceptionThrown' or m=='Runtime.consoleAPICalled' and p.get('type')=='error':
            self.deny('PAGE_ERROR',s,p)
        if m.startswith(('Network.','Fetch.')):
            if m=='Fetch.requestPaused':self.r['pauses']+=1
            try:
                self.stage_event(m,p,s)
            except (Stop,KeyError,TypeError,ValueError):
                if m=='Fetch.requestPaused':
                    h=p.get('requestId')
                    if s==self.session and self.owner.granted and not self.owner.closing and ident(h) and h not in self.closed_dispatch:
                        self.refuse_handle(h,s)
                raise
            if self.trace_phase in ('ACTIVE','ENDING') and m.startswith('Network.'):
                self.log_bytes+=len(json.dumps(p));require(len(self.log)<16000 and self.log_bytes<=4*1024*1024,'LOG_LIMIT')
                self.log.append({'method':m,'params':p})
            return
        if m.startswith('Page.') and s==self.session and self.navigation==DOC and self.trace_phase in ('ACTIVE','ENDING'):
            self.log_bytes+=len(json.dumps(p));require(len(self.log)<16000 and self.log_bytes<=4*1024*1024,'LOG_LIMIT')
            self.log.append({'method':m,'params':p})
        return super().event(m,p,s)

    def stage_event(self,m,p,s):
        def fail(reason):
            candidate=p.get('networkId' if m=='Fetch.requestPaused' else 'requestId')
            rec=self.resources.get(candidate,{}) if s==self.session and ident(candidate) else {}
            if reason in PY_FAULTS or reason=='NETWORK_OWNER' and m in ('Network.requestWillBeSent','Fetch.requestPaused'):
                w=self.waits.get(candidate,{}) if s==self.session and ident(candidate) else {}
                is_pause=m=='Fetch.requestPaused'
                a=w.get('start') if is_pause else p
                b=p if is_pause else w.get('pause')
                self.tally['pairFacts']=facts(a,b,self.frame_key,self.loader,s==self.session,
                    'PAUSE' if is_pause else 'START',bool(rec),rec.get('handle') in self.closed_dispatch,
                    self.fixture_burst,(p.get('request') or {}).get('url'))
                if rec:
                    old=rec.get('pairFacts',{})
                    self.tally['pairFacts'].update(priorNetworkType=old.get('networkType','ABSENT'),
                        priorFetchType=old.get('fetchType','ABSENT'),priorAck=rec.get('ack') is True,
                        priorFinished=rec.get('finished') is True,
                        priorUrl=rec.get('url')==(p.get('request') or {}).get('url'),
                        priorMethod=rec.get('method')==(p.get('request') or {}).get('method'))
            if m=='Network.requestServedFromCache':
                self.deny(reason,s,{},None)
            event=p if p.get('request') or p.get('response') else {'request':{'url':rec.get('url')}}
            self.deny(reason,s,event,p.get('resourceType',p.get('type',rec.get('type'))))
        def reject(branch,reason='NETWORK_GAP'):
            n=p.get('networkId' if m=='Fetch.requestPaused' else 'requestId')
            same=s==self.session
            valid=ident(n)
            rec=self.resources.get(n,{}) if same and valid else {}
            wait=self.waits.get(n,{}) if same and valid else {}
            self.tally['observationFault']={
                'event':event_class(m),'branch':branch,'ownedSession':same,
                'id':'VALID' if valid else 'ABSENT' if n is None else 'INVALID',
                'idState':'PAIRED' if rec else 'PENDING' if wait else 'UNBOUND',
                'hasStart':bool(rec or 'start' in wait),'hasPause':bool(rec or 'pause' in wait),
                'replySeen':bool(rec and rec['handle'] in self.broker_replies),
                'responseSeen':bool(rec.get('response')),'finished':bool(rec.get('finished')),
                'ack':bool(rec.get('ack'))}
            fail(reason)
        if m=='Network.policyUpdated' and s==self.session and self.owner.granted and not self.owner.closing:return
        if self.source is None or self.cut or self.trace_phase not in ('ACTIVE',) or self.navigation!=DOC or s!=self.session or not self.owner.granted or self.owner.closing:reject('INACTIVE_OR_FOREIGN','NETWORK_OWNER')
        self.last_activity=time.monotonic()
        if m not in ('Fetch.requestPaused','Network.requestWillBeSent','Network.responseReceived','Network.loadingFinished'):
            if m in ('Network.dataReceived','Network.requestWillBeSentExtraInfo','Network.responseReceivedExtraInfo','Network.resourceChangedPriority'):
                n=p.get('requestId')
                if not ident(n):reject('ID_REQUIRED')
                rec=self.resources.get(n)
                if m=='Network.dataReceived':
                    if rec is None:reject('DATA_BEFORE_PAIR')
                    if not rec.get('response'):reject('DATA_BEFORE_RESPONSE')
                    if rec.get('finished'):reject('DATA_AFTER_FINISH')
                    return
                if m.endswith('ExtraInfo'):
                    hdr=p.get('headers')
                    if not isinstance(hdr,dict):reject('EXTRA_HEADERS_SHAPE')
                    if set(k.lower() for k in hdr)&(SENSITIVE|{'set-cookie','www-authenticate','proxy-authenticate'}) or p.get('associatedCookies'):reject('EXTRA_CREDENTIAL','CREDENTIAL')
                    if m=='Network.responseReceivedExtraInfo' and p.get('statusCode')!=200:reject('EXTRA_STATUS','RESPONSE')
                else:
                    priority=p.get('newPriority');stamp=p.get('timestamp')
                    if priority not in PRIORITIES or not monotonic_stamp(stamp):reject('PRIORITY_SHAPE')
                    if rec and rec.get('finished'):reject('PRIORITY_AFTER_FINISH')
                if rec is None:
                    if n not in self.waits:
                        if len(self.resources)+len(self.waits)+self.retired_local>=400:reject('OBS_ID_BUDGET','REQUEST_TOTAL')
                        self.waits[n]={'born':time.monotonic()}
                    rec=self.waits[n]
                    self.tally['observedPeak']=max(self.tally['observedPeak'],len(self.active)+len(self.waits))
                if m.endswith('ExtraInfo'):
                    seen=rec.setdefault('extras',set())
                    if m in seen:reject('EXTRA_DUPLICATE','REPLAY')
                    seen.add(m)
                elif n not in self.resources and 'start' not in rec:
                    # Pre-start priority never substitutes for a request fact. Keep only
                    # the last projection; require the independent START to corroborate it.
                    last=rec.get('earlyPriority')
                    if last and stamp<=last[1]:reject('PRIORITY_ORDER')
                    rec['earlyPriority']=(priority,stamp)
                return
            if m=='Network.policyUpdated':return
            if m=='Network.loadingFailed':reject('LOAD_FAILED','CANCELLED')
            if m=='Network.requestServedFromCache':
                try:
                    reject('CACHE_WITHOUT_BROKER_PROOF')
                except Stop:
                    # The grant is cut and the sidecar has been told to stop. Consult
                    # only already retained facts. Never take URLs or types from this event.
                    n=p.get('requestId')
                    starts=self.waits if ident(n) else {}
                    self.tally['observationFault']['cacheStart']=pending_start_facts(
                        n if ident(n) else None,self.frame_key,self.loader,starts,self.resources,self.broker_replies,safe_route)
                    fact=self.tally['observationFault']['cacheStart']
                    if (fact['start'],fact['destination'],fact['route'],fact['resourceType'],fact['method'])==(
                            'OWNED_NETWORK_START','DATA','SVG_DECLARED','Image','GET'):
                        request=starts[n]['start']['request']
                        main=self.resources.get(getattr(self,'first_html_id',None),{})
                        self.tally['observationFault']['inlineSource']=classify(
                            getattr(self,'first_html',None) if main.get('ack') else None,request['url'])
                    raise
            if m=='Network.responseReceivedEarlyHints':reject('EARLY_HINTS_UNSUPPORTED')
            reject('UNSUPPORTED_EVENT')
        if m in ('Network.loadingFinished','Network.responseReceived'):
            n=p.get('requestId')
            if not ident(n):reject('ID_REQUIRED')
            r=self.resources.get(n)
            if not r:reject('BEFORE_PAIR')
            if n not in self.active:reject('NOT_ACTIVE')
            if r['handle'] not in self.broker_replies:reject('BEFORE_BROKER_REPLY')
            if m=='Network.responseReceived':
                v=p.get('response')
                if not isinstance(v,dict):reject('RESPONSE_SHAPE','RESPONSE')
                if any(v.get(k) for k in ('fromDiskCache','fromServiceWorker','fromPrefetchCache')):reject('RESPONSE_SOURCE','RESPONSE')
                if 'stylePause' in r and (p.get('type')!='Other' or r['mime']!='text/css'):
                    self.tally.setdefault('prefetchResponse',dict(responseType=safe_type(p.get('type')),brokerCSS=r['mime']=='text/css'))
                    fail('RESPONSE')
                if 'samplePause' in r and (p.get('type')!='Fetch' or r['mime']!='font/woff2'):fail('RESPONSE')
                if 'contentPause' in r and (p.get('type')!='Fetch' or r['mime']!='application/json'):fail('RESPONSE')
                if r.get('response') or v.get('status')!=200 or v.get('url')!=r['url'] or v.get('mimeType')!=r['mime'] or p.get('frameId')!=self.frame_key or p.get('loaderId')!=self.loader:fail('RESPONSE')
                if self.fixture_burst and r['url'] in ('https://staging.hirameki.dev/_nuxt/future.js',STYLE_FIXTURE):
                    r['responseType']=safe_type(p.get('type'))
                if 'contentPause' in r:self.tally['contentQueryResponses']=self.tally.get('contentQueryResponses',0)+1
                r['response']=True
            else:
                if not r.get('response') or r.get('finished') or type(p.get('encodedDataLength')) is not int or p['encodedDataLength']<r['bytes']:fail('TERMINAL')
                if 'contentPause' in r:self.tally['contentQueryTerminals']=self.tally.get('contentQueryTerminals',0)+1
                r['finished']=True;self.tally['finished']+=1;self.release(n)
            return
        pause=m=='Fetch.requestPaused'
        n=p.get('networkId' if pause else 'requestId')
        if n is None:fail('PY_NETWORK_ABSENT')
        if not ident(n):fail('PY_NETWORK_INVALID')
        if not ident(self.loader):fail('PY_OWNER_LOADER')
        if p.get('frameId')!=self.frame_key:fail('PY_FRAME')
        if self.r['pauses']>400:fail('PAUSE_TOTAL')
        r=p['request'];kind=p.get('resourceType' if pause else 'type')
        if not isinstance(kind,str) or kind not in KNOWN_TYPES:fail('PY_RESOURCE_CLASS')
        if not isinstance(r.get('headers'),dict) or not isinstance(r.get('url'),str) or len(r['url'])>8192:fail('REQUEST')
        if r.get('urlFragment'):fail('ORIGIN')
        if r['method'] not in ('GET','HEAD') or any(k in r for k in ('postData','postDataEntries')) or r.get('hasPostData'):fail('METHOD')
        try: select_headers(r['headers'],r['url'])
        except ValueError as err: fail(str(err) if str(err) in {'HEADER_SYNTAX','HEADER_DUPLICATE','CREDENTIAL','HEADER_SHAPE','HEADER_AUTHORITY'} else 'HEADER_SYNTAX')
        if p.get('redirectHasExtraInfo') or any(k in p for k in ('redirectedRequestId','redirectResponse','responseStatusCode','responseErrorReason','responseHeaders')):fail('REDIRECT')
        if n in self.resources:fail('PY_NETWORK_REUSED')
        if not pause and p.get('loaderId')!=self.loader:fail('PY_LOADER')
        if not pause and p.get('documentURL')!=DOC:fail('PY_DOCUMENT')
        key='pause' if pause else 'start'
        if n not in self.waits:
            if len(self.resources)+len(self.waits)+self.retired_local>=400:fail('REQUEST_TOTAL')
            self.waits[n]={'born':time.monotonic()}
        w=self.waits[n]
        if not pause and 'earlyPriority' in w:
            observed,stamp=w['earlyPriority']
            if not monotonic_stamp(p.get('timestamp')) or p['timestamp']<stamp:reject('PRIORITY_TIME_CONFLICT')
            if r.get('initialPriority')!=observed:reject('PRIORITY_VALUE_CONFLICT')
            self.tally['priorityReconciled']+=1
        if key in w:fail('PY_REPEAT_PAUSE' if pause else 'PY_REPEAT_START')
        if pause:
            h=p.get('requestId')
            if not ident(h):fail('PY_HANDLE_INVALID')
            if h in self.handles:fail('PY_HANDLE_REUSED')
            self.handles.add(h)
        # Retain only validated fields while awaiting the other independently observed half.
        fields=('frameId','networkId','requestId','resourceType') if pause else ('frameId','loaderId','documentURL','requestId','type')
        compact={f:p[f] for f in fields}
        compact['request']={'url':r['url'],'method':r['method'],'headers':select_headers(r['headers'],r['url'])}
        size=len(json.dumps(compact,ensure_ascii=True))
        if self.half_bytes+size>4*1024*1024:fail('HALF_MEMORY')
        w[key+"Session"]=s
        w[key]=compact
        self.half_bytes+=size;w['bytes']=w.get('bytes',0)+size
        self.tally['observedPeak']=max(self.tally.get('observedPeak',0),len(self.active)+len(self.waits))
        if 'pause' not in w or 'start' not in w:return
        a,b=w['start'],w['pause'];h=b['requestId']
        if a['request']['url']!=b['request']['url']:fail('PY_URL')
        if a['request']['method']!=b['request']['method']:fail('PY_METHOD')
        cross=a['type']!=b['resourceType']
        content_pair=(a['type'],b['resourceType'])==('Fetch','XHR')
        sample_path=(getattr(self,'sample_document',None)==DOC=='https://staging.hirameki.dev/ja/tools/novel-pdf/' and
                a['request']['url']=='https://staging.hirameki.dev/tools/fonts/HiramekiMinchoJP.sample.woff2')
        sample=sample_path and content_pair
        if sample_path and not cross:fail('PY_TYPE')
        if sample:
            if a['request']['method']!='GET':fail('PY_PAIR_SCOPE')
            if any({'sec-purpose','purpose'} & e['request']['headers'].keys() for e in (a,b)):fail('PY_MARKER')
            if not self.sample_owner_ready():fail('NAVIGATION')
            if any('samplePause' in rec for rec in self.resources.values()):fail('PY_NETWORK_REUSED')
        elif content_pair:
            if not content_url(a['request']['url']) or a['request']['method']!='GET':fail('PY_PAIR_SCOPE')
            if any({'sec-purpose','purpose'} & e['request']['headers'].keys() for e in (a,b)):fail('PY_MARKER')
        elif cross:
            if (a['type'],b['resourceType'])!=('Other','Fetch'):fail('PY_TYPE')
            if self.witness!='OTHER_FETCH':fail('PY_WITNESS')
            if b['request']['headers'].get('sec-purpose')!='prefetch':fail('PY_MARKER')
            uri=a['request']['url']
            u=urlsplit(uri)
            style=style_url(uri)
            diagnostic=scope_facts(uri,a['request']['method'],self.fixture_burst)
            if (a['request']['method']!='GET' or u.scheme!='https' or
                u.netloc not in ('staging.hirameki.dev','staging.hirameki.dev:443') or
                not u.path.startswith('/_nuxt/') or not (u.path.endswith('.js') or style) or '?' in uri or u.fragment):
                self.tally.setdefault('prefetchScope',diagnostic)
                fail('PY_PAIR_SCOPE')
            if style:
                main=self.resources.get(getattr(self,'first_html_id',None),{})
                if not (main.get('ack') is True and main.get('type')=='Document' and main.get('url')==DOC and
                        main.get('handle') in self.broker_replies and getattr(self,'first_html',None)):
                    self.tally.setdefault('prefetchScope',{**diagnostic,'documentAck':main.get('ack') is True,
                        'documentReply':main.get('handle') in self.broker_replies,'documentRetained':bool(getattr(self,'first_html',None))})
                    fail('STYLE_DOCUMENT')
            if self.fixture_burst and uri not in ('https://staging.hirameki.dev/_nuxt/future.js',STYLE_FIXTURE):
                self.tally.setdefault('prefetchScope',diagnostic)
                fail('PY_PAIR_SCOPE')
        if kind=='Document' and (self.resources or r['url']!=DOC or r['method']!='GET'):fail('NAVIGATION')
        if kind!='Document' and not self.resources:fail('NAVIGATION')
        self.resources[n]=dict(extras=w.get('extras',set()),handle=h,network=n,url=r['url'],method=r['method'],type=a['type'],pauseType=b['resourceType'],pauseMarked=b['request']['headers'].get('sec-purpose')=='prefetch',cross=cross and not content_pair,pairFacts=facts(a,b,self.frame_key,self.loader,s==self.session,
              'PAUSE' if pause else 'START',False,False,self.fixture_burst,r['url']),dispatched=time.monotonic_ns())
        if cross and not content_pair and style_url(r['url']):
            self.resources[n]['stylePause']={'sessionId':w['pauseSession'],'startSessionId':w['startSession'],'params':b}
        if sample:
            self.resources[n]['samplePause']={'sessionId':w['pauseSession'],'startSessionId':w['startSession'],'params':b}
        elif content_pair:
            # Private evidence only; the original Network stream remains untouched.
            self.tally['contentQueryPairs']=self.tally.get('contentQueryPairs',0)+1
            self.resources[n]['contentPause']={'sessionId':w['pauseSession'],'startSessionId':w['startSession'],'params':b}
        self.handle_ids[h]=n;self.active.add(n);self.half_bytes-=w['bytes'];self.waits.pop(n)
        if not self.source.bound:
            self.source.send(dict(op='bind',session=s,frame=self.frame_key,loader=self.loader,witness=self.witness));self.source.bound=True
        if any(k.lower() in ('purpose','sec-purpose') and v=='prefetch' for e in (a,b) for k,v in e['request']['headers'].items()):self.tally['marked']+=1
        self.source.send({'op':'pair','start':{'sessionId':s,'params':a},'pause':{'sessionId':w['pauseSession'],'startSessionId':w['startSession'],'params':b}})
        self.tally['pairMessagesWritten']+=1

    def visible_result(self,value):
        require(value is True,'VISIBLE')
        return True

    def glyph_result(self,fonts):
        require(any(x.get('isCustomFont') is True and type(x.get('glyphCount')) is int and x['glyphCount']>0 for x in fonts),'FONT')
        return True

    def collect(self):
        profile=auditor('--profile');s=self.session
        self.host_dpr=self.evaluate('devicePixelRatio')
        for op in profile['plans']:self.call(op['method'],op['params'],s)
        require(self.evaluate('[devicePixelRatio,screen.width,screen.height,navigator.userAgent,navigator.maxTouchPoints>0]')==
                [profile['dpr'],profile['width'],profile['height'],profile['ua'],True],'MOBILE_PROFILE')
        require(self.frame_read('about:blank')==(self.frame_key,self.initial_loader),'FRAME')
        for m in ('DOM.enable','CSS.enable'):require(self.call(m,session=s)=={},'CDP_COMMAND')
        self.source=self.broker_class();ok=False
        try:
            self.source.ready()
            self.call('Tracing.start',{'categories':','.join(profile['categories']),'transferMode':'ReturnAsStream','options':'sampling-frequency=10000'},s)
            self.trace_phase='ACTIVE';stamp=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
            self.tally['stage']='NAVIGATION';self.navigate(DOC)
            # Service real notifications throughout the observation/idle window.
            while True:
                if self.load and not self.waits and not self.active and self.resources:
                    left=2-(time.monotonic()-self.last_activity)
                    if left<=0:break
                    if not self.buf and not self.source.buf and not select.select([self.child.stdout,self.source.child.stdout],[],[],left)[0]:continue
                self.pump()
            self.tally['stage']='TRACE';self.trace_phase='ENDING';self.call('Tracing.end',session=s)
            while self.stream is None:self.pump()
            buf=bytearray()
            for _ in range(480):
                block=self.call('IO.read',{'handle':self.stream,'size':131072},s)
                piece=base64.b64decode(block['data'],validate=True) if block.get('base64Encoded') else block['data'].encode()
                buf.extend(piece);require(len(buf)<=30*1024*1024 and (piece or block.get('eof') is True),'TRACE_LIMIT')
                if block.get('eof') is True:break
            else:raise Stop('TRACE_LIMIT')
            self.call('IO.close',{'handle':self.stream},s);self.trace_phase='SEALED';self.r['trace_closed']=True;self.r['trace_bytes']=len(buf);self.tally['traceDigest']=hashlib.sha256(buf).hexdigest()
            self.tally['stage']='RENDER'
            if self.fixture_burst:self.tally['renderStep']='PAGE_SAMPLE'
            sample=self.evaluate(profile['sample'])
            if self.fixture_burst:self.tally['renderStep']='FRAME_AND_CONTENT'
            require(self.frame_read(DOC)==(self.frame_key,self.loader) and sample.get('state')=='ORIGINAL_CONTENT'
                    and sample.get('error_status') is None,'VISIBLE')
            if self.fixture_burst:self.tally['renderStep']='VISIBLE'
            visible=self.visible_result(self.evaluate(VISIBLE))
            if self.fixture_burst:self.tally['renderStep']='DOCUMENT'
            root=self.call('DOM.getDocument',{'depth':0},s)['root']['nodeId']
            if self.fixture_burst:self.tally['renderStep']='HEADING'
            node=self.call('DOM.querySelector',{'nodeId':root,'selector':'main#home-content h1#home-title'},s)['nodeId']
            if self.fixture_burst:self.tally['renderStep']='FONT_READ'
            fonts=self.call('CSS.getPlatformFontsForNode',{'nodeId':node},s)['fonts']
            if self.fixture_burst:self.tally['renderStep']='CUSTOM_GLYPHS'
            glyphs=self.glyph_result(fonts)
            if self.fixture_burst:self.tally['renderStep']='OWNER'
            self.owner.prove(self.call,DOC)
            if self.fixture_burst:self.tally['renderStep']='DELIVERY'
            require(not self.waits and not self.active and not self.pending and 0<len(self.resources)==len(self.handles)==self.r['pauses']
                    ==self.tally['http']==self.tally['ack']==self.tally['finished']<=400 and not self.tally['denials'],'COMPLETION')
            self.cut=True;self.r.update(rendered=visible,custom_font=glyphs,reads=len(self.resources),finished=self.tally['finished'],acks=self.tally['ack'],terminals=self.tally['finished'])
            if self.fixture_burst:self.tally['renderStep']='TRACE_DECODE'
            self.artifacts=dict(trace=json.loads(buf),log=self.log,frame=self.frame_key,loader=self.loader,fetchTime=stamp,
                hostUA=self.host_ua,hostDPR=self.host_dpr,witness=self.witness,pairedPrefetchViews=self.tally['pairedPrefetchViews'],operations=[{k:r[k] for k in ('network','url','method','type','pauseType','pauseMarked','mime','bytes')} for r in self.resources.values()])
            ok=True
        finally:
            try:
                proof=self.source.close(len(self.resources) if ok else None)
                if ok:
                    require(proof['bytes']==self.tally['externalBytes'] and 1<=proof['httpPeak']<=proof['peak']<=6
                            and 0<=proof['queued']==proof['resumed']<=len(self.resources) and self.half_bytes==0,'BROKER_CLEANUP')
                    self.tally.update(peak=proof['peak'],httpPeak=proof['httpPeak'],queued=proof['queued'],
                                      resumed=proof['resumed'],queueWaitUs=proof['queueWaitUs'])
                self.tally['brokerClosed']=True
            finally:
                self.source=None
                if not ok:
                    # No new source read is possible. Dispose outstanding owned handles
                    # once; their ACKs remain explicitly unverified on the failure path.
                    for handle in self.handles-self.closed_dispatch:
                        n=self.handle_ids.get(handle);rec=self.resources.get(n)
                        pending=next((w['pause'] for w in self.waits.values() if w.get('pause',{}).get('requestId')==handle),{})
                        uri=rec['url'] if rec else pending.get('request',{}).get('url')
                        kind=rec['type'] if rec else pending.get('resourceType')
                        self.tally['denials'].append({'reason':'STOPPED','phase':'CLEANUP_DISPOSITION',**self.path_labels.label(uri),'route':safe_route(uri),'type':kind if kind in KNOWN_TYPES else 'UNKNOWN'})
                        self.refuse_handle(handle,self.session)
        self.r.update(source_closed=True,source_removed=True)
