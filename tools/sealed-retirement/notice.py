"""Separate sealed measurement input, owned disposal status, and mandatory target lifetime proof."""
import json
import select
from hashlib import sha256
from seal import METHOD, DOC, history_view, exact_history, seal_inputs, restore_inputs
from authority import require
from owned import ALL, ident
from protocol import Wire
from runtime import Stop
from shutdown import nonfinite, unique

OBSERVED='OBSERVED_PENDING'
RETIRED='LIFETIME_PROVED'
CONFIRMED='CONFIRMED_AFTER_CLEANUP'

def confirm_notice(row):
    # Called after the independent finish auditor returned clean, before admission/report.
    tally=row['producer']
    require(tally.get('scoreInputState')=='RESTORED_AFTER_EOF','PROCESS_BARRIER')
    if 'retirementScope' in tally:
        require(tally['retirementScope']==RETIRED and row['shutdown'].get('scopeRetired') is True,'PROCESS_BARRIER')
        tally['retirementScope']=CONFIRMED
    if 'disposeLoading' in tally:
        require(tally.get('retirementScope')==CONFIRMED and tally['disposeLoading']==RETIRED and
                row['shutdown'].get('disposeLoadingRetired') is True,'PROCESS_BARRIER')
        tally['disposeLoading']=CONFIRMED

