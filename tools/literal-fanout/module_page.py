"""Send per-request evidence only on the already-owned private broker pipe."""
from hashlib import sha256
import re
import shutil
import subprocess
from pathlib import Path

from authority import require
from closed_unit import ObservedPercent, fixture_receipt as original_receipt
from burst import native_gate
from unit_observer import UNIT, Observation
from runtime import Stop
from measure import DOC
from referrer import EvidencePage, EvidenceBroker, JS_MIME, START, PAUSE, policy, header
from owned import ident
from ledger_receipt import safe_facts

SCRIPT = re.compile(r'https://staging\.hirameki\.dev/_nuxt/[A-Za-z0-9_-][A-Za-z0-9._-]{0,159}\.js')
POLICY = 'strict-origin-when-cross-origin'
BASE = 'https://staging.hirameki.dev/_nuxt/'

def script(url):
    return isinstance(url, str) and SCRIPT.fullmatch(url) is not None

def originator(params, ref):
    """A browser-issued script initiator must independently name this exact source."""
    obj = params.get('initiator')
    if not isinstance(obj, dict) or obj.get('type') != 'script' or not script(ref):
        return False
    frames = (obj.get('stack') or {}).get('callFrames', []) if isinstance(obj.get('stack', {}), dict) else []
    first = frames[0].get('url') if isinstance(frames, list) and frames and isinstance(frames[0], dict) else None
    direct = obj.get('url')
    return (first == ref or direct == ref) and all(v in (None, ref) for v in (first, direct))

def completed(page, r):
    h = r['handle']
    proof = r.get('pairFacts') or {}
    return (script(r['url']) and r['type'] == r['pauseType'] == 'Script' and r['method'] == 'GET'
            and r.get('mime') in JS_MIME and type(r.get('bytes')) is int and 0 < r['bytes'] <= 8*1024*1024
            and r.get('ack') is True and r.get('response') is True and r.get('finished') is True
            and h in page.broker_replies and h in page.closed_dispatch and page.handle_ids.get(h) == r['network']
            and all(proof.get(k) is True for k in ('sessionOwned','startFrame','pauseFrame','loader','document',
                                                    'network','url','method')))

def live_document(page):
    owner = page.owner
    binding = page.document_identity()
    n = getattr(page, 'first_html_id', None)
    doc = page.resources.get(n, {})
    h = doc.get('handle')
    body = getattr(page, 'first_html', None)
    return (page.r['page_bound'] is True and all(ident(x) for x in binding)
            and owner.session == page.session == owner.attached.get(owner.page)
            and owner.page in owner.created and owner.rows.get(owner.page) == 'page'
            and not owner.creating and not owner.closing and not owner.detached and not owner.destroyed
            and page.command_binding == page.frame_binding == binding and not page.frame_recommitted
            and page.navigation == DOC and owner.urls == {DOC} and page.loader != page.initial_loader
            and page.role == 'MEASURE' and getattr(page, 'navigate_sent',False) and page.close_phase is None
            and ident(n) and ident(h) and page.handle_ids.get(h) == n == doc.get('network')
            and h in page.closed_dispatch and h in page.broker_replies
            and doc.get('type') == doc.get('pauseType') == 'Document' and doc.get('url') == DOC
            and doc.get('mime') == 'text/html' and doc.get('method') == 'GET'
            and all(doc.get(k) is True for k in ('ack','finished','response'))
            and isinstance(body,bytes) and 0 < len(body) == doc.get('bytes') <= 262144
            and sha256(body).hexdigest() == doc.get('documentBodyDigest'))

def claimed_parent(page, v):
    a, b = v['start']['params'], v['pause']['params']
    ar, br = a['request'], b['request']
    ref = header(ar)
    if not (script(ref) and ref == header(br) and script(ar['url']) and ar['url'] != ref):
        return
    rec = page.resources[a['requestId']]
    def record(enum):
        rec['_moduleDecision'] = enum
    if page._moduleViews != (True, True, True):
        flags = page._moduleViews or (False,False,False)
        rec['_moduleViews'] = dict(networkPolicy=flags[0],fetchPolicy=flags[1],scriptInitiator=flags[2])
        record('BROWSER_EVIDENCE_INCOMPLETE')
        return
    if not (page.owner.granted and not page.owner.closing
            and not page.cut and page.trace_phase == 'ACTIVE' and page.tally['stage'] == 'NAVIGATION'
            and v['start']['sessionId'] == v['pause']['sessionId'] == page.session
            and a['frameId'] == b['frameId'] == page.frame_key and a['loaderId'] == page.loader
            and a['documentURL'] == DOC and a['type'] == b['resourceType'] == 'Script'
            and ar['method'] == br['method'] == 'GET' and ar['url'] == br['url']
            and a['requestId'] == b['networkId'] and rec['handle'] == b['requestId']):
        record('CHILD_EVIDENCE_INCOMPLETE')
        return
    if not live_document(page):
        record('DOCUMENT_EVIDENCE_INCOMPLETE')
        return
    if any(w.get(k,{}).get('request',{}).get('url') == ref for w in page.waits.values() for k in ('start','pause')):
        record('PARENT_AMBIGUOUS')
        return
    prior = [r for r in page.resources.values() if r['url'] == ref]
    if len(prior) != 1 or not completed(page, prior[0]) or prior[0]['network'] in page.active:
        record('PARENT_EVIDENCE_INCOMPLETE')
        return
    record('JOIN_SUBMITTED')
    return {'handle':prior[0]['handle'], 'network':prior[0]['network']}

