"""Fourth closed fixture only. Keep every raw pause, original log event and denied path."""
from measure import Measure,DOC,VISIBLE,safe_route,KNOWN_TYPES
import datetime,time,select,json,base64,hashlib
from authority import require
from runtime import Stop
from protocol import Wire
from owned import ident,ALL
from local_measure import LocalMeasure,PercentFixture,pixel_expression,pixel_verdict
from audit_entry import auditor
from command_lanes import CommandBudget

PAGE_VISIBLE = """(()=>{const h=document.querySelector('main#home-content h1#home-title');
return location.href==='https://staging.hirameki.dev/ja/'&&document.visibilityState==='visible'&&
h?.checkVisibility()===true&&h.getBoundingClientRect().height>0&&document.body.getBoundingClientRect().height>0})()"""

class CountedMeasure(Measure):
    def __init__(self, *args):
        super().__init__(*args)
        self.command_budget = CommandBudget(self.tally)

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
                self.advance_issuer()
                if self.load and not self.waits and not self.active and self.resources:
                    left=2-(time.monotonic()-self.last_activity)
                    if left<=0:break
                    if not self.buf and not self.source.buf and not select.select([self.child.stdout,self.source.child.stdout],[],[],left)[0]:continue
                self.pump()
            self.tally['stage']='TRACE';self.trace_phase='ENDING';self.call('Tracing.end',session=s)
            while self.stream is None:self.pump()
            buf=self.command_budget.read_trace(self)
            self.trace_phase='SEALED';self.r['trace_closed']=True;self.r['trace_bytes']=len(buf);self.tally['traceDigest']=hashlib.sha256(buf).hexdigest()
            self.tally['stage']='RENDER'
            if self.fixture_burst:self.tally['renderStep']='PAGE_SAMPLE'
            sample=self.evaluate(profile['sample'])
            if self.fixture_burst:self.tally['renderStep']='FRAME_AND_CONTENT'
            require(self.frame_read(DOC)==(self.frame_key,self.loader) and sample.get('state')=='ORIGINAL_CONTENT'
                    and sample.get('error_status') is None,'VISIBLE')
            if self.fixture_burst:self.tally['renderStep']='VISIBLE'
            visible=self.visible_result(self.evaluate(PAGE_VISIBLE))
            require(visible is True,'VISIBLE')
            self.tally['pageContent']='ORIGINAL_VISIBLE'
            if self.fixture_burst:self.tally['renderStep']='DOCUMENT'
            root=self.call('DOM.getDocument',{'depth':0},s)['root']['nodeId']
            if self.fixture_burst:self.tally['renderStep']='HEADING'
            node=self.call('DOM.querySelector',{'nodeId':root,'selector':'main#home-content h1#home-title'},s)['nodeId']
            if self.fixture_burst:self.tally['renderStep']='FONT_READ'
            from font_roles import verify_render
            glyphs=verify_render(self,root,node)
            if self.fixture_burst:self.tally['renderStep']='CUSTOM_GLYPHS'
            require(glyphs is True,"FONT")
            if self.fixture_burst:self.tally['renderStep']='OWNER'
            self.owner.prove(self.call,DOC)
            if self.fixture_burst:self.tally['renderStep']='DELIVERY'
            require(not self.waits and not self.active and not self.pending and 0<len(self.resources)==len(self.handles)-1==self.r['pauses']-1
                    ==self.tally['http']==self.tally['ack']==self.tally['finished']<=400 and not self.tally['denials'] and self.rum_ok(),'COMPLETION')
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

class CountedLocal(LocalMeasure,CountedMeasure):
    def collect(self):
        super(LocalMeasure,self).collect()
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
            self.tally['localStep']='EXISTING_PIXEL_READ'
            read=self.call('Runtime.evaluate',{'contextId':context,'returnByValue':True,'timeout':2000,
                'allowUnsafeEvalBlockedByCSP':False,'expression':pixel_expression(urls,self.fixture_burst)},self.session)
            verdict=pixel_verdict(read,len(urls))
            self.tally['pixelResult']=verdict
            require(verdict=='MATCH','LOCAL_RENDER')
            self.tally['localStep']='POST_PIXEL_FRAME'
            require(self.frame_read(DOC)==(self.frame_key,self.loader),'LOCAL_RENDER')
            self.tally['localStep']='POST_PIXEL_OWNER'
            self.owner.prove(self.call,DOC)
        self.progress()
        self.tally['localCounts']['rendered']=len(urls)
        self.artifacts['brokerDeliveries']=[dict(id=n,handle=r['handle'],ack=r.get('ack') is True,
            terminal=r.get('finished') is True,response=r.get('response') is True,reply=r['handle'] in self.broker_replies,
            disposed=r['handle'] in self.closed_dispatch,documentBodyDigest=r.get('documentBodyDigest')) for n,r in self.resources.items()]
        require(not self.pending and not self.waits and not self.active
                and self.rum_ok() and set(self.handle_ids)==self.broker_replies
                and self.closed_dispatch==self.broker_replies|{self.rum['h']}
                and self.handles==self.closed_dispatch and self.r['pauses']==len(self.resources)+1,'LOCAL_COMPLETION')
        self.artifacts['fontProof']=self.font_evidence
        self.artifacts['stylePauses']=[r['stylePause'] for r in self.resources.values() if 'stylePause' in r]
        self.artifacts['styleDocument']=base64.b64encode(self.first_html).decode() if self.artifacts['stylePauses'] else None
        self.artifacts['contentPauses']=[r['contentPause'] for r in self.resources.values() if 'contentPause' in r]
        self.artifacts['localEvidence']=[dict(id=n,url=v['url'],length=v['length'],rendered=True) for n,v in self.local.items()]
        self.artifacts['documentForLocal']=base64.b64encode(self.first_html).decode() if urls else None
        self.artifacts['rumWire']=dict(self.rumWire)
        self.artifacts['rumWire']['session']=self.session
        self.artifacts['rumWire']['issuer']=self.rum['issuer']