class DisposeNotice:
    def settled_notice(self):
        r,t,a=self.r,self.tally,self.owner
        return (self.role=='MEASURE' and self.cut and self.trace_phase=='SEALED'
                and r['trace_closed'] is True and r['rendered'] is True and r['custom_font'] is True
                and t.get('pageContent')=='ORIGINAL_VISIBLE' and
                t.get('fontPresentation',{}).get('result')==('FIXTURE_VERIFIED' if self.fixture_burst else 'STAGE_VERIFIED')
                and self.source is None and t.get('brokerClosed') is True and r['source_closed'] is True
                and r['source_removed'] is True and a.closing and a.granted is False
                and not self.pending and not self.waits and not self.active and not self.probe_open and self.half_bytes==0
                and not t['denials'] and self.handles==self.closed_dispatch and self.rum_ok()
                and t['pairMessagesWritten']==t['http']==t['ack']==t['finished']==len(self.resources)
                and set(self.handle_ids)==self.broker_replies
                and all(v.get('ack') is True and v.get('response') is True and v.get('finished') is True
                        for v in self.resources.values())
                and all(v.get('finished') is True for v in self.local.values())
                and r['finished']==r['acks']==r['terminals']==len(self.resources)==r['pauses']-1)

    def root_event(self,method,params):
        # A root inventory notification has no page capability. Track the page's actual retirement
        # without requiring title/presentation equality; a session cannot become attached again.
        if method=='Target.targetInfoChanged' and isinstance(params.get('targetInfo'),dict):
            info=params['targetInfo']
            if info.get('targetId')==self.owner.page:
                if (info.get('type')!='page' or info.get('browserContextId')!=self.owner.context
                        or info.get('url')!=DOC or type(info.get('attached')) is not bool
                        or (getattr(self,'_page_unattached',False) and info['attached'])):
                    self.fail('INFO_FIELDS')
                if not info['attached']:
                    self._page_unattached=True
        super().root_event(method,params)

    def original_document(self):
        binding=self.document_identity()
        n=getattr(self,'first_html_id',None)
        doc=self.resources.get(n,{})
        h=doc.get('handle')
        html=getattr(self,'first_html',None)
        return (self.command_binding==self.frame_binding==binding and all(ident(v) for v in binding)
                and self.initial_loader!=self.loader and not self.frame_recommitted and self.owner.urls=={DOC}
                and self.navigation==DOC==self.direct[self.owner.page].get('url') and self.navigate_sent
                and ident(n) and ident(h) and doc.get('network')==self.handle_ids.get(h)==n
                and h in self.broker_replies and h in self.closed_dispatch
                and doc.get('type')==doc.get('pauseType')=='Document' and doc.get('url')==DOC
                and doc.get('method')=='GET' and doc.get('mime')=='text/html'
                and isinstance(html,bytes) and 0<len(html)==doc.get('bytes')<=262144
                and sha256(html).hexdigest()==doc.get('documentBodyDigest'))

    def page_observation(self,packet,expected,context,clear_before_send):
        # All nonmatching traffic remains with the strict lifetime reader.
        method=packet.get('method')
        if method not in ('Page.frameStartedLoading',METHOD):
            return False
        a=self.owner
        page=a.page
        # A finite verdict is attached to the same wire observation. Only the first failed
        # predicate is recorded; no raw value is projected even for unrecognized data.
        def verdict(label):
            self.close_packet['scope']=label
            self.tally['retirementTrail'][-1]['scope']=label
            return label in ('OWNED_LOADING','OWNED_EXACT_HISTORY')
        if set(packet)!={'method','params','sessionId'} or not isinstance(packet['params'],dict):
            return verdict('SHAPE')
        if packet['sessionId']!=self.session or not ident(self.session):
            return verdict('SENDER')
        if not clear_before_send:
            return verdict('INPUT_ALREADY_READY')
        if self.close_phase!='DISPOSE' or self.seq!=expected or self.terminal['disposeAck']:
            return verdict('COMMAND_WINDOW')
        if self.terminal['events']>=32:
            return verdict('EVENT_BOUND')
        if (a.rows.get(page)!='page' or a.attached.get(page)!=a.session or a.session!=self.session
                or page in a.destroyed or self.session in a.detached or page in self.info_unattached
                or getattr(self,'_page_unattached',False) or self.session in self.inspector_ended
                or self.frame_step!=0):
            return verdict('OWNER_LIFETIME')
        if (not ident(self.frame_key) or not ident(self.loader) or a.context!=context
                or self.direct[page].get('browserContextId')!=context or
                self.document_identity()!=self._frozen_owner):
            return verdict('DOCUMENT_BINDING')
        if (not self.settled_notice() or self.tally.get('scoreInputState')!='FROZEN'
                or type(self._score_bytes) is not bytes):
            return verdict('UNSETTLED')
        p=packet['params']
        if method=='Page.frameStartedLoading':
            if p!={'frameId':self.frame_key}:
                return verdict('FRAME_OR_SHAPE')
            if self.terminal['events']!=0 or 'disposeLoading' in self.tally:
                return verdict('LOADING_ORDER')
            self.tally['disposeLoading']=OBSERVED
            verdict('OWNED_LOADING')
        else:
            if not exact_history(history_view(p,self.frame_key)):
                return verdict('HISTORY_FIELDS')
            if not self.original_document():
                return verdict('ORIGINAL_DOCUMENT')
            if self.tally['sealedHistoryCount']<1:
                return verdict('NO_MEASURED_HISTORY')
            self.tally['retirementHistoryCount']=self.tally.get('retirementHistoryCount',0)+1
            verdict('OWNED_EXACT_HISTORY')
        self.tally['retirementScope']=OBSERVED
        self.terminal.update(events=self.terminal['events']+1,domain='PAGE',owner='PAGE')
        return True

    def root_reply(self,method,params):
        a=self.owner
        context=a.context
        operations={'DISPOSE':('Target.disposeBrowserContext',{'browserContextId':context}),
                    'CONTEXTS':('Target.getBrowserContexts',{}),'INVENTORY':('Target.getTargets',{'filter':ALL}),
                    'ROOT_SELF':('Target.getTargetInfo',{})}
        require(a.granted is False and self.source is None and
                operations.get(self.close_phase)==(method,params),'CLOSE_STATE')
        disposing=self.close_phase=='DISPOSE'
        clear_before_send=False
        if disposing:
            require(ident(context) and context!=self.default,'CLOSE_STATE')
            self._score_bytes=seal_inputs(self)
            self._frozen_owner=self.document_identity()
            clear_before_send=not self.buf and not select.select([self.child.stdout],[],[],0)[0]
        expected=Wire.send(self,method,params)
        while True:
            try:
                raw=self.frame(b'\0',1048576)
            except Stop as exc:
                self.fail('PIPE_END' if str(exc)=='UNIT_OR_BROWSER_EXIT' else 'PIPE_BOUND')
            try:
                packet=json.loads(raw,object_pairs_hook=unique,parse_constant=nonfinite)
            except (ValueError,UnicodeError,RecursionError):
                self.fail('FORMAT')
            if not isinstance(packet,dict):
                self.fail('FORMAT')
            if 'id' in packet:
                if (set(packet)!={'id','result'} or type(packet['id']) is not int
                        or packet['id']!=expected or not isinstance(packet['result'],dict)):
                    self.fail('REPLY')
                return packet['result']  # inherited retire() requires exactly {}
            if disposing and self.page_observation(packet,expected,context,clear_before_send):
                continue
            # All other packets take the original strict terminal path, including the second notice.
            self._parsed_frame=raw
            self.read_close_packet()

    def drain(self):
        super().drain()
        if self.tally.get('retirementScope')==OBSERVED:
            a=self.owner
            require(self.ended() and self.settled_notice() and
                    self.document_identity()==self._frozen_owner
                    and a.attached.get(a.page)==self.session and a.detached==set(a.attached.values())
                    and a.destroyed==a.created-{a.root} and self.session in a.detached and a.page in a.destroyed,
                    'PROCESS_BARRIER')
            self.terminal['scopeRetired']=True
            self.tally['retirementScope']=RETIRED
            if self.tally.get('disposeLoading')==OBSERVED:
                self.terminal['disposeLoadingRetired']=True
                self.tally['disposeLoading']=RETIRED
        restore_inputs(self)
