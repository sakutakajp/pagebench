"""Native fourth fixture only. No HTTPS adapter can be constructed here."""
from pathlib import Path
from notice import DisposeNotice, confirm_notice
import json
import shutil, subprocess
from authority import require
from runtime import Stop
from module_page import BASE, completed, live_document, ModuleFixture, ModuleMemory
from fixture_checks import checks
from unit_observer import Observation, UNIT
from audit_entry import auditor
from accounting import CountedPercent,CountedLocal,CountedRetirement
from module_page import ModulePage,ModuleLive
from rum import RumEvents, MODE
from measure import DOC
from shutdown import nonfinite, unique

class Memory(ModuleMemory):
    def __init__(self):
        self.child=subprocess.Popen([shutil.which('node'),str(Path(__file__).resolve().parent.parent/'ja-font-roles/fixture-source.mjs'),'--percent-fixture'],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,close_fds=True,
            env={'PATH':'/usr/bin:/bin','LANG':'C'},cwd='/')
        self.buf=bytearray()
        self.bound=False

class Staged(DisposeNotice,RumEvents,CountedRetirement,ModulePage,CountedLocal):
    broker_class=ModuleLive

class Fourth(DisposeNotice,RumEvents,CountedRetirement,ModuleFixture,CountedPercent):
    broker_class=Memory

    def collect(self):
        super().collect()
        require(self.rum_ok() and self.tally['moduleFixture']=='DYNAMIC_LITERAL_LOADED' and self.cut and
                self.source is None and self.trace_phase=='SEALED' and self.frame_read(DOC)==(self.frame_key,self.loader),'LOCAL_FIXTURE')
        self.owner.prove(self.call,DOC)
        value=self.call('Runtime.evaluate',{'expression':"document.documentElement.dataset.rumFailure === 'observed' && document.documentElement.dataset.contentProof === 'read' && document.head.querySelectorAll('link[rel=prefetch][as=style]').length === 1 && document.head.querySelector('template[data-fixture-prefetch]').content.childElementCount === 0",
            'returnByValue':True,'allowUnsafeEvalBlockedByCSP':False,'timeout':2000},self.session)
        require('exceptionDetails' not in value and value.get('result',{}).get('value') is True and
                self.frame_read(DOC)==(self.frame_key,self.loader),'LOCAL_FIXTURE')
        parents=[r for r in self.resources.values() if r['url']==BASE+'burst-0.js']
        require(len(parents)==1 and completed(self,parents[0]) and parents[0]['bytes']==1024*1024,'LOCAL_FIXTURE')
        content=[r for r in self.resources.values() if 'contentPause' in r]
        require(len(content)==1 and content[0]['type']=='Fetch' and content[0]['pauseType']=='XHR'
                and content[0]['mime']=='application/json' and content[0]['ack'] and content[0]['finished']
                and content[0]['response'] and content[0]['bytes']>0,'LOCAL_FIXTURE')
        styles=[r for r in self.resources.values() if 'stylePause' in r]
        require(len(styles)==1 and styles[0]['url']=='https://staging.hirameki.dev/_nuxt/future.css'
                and styles[0]['type']=='Other' and styles[0]['pauseType']=='Fetch' and styles[0]['pauseMarked']
                and styles[0]['responseType']=='Other' and styles[0]['mime']=='text/css'
                and styles[0]['ack'] and styles[0]['finished'] and styles[0]['bytes']>0,'LOCAL_FIXTURE')
        self.tally['stylePrefetchFixture']='PROMOTED_CSS_MARKED_OTHER_FINISHED'
        self.tally['contentQueryFixture']='FETCH_XHR_JSON_RENDERER_READ'
        self.tally['largeParentFixture']=True
        self.tally['literalFanoutFixture']=True
        self.tally['templateLiteralFixture']=True
        self.tally['rumCondition']=MODE
        self.end_lifecycle_telemetry()

    def end_lifecycle_telemetry(self):
        # The fixture has audited its trace and checked its final DOM witnesses.
        # Its broker is gone; the page session is still owned until exercise enters retire().
        require(self.cut and self.trace_phase == 'SEALED' and self.source is None
                and self.r['source_closed'] and self.r['source_removed'] and self.tally['brokerClosed']
                and not self.pending and not self.waits and not self.active and not self.probe_open
                and self.owner.granted and live_document(self)
                and 'lifecycleDisableAck' not in self.tally, 'CLOSE_UNSETTLED')
        self.tally['lifecycleDisableAck'] = False
        cmd = self.send('Page.setLifecycleEventsEnabled', {'enabled': False}, self.session)
        # No event dispatch or score-input mutation is permitted while waiting for this ACK.
        raw = self.frame(b'\0', 4096)
        try:
            packet = json.loads(raw, object_pairs_hook=unique, parse_constant=nonfinite)
        except (ValueError, UnicodeError, RecursionError):
            raise Stop('CLOSE_UNSETTLED') from None
        require(type(packet) is dict and type(packet.get('id')) is int and
                packet == {'id': cmd, 'sessionId': self.session, 'result': {}}, 'CLOSE_UNSETTLED')
        self.tally['lifecycleDisableAck'] = True