class ModuleMessages:
    def pop(self):
        packet=super().pop()
        label=packet.get('moduleCheck')
        self.module_fault=label if label in ('TRANSPORT_PARENT','DYNAMIC_LITERAL','CLAIM_SHAPE') else None
        self.ledger_facts = (safe_facts(packet.get('ledgerFacts')) if self.module_fault in ('TRANSPORT_PARENT','DYNAMIC_LITERAL') else None)
        return packet

    def send(self, packet):
        if packet['op'] == 'release':
            row = self.page.resources[packet['network']]
            if completed(self.page,row) and row['handle']==packet['handle']:
                packet = {**packet, 'completedScript':True}
        elif packet['op'] == 'pair':
            claim = claimed_parent(self.page,packet)
            if claim is not None:
                packet = {**packet,'module':claim}
        return super().send(packet)

class ModuleLive(ModuleMessages, EvidenceBroker):
    pass

class ModuleEvents:
    def stage_event(self, method, p, sender):
        if self.source is not None:
            self.source.page = self
        if method not in (START, PAUSE):
            return super().stage_event(method,p,sender)
        start = method == START
        n = p.get('requestId' if start else 'networkId')
        pending = self.waits.get(n, {}) if ident(n) else {}
        req = p.get('request')
        good = isinstance(req,dict) and policy(req) == POLICY
        # Classification only. Raw header syntax/duplicates and ownership are checked
        # by the inherited receiver before it can ever issue a pair on this channel.
        rh = req.get('headers') if isinstance(req,dict) else None
        rv = next((v for k,v in rh.items() if isinstance(k,str) and k.lower()=='referer'), None) if isinstance(rh,dict) else None
        source = originator(p,rv) if start else pending.get('_moduleIssuer') is True
        other = pending.get('_modulePolicy') is True
        self._moduleViews = (good if start else other,other if start else good,source)
        try:
            super().stage_event(method,p,sender)
            if ident(n) and n in self.waits and ('start' if start else 'pause') in self.waits[n]:
                self.waits[n]['_modulePolicy'] = good
                if start:
                    self.waits[n]['_moduleIssuer'] = source
        finally:
            self._moduleViews = None

    def process_broker(self):
        already_recorded = 'firstReferer' in self.tally
        try:
            super().process_broker()
        except Stop:
            fact=self.tally.get('firstReferer')
            handle=getattr(self.source,'refused_handle',None)
            rec=self.resources.get(self.handle_ids.get(handle),{}) if ident(handle) else {}
            if not already_recorded and fact and fact.get('join')=='EXACT_HANDLE':
                fact['moduleCheck']=getattr(self.source,'module_fault',None) or rec.get('_moduleDecision','NO_CLAIM')
                if fact['moduleCheck'] in ('TRANSPORT_PARENT','DYNAMIC_LITERAL'):
                    fact['controllerJoinSubmitted'] = rec.get('_moduleDecision')=='JOIN_SUBMITTED'
                    fact['transportParent'] = getattr(self.source,'ledger_facts',None)
                if '_moduleViews' in rec:
                    fact['moduleViews']=rec['_moduleViews']
            raise

class ModulePage(ModuleEvents,EvidencePage):
    pass

class ModuleMemory(ModuleMessages,EvidenceBroker):
    def __init__(self):
        self.child=subprocess.Popen([shutil.which('node'),str(Path(__file__).with_name('fixture-source.mjs')),
            '--percent-fixture'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            close_fds=True,env={'PATH':'/usr/bin:/bin','LANG':'C'},cwd='/')
        self.buf=bytearray()
        self.bound=False

class ModuleFixture(ModuleEvents,ObservedPercent):
    broker_class=ModuleMemory

    def collect(self):
        super().collect()
        proven=[r for r in self.resources.values() if r.get('_moduleDecision')=='JOIN_SUBMITTED']
        require(len(proven)==1 and completed(self,proven[0]) and proven[0]['url']==BASE+'burst-7.js'
                and self.cut and self.source is None and self.trace_phase=='SEALED'
                and self.tally.get('brokerClosed') and self.frame_read(DOC)==(self.frame_key,self.loader),'LOCAL_FIXTURE')
        self.owner.prove(self.call,DOC)
        value=self.call('Runtime.evaluate',{'expression':"document.documentElement.dataset.moduleProof === 'loaded'",
            'returnByValue':True,'allowUnsafeEvalBlockedByCSP':False,'timeout':2000},self.session)
        require('exceptionDetails' not in value and value.get('result',{}).get('value') is True
                and self.frame_read(DOC)==(self.frame_key,self.loader),'LOCAL_FIXTURE')
        self.tally['moduleFixture']='DYNAMIC_LITERAL_LOADED'

def module_receipt(row,status):
    result=original_receipt(row,status)
    if (row.get('producer') or {}).get('moduleFixture')=='DYNAMIC_LITERAL_LOADED':
        result['moduleFixture']='DYNAMIC_LITERAL_LOADED'
    return result

def module_gate(service, binary, row, *args):
    if not args or args[-1] is not ModuleFixture:
        return native_gate(service, binary, row, *args)
    if service.UNIT != UNIT:
        raise Stop("PROCESS_BARRIER")
    observer = row["_unitObserver"] = Observation()
    manager_timeout = False
    try:
        proof = native_gate(service, binary, row, *args)
    except subprocess.TimeoutExpired as exc:
        manager_timeout = (observer.client_args is not None and exc.cmd is observer.client_args
                           and exc.timeout == 65)
        raise
    finally:
        del row["_unitObserver"]
        row["unitObservation"] = observer.finish(row, manager_timeout)
    # A positive contradiction cannot authorize the next step. Missing service
    # information is never substituted for the original wait/collection checks.
    if row["unitObservation"]["firstServiceFailure"] is not None:
        raise Stop("PROCESS_BARRIER")
    return proof
