"""One destination-bound, browser-blocked telemetry POST. No transport capability."""
import json,time
from terminal import terminal_view
from attribution import CAP, beacon_url
from authority import require
from owned import ident
from safe_headers import select_headers,unique_members
from method_evidence import initiator_facts
from destination import destination_class
from module_page import live_document
from measure import DOC
from runtime import Stop

START='Network.requestWillBeSent'
PAUSE='Fetch.requestPaused'
FAILED='Network.loadingFailed'
MODE='EXACT_ENDPOINT_POST_BLOCKED_V1'

class RumEvents:
    def __init__(self,*args):
        super().__init__(*args)
        self.rum=None
        self.rumWire={"events":[]}
        self.beacon_write=None
        self.refusal_complete=False

    def fault(self,label):
        self.tally.setdefault('rumFault',label)
        self.deny('RUM_PROOF',self.session,{},'XHR')

    def need(self,ok,label):
        if not ok:self.fault(label)

    def send(self,method,params,session=None):
        # The candidate records only the exact bounded Beacon fulfillment used by this browser.
        mark=None
        if method=='Fetch.fulfillRequest' and session==self.session:
            h=params.get('requestId'); n=self.handle_ids.get(h)
            row=self.resources.get(n,{})
            if beacon_url(row.get('url')):
                import base64
                self.need(self.beacon_write is None and params.get('responseCode')==200
                          and isinstance(params.get('body'),str) and 0<len(params['body'])<=4*((CAP+2)//3),'BEACON_BYTES')
                data=base64.b64decode(params['body'],validate=True)
                self.need(0<len(data)<=CAP and len(data)==row.get('bytes'),'BEACON_BYTES')
                mark=(n,h)
        cmd=super().send(method,params,session)
        if mark:self.beacon_write=mark
        return cmd

    def beacon(self):
        rows=[r for r in self.resources.values() if beacon_url(r['url'])]
        if len(rows)!=1:return None
        r=rows[0];h=r['handle'];n=r['network']
        if (self.beacon_write!=(n,h) or self.handle_ids.get(h)!=n or r['method']!='GET'
            or r['type']!='Script' or r['pauseType']!='Script' or r.get('mime') not in ('text/javascript','application/javascript')
            or not all(r.get(k) is True for k in ('ack','finished','response'))
            or not all(r['pairFacts'].get(k) is True for k in ('sessionOwned','startFrame','pauseFrame','loader','document','network','url','method'))
            or h not in self.broker_replies or h not in self.closed_dispatch or n in self.active):return None
        return n

    def stage_event(self,m,p,s):
        try:
            return self._checked_event(m,p,s)
        except Stop:
            if m==FAILED and self.rum is not None and not self.tally.get('rumTerminalFaultRecorded'):
                v=self.rum
                view=terminal_view(p, p.get('requestId')==v['n'], s==self.session,
                                   v.get('cmd') is not None,v['ack'],v['terminal'])
                if view['reason']=='MATCH':view['reason']='PRIOR_GUARD'
                self.tally['rumTerminal']=view
                self.tally['rumTerminalFaultRecorded']=True
            raise

    def _checked_event(self,m,p,s):
        n=p.get('networkId' if m==PAUSE else 'requestId')
        req=p.get('request',{})
        target=isinstance(req,dict) and destination_class(req.get('url'))=='RUM_QUERY'
        v=self.rum
        own=v is not None and n==v['n']
        if not (own or target):
            if v and s!=self.session:self.fault('FOREIGN')
            if v and m in (START,PAUSE):
                self.need(p.get('requestId')!=v.get('h') and
                    (n in self.resources or n in self.waits or len(self.resources)+len(self.waits)+self.retired_local+1<400),'ID_OR_LIMIT')
            return super().stage_event(m,p,s)
        self.need(s==self.session and self.owner.granted and not self.owner.closing and not self.cut
                  and self.source is not None and self.trace_phase=='ACTIVE' and self.tally['stage']=='NAVIGATION'
                  and live_document(self),'OWNER')
        self.need(ident(n) and n not in self.resources and n not in self.local and self.r['pauses']<=400,'IDENTITY')
        if v:self.need(time.monotonic()-v['born']<4,'DEADLINE')
        if m==FAILED:
            view=terminal_view(p, own, s==self.session, v.get('cmd') is not None, v['ack'], v['terminal'])
            if view['reason']!='MATCH' or 'rumTerminal' not in self.tally:
                self.tally['rumTerminal']=view
            self.need(view['reason']=='MATCH','FAILURE_TERMINAL')
            self.rumWire['events'].append(dict(kind='failed',session=s,network=n))
            v['terminal']=True;self.rum_progress();return
        self.need(m in (START,PAUSE) and target  and req.get('method')=='POST'
                  and p.get('frameId')==self.frame_key and p.get('type' if m==START else 'resourceType')=='XHR'
                  and not req.get('urlFragment') and not p.get('redirectHasExtraInfo') and
                  not any(k in p for k in ('redirectResponse','redirectedRequestId','responseStatusCode','responseHeaders','responseErrorReason')),
                  'ENVELOPE')
        try:select_headers(req.get('headers'),req['url'])
        except ValueError:self.fault('HEADERS')
        signal=(req.get('hasPostData') is True,'postData' in req,'postDataEntries' in req)
        self.need(signal[0],'BODY_SIGNAL')
        issuer=self.beacon()
        self.need(issuer is not None,'DELIVERED_ISSUER')
        if not v:
            self.need(n not in self.waits and len(self.waits)+len(self.resources)+self.retired_local<400,'UNSETTLED')
            v=self.rum={'n':n,'start':False,'pause':False,'cmd':None,'ack':False,'terminal':False,
                        'signal':signal,'url':req['url'],'issuer':issuer,'born':time.monotonic()}
            self.waits[n]={'born':v['born']}
        self.need(own or v['n']==n,'SECOND_ID')
        self.need(v['issuer']==issuer and v['signal']==signal and req['url']==v['url'] and n in self.waits,'PAIR_OR_LIFETIME')
        if m==START:
            self.need(not v['start'] and p.get('documentURL')==DOC and p.get('loaderId')==self.loader and
                      initiator_facts(self,m,p)==('script','MATCHED_DELIVERED_BEACON'),'ISSUER_OR_START')
            top=p['initiator']['stack']['callFrames'][0]
            self.need(top.get('url')==self.resources[issuer]['url'] and ident(top.get('scriptId')),'TOP_FRAME')
            self.rumWire['events'].append(dict(kind='start',session=s,network=n))
            v['top']=top['scriptId']
            v['start']=True
        else:
            h=p.get('requestId')
            self.need(not v['pause'] and ident(h) and h not in self.handles and h not in self.closed_dispatch,'HANDLE')
            self.rumWire['events'].append(dict(kind='pause',session=s,network=n,handle=h,frame=p['frameId'],url=req['url'],method='POST',type='XHR',signals=list(signal)))
            self.handles.add(h);v.update(h=h,pause=True)
        self.rum_progress()

    def event(self,m,p,s):
        if m.startswith('Debugger.') or m.startswith('Runtime.executionContext'):
            self.fault("UNEXPECTED_OBSERVER")
            return
        return super().event(m,p,s)

    def verify_refusal_owner(self, v, point):
        self.need(self.owner.granted and not self.owner.closing and not self.cut
                  and self.source is not None and self.trace_phase=='ACTIVE'
                  and self.tally['stage']=='NAVIGATION' and live_document(self)
                  and time.monotonic()-v['born']<4,'OWNER')
        self.need(self.frame_read(DOC)==(self.frame_key,self.loader),'FRAME')
        self.owner.prove(self.call,DOC)
        binding = dict(page=self.owner.page, context=self.owner.context, session=self.owner.session,
                       frame=self.frame_key, loader=self.loader)
        self.need(all(ident(value) for value in binding.values()) and self.owner.session==self.session
                  and point not in self.rumWire,'OWNER')
        if point=='after':
            self.need(binding==self.rumWire.get('before'),'OWNER')
        self.rumWire[point]=binding
        self.need(self.beacon()==v['issuer'] and time.monotonic()-v['born']<4,'DELIVERY')

    def advance_issuer(self):
        v=self.rum
        if not v or not (v['start'] and v['pause']):
            return
        if v['cmd'] is None:
            self.verify_refusal_owner(v,'before')
            h=v['h']
            self.need(v['cmd'] is None and h not in self.closed_dispatch,'DUPLICATE_COMMAND')
            self.closed_dispatch.add(h)
            self.r['paths']['fixed']+=1
            self.tally['rumRoute']='RUM_QUERY'
            v['cmd']=self.send('Fetch.failRequest',{'requestId':h,'errorReason':'BlockedByClient'},self.session)
            self.rumWire['events'].append(dict(kind='write',session=self.session,handle=h,cmd=v['cmd'],reason='BlockedByClient'))
            self.r['cdp_denied']+=1
        elif not self.refusal_complete and self.rum_settled():
            self.verify_refusal_owner(v,'after')
            self.refusal_complete=True
            self.tally['endpointProof']='OWNED_EXACT_ENDPOINT_FAILURE'
            self.waits.pop(v['n'])
            self.last_activity=time.monotonic()

    def rum_settled(self):
        v=self.rum
        return bool(v and v['start'] and v['pause'] and v['cmd'] is not None and v['ack'] and v['terminal'])

    def rum_progress(self):
        v=self.rum
        self.tally['rumCounts']={k:int(v[k]) for k in ('start','pause','ack','terminal')}

    def rum_ok(self):
        v=self.rum
        return (self.rum_settled() and self.refusal_complete and self.r['paths']==dict(fixed=1,redacted=0,missing=0) and self.r['cdp_denied']==1
                and v['h'] in self.closed_dispatch and v['h'] not in self.broker_replies
                and v['n'] not in self.resources and v['n'] not in self.local and v['n'] not in self.waits
                and v['h'] not in self.handle_ids and len(self.resources)+len(self.local)+1<=400)

    def pump(self,expected=None,owner=None):
        pkt=json.loads(self.frame(b'\0',1048576),object_pairs_hook=unique_members)
        if 'id' not in pkt:
            self.event(pkt['method'],pkt.get('params',{}),pkt.get('sessionId'));return None
        v=self.rum
        if v and v['cmd'] is not None and pkt['id']==v['cmd']:
            self.need(not v['ack'] and type(pkt['id']) is int and set(pkt)=={'id','sessionId','result'}
                      and pkt['sessionId']==self.session and pkt['result']=={} and time.monotonic()-v['born']<4,'ACK')
            self.rumWire['events'].append(dict(kind='ack',session=self.session,cmd=pkt['id'],resultEmpty=True))
            v['ack']=True;self.rum_progress();return None
        if pkt['id'] in self.pending:
            require(pkt.get('result')=={} and 'error' not in pkt and pkt.get('sessionId')==self.session,'FULFILL_ACK')
            h=self.pending.pop(pkt['id']);n=self.handle_ids[h];self.resources[n]['ack']=True;self.tally['ack']+=1;self.release(n)
            return None
        require(expected is not None and expected==pkt['id'] and pkt.get('sessionId')==owner and 'result' in pkt and 'error' not in pkt,'CDP_COMMAND')
        return pkt['result']

    def ended(self):
        return (all(self.terminal[k] is True for k in ('disposeAck','contextsEmpty','inventoryEmpty','rootSelf','ack','eof'))
                and self.owner.granted is False and self.source is None and self.r['clean_protocol'] is True
                and not self.pending and self.rum_ok())
