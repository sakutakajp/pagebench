"""Account for one owned loading notification while a written root disposal awaits its reply."""
import json
import select
from authority import require
from owned import ident
from protocol import Wire
from runtime import Stop
from shutdown import nonfinite, unique

OBSERVED='OBSERVED_PENDING'
RETIRED='LIFETIME_PROVED'
CONFIRMED='CONFIRMED_AFTER_CLEANUP'

def confirm_notice(row):
    # Called after the independent finish auditor returned clean, before admission/report.
    tally=row['producer']
    if 'disposeLoading' in tally:
        require(tally['disposeLoading']==RETIRED and row['shutdown'].get('disposeLoadingRetired') is True,
                'PROCESS_BARRIER')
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

    def root_reply(self,method,params):
        if method!='Target.disposeBrowserContext':
            return super().root_reply(method,params)
        a=self.owner
        context=a.context
        require(self.close_phase=='DISPOSE' and a.granted is False and self.source is None
                and ident(context) and context!=self.default and params=={'browserContextId':context},'CLOSE_STATE')
        # send() returns its exact sequence only after writing and flushing the root pipe.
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
            page=a.page
            if (packet=={'method':'Page.frameStartedLoading','sessionId':self.session,'params':{'frameId':self.frame_key}}
                    and clear_before_send and self.close_phase=='DISPOSE' and self.seq==expected and self.terminal['disposeAck'] is False
                    and self.terminal['events']==0 and 'disposeLoading' not in self.tally
                    and ident(self.frame_key) and ident(self.loader) and ident(self.session)
                    and a.rows.get(page)=='page' and a.attached.get(page)==a.session==self.session
                    and not a.detached and not a.destroyed and page not in self.info_unattached
                    and self.session not in self.inspector_ended and self.frame_step==0
                    and a.context==context==self.direct[page].get('browserContextId') and self.settled_notice()):
                self.terminal.update(events=1,domain='PAGE',owner='PAGE')
                self.tally['disposeLoading']=OBSERVED
                self._notice_owner=(page,self.session,context,self.frame_key,self.loader)
                continue
            # All other packets take the original strict terminal path, including the second notice.
            self.buf[:0]=raw+b'\0'
            self.read_close_packet()

    def drain(self):
        super().drain()
        if self.tally.get('disposeLoading')==OBSERVED:
            a=self.owner
            require(self.ended() and self.settled_notice() and
                    (a.page,self.session,a.context,self.frame_key,self.loader)==self._notice_owner
                    and a.attached.get(a.page)==self.session and a.detached==set(a.attached.values())
                    and a.destroyed==a.created-{a.root} and self.session in a.detached and a.page in a.destroyed,
                    'PROCESS_BARRIER')
            self.terminal['disposeLoadingRetired']=True
            self.tally['disposeLoading']=RETIRED