def finish(row):
    physical=('source_closed','source_removed','clean_protocol','unit_collected','root_removed')
    protocol=('disposeAck','contextsEmpty','inventoryEmpty','rootSelf','ack','eof')
    proof={k:row.get(k) for k in physical}
    proof.update({k:row['shutdown'].get(k) for k in protocol})
    proof.update(unitExit=row.get('unit_exit'),brokerClosed=row['producer'].get('brokerClosed'),
                 cleanPaths=row['paths']=={'fixed':1,'redacted':0,'missing':0},dispositions=row.get('cdp_denied'),
                 denials=len(row['producer']['denials']))
    require(auditor('--finish',proof)=={'clean':True},'PROCESS_BARRIER')
    confirm_notice(row)

def fourth_gate(service,binary,row,witness,factory):
    require(factory is Fourth and service.UNIT==UNIT and witness=='OTHER_FETCH','PROCESS_BARRIER')
    manager=None
    def create(process,*args):
        nonlocal manager
        manager=process
        w=Fourth(process,*args)
        w.witness=witness
        return w
    service.Wire=create
    observer=row['_unitObserver']=Observation()
    timeout=False
    returned=False
    try:
        service.exercise(row)
        returned=True
    except subprocess.TimeoutExpired as e:
        timeout=observer.client_args is not None and e.cmd is observer.client_args and e.timeout==65
        raise
    finally:
        del row['_unitObserver']
        code=manager.returncode if manager is not None else None
        row['managerWaitStatus']=code if type(code) is int and -64<=code<=255 else None
        row['unitObservation']=observer.finish(row,timeout)
        row['serviceReturned']=returned
        bits=row['fixtureChecks']=checks(row,binary)
        bits['dispositions']=type(row.get('cdp_denied')) is int and row['cdp_denied']==1
        bits['paths']=row.get('paths')=={'fixed':1,'redacted':0,'missing':0}
        bits['page_pauses']=type(row.get('pauses')) is int and row['pauses']==19
        t=row.get('producer') or {}
        budget=t.get('commandBudget') or {}
        bits['owned_trace_budget']=(budget.get('firstFault') is None and budget.get('fulfill')==18
            and 400<=budget.get('read',0)<=480 and budget.get('close')==1
            and budget.get('traceBytes',0)==row.get('trace_bytes') and 0<budget.get('ordinary',0)<=400)
        bits['lifecycle_disable_ack']=t.get('lifecycleDisableAck') is True
        bits['font_roles']=t.get('fontPresentation',{}).get('result')=='FIXTURE_VERIFIED'
        bits['declared_style_prefetch']=t.get('stylePrefetchFixture')=='PROMOTED_CSS_MARKED_OTHER_FINISHED'
        bits['content_query_fixture']=t.get('contentQueryFixture')=='FETCH_XHR_JSON_RENDERER_READ'
        bits['large_parent_fixture']=t.get('largeParentFixture') is True and t.get('literalFanoutFixture') is True
        bits['template_literal_fixture']=t.get('templateLiteralFixture') is True
        bits['rum_exact_failure']=t.get('rumCounts')==dict(start=1,pause=1,ack=1,terminal=1) and t.get('rumCondition')==MODE
    require(row['unitObservation']['firstServiceFailure'] is None and returned and code==0 and
            all(v is True for v in bits.values()),'BURST_PROOF')