class CountedPercent(PercentFixture,CountedLocal):
    def collect(self):
        super(PercentFixture,self).collect()
        self.tally['localStep']='FULL_AUDIT'
        report=auditor('--audit',self.artifacts)
        obs=report['observations']
        require(report.get('fontRoles')=='FIXTURE_VERIFIED','FONT_ROLE')
        require(self.tally.get('sourceForm')=='QUOTED_HTML_REF' and obs['local_images']==1 and obs['observed_starts']==20 and obs['rum_refused']==1 and obs['broker_operations']==18
                and self.tally['localCounts']['rendered']==1,'LOCAL_COMPLETION')
        self.tally['joinedProof']=dict(local=1,network=18,starts=20,fixtureRGBA=True,actualLighthouse=report.get('version')=='13.6.0' and report.get('traceFrameMatched') is True)

class CountedRetirement:
    def retire(self):
        a = self.owner
        require(a.closing and a.granted and self.r["page_bound"] and not a.creating and
                not a.detached and not a.destroyed and set(self.direct) == a.created == set(a.rows)
                and a.rows.get(a.root) == "browser" and a.rows.get(a.page) == "page"
                and a.attached.get(a.page) == self.session == a.session and ident(self.default)
                and ident(a.context) and a.context != self.default, "CLOSE_STATE")
        for key, info in self.direct.items():
            kind = a.rows[key]
            require(a.inspect(info) == (key, kind) and info["attached"] is (kind != "tab")
                    and (key in a.attached) == (kind in ("page", "browser_ui")), "CLOSE_STATE")
        require(self.direct[a.page].get("url") == self.navigation and
                self.source is None and not self.pending and not self.probe_open
                and self.rum_ok(), "CLOSE_UNSETTLED")
        if self.role == "PROBE":
            require(self.r["renderer_sandbox"] and not self.handles and not self.issued, "CLOSE_UNSETTLED")
        else:
            require(self.role == "MEASURE" and self.r["source_closed"] and self.r["source_removed"]
                    and self.trace_phase == "SEALED" and self.r["finished"] == self.r["acks"]
                    == self.r["terminals"] == self.r["pauses"] - 1 and 1 <= self.r["pauses"] <= 400, "CLOSE_UNSETTLED")

        # Only the fixed root commands below can be sent after this line.
        a.granted = False
        self.phase("DISPOSE")
        reply = self.root_reply("Target.disposeBrowserContext", {"browserContextId": a.context})
        if reply != {}:
            self.fail("DISPOSE_REPLY")
        self.terminal["disposeAck"] = True
        self.phase("RETIRE")
        remaining = a.created - {a.root}
        while a.destroyed != remaining or a.detached != set(a.attached.values()):
            self.read_close_packet()

        self.phase("CONTEXTS")
        reply = self.root_reply("Target.getBrowserContexts", {})
        if reply != {"browserContextIds": [], "defaultBrowserContextId": self.default}:
            self.fail("CONTEXT_READBACK")
        self.terminal["contextsEmpty"] = True
        self.phase("INVENTORY")
        reply = self.root_reply("Target.getTargets", {"filter": ALL})
        rows = reply.get("targetInfos")
        if set(reply) != {"targetInfos"} or not isinstance(rows, list) or len(rows) > 1:
            self.fail("INVENTORY_READBACK")
        if rows and not self.is_root(rows[0]):
            self.fail("INVENTORY_READBACK")
        self.terminal["inventoryEmpty"] = True
        self.phase("ROOT_SELF")
        reply = self.root_reply("Target.getTargetInfo", {})
        if set(reply) != {"targetInfo"} or not self.is_root(reply["targetInfo"]):
            self.fail("ROOT_READBACK")
        self.terminal["rootSelf"] = True
        self.phase("WAIT_ACK")
        self.close_id = Wire.send(self, "Browser.close", {})
        while not self.terminal["ack"]:
            self.read_close_packet()
        return {}
