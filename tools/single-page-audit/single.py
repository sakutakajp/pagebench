"""A fresh service owns one navigation. Only this process can issue DevTools commands."""
import base64
import datetime
import json
import select
import shutil
import subprocess
import time
from pathlib import Path

from authority import Authority, require
from dispatcher import DOC, ASSETS, OBSERVE, Sidecar
from owned import ALL, ROOT, CHILD, capture, ident
from protocol import Wire, SANDBOX
from runtime import Stop

def auditor(mode, data=None):
    node=shutil.which("node")
    require(node is not None, "AUDITOR")
    payload=json.dumps(data,separators=(",",":")).encode() if data is not None else None
    require(payload is None or len(payload)<=40*1024*1024, "TRACE_LIMIT")
    p=subprocess.run([node,str(Path(__file__).with_name("audit.mjs")),mode],input=payload,
                     stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=45,close_fds=True,
                     cwd="/",env={"PATH":"/usr/bin:/bin","LANG":"C"})
    require(0<len(p.stdout)<8192,"AUDITOR")
    answer=json.loads(p.stdout)
    if p.returncode!=0:
        label=answer.get("status")
        raise Stop(label if label in ("AUDIT_INPUT","TRACE_BIND","LH_TRACE","LH_FRAME","NETWORK_UA","LH_ENGINE","LH_REPORT","LH_METRIC") else "AUDITOR")
    return answer

class Single(Wire):
    expected_product = "Chrome/158.0.8127.36"
    role=None
    def __init__(self,child,receipt,known):
        super().__init__(child,receipt)
        self.owner=Authority()
        self.source=None
        self.pending={}
        self.source_ns=self.ack_ns=self.delivered_bytes=0
        self.handles=set()
        self.issued=set()
        self.log=[]
        self.log_bytes=0
        self.load=False
        self.trace_phase="OFF"
        self.stream=None
        self.frame_key=self.initial_loader=self.loader=None
        self.navigation=None
        self.r.update(role=self.role,stage="BOUNDARY",reads=0,marked=0,acks=0,terminals=0,peak=0,
                      pauses=0,source_closed=False,source_removed=False,custom_font=False,trace_closed=False,
                      page_bound=False,fixture_report=None,clean_protocol=False)

    def send(self,method,params,session=None):
        if session is None:
            require(method in ("Browser.getVersion","Browser.close","Target.getTargetInfo","Target.getTargets",
                    "Target.getBrowserContexts","Target.setAutoAttach","Target.setDiscoverTargets",
                    "Target.createBrowserContext","Target.createTarget"),"COMMAND_OWNER")
        elif method=="Target.getTargetInfo":
            require(params=={} and session in self.owner.attached.values(),"COMMAND_OWNER")
        else:
            require(session==self.session and self.owner.granted and not self.owner.closing,"COMMAND_OWNER")
            require(method in ("Page.enable","Page.setLifecycleEventsEnabled","Network.enable","Fetch.enable",
                    "Page.getFrameTree","Runtime.runIfWaitingForDebugger","Runtime.evaluate","Page.navigate",
                    "Network.setUserAgentOverride","Emulation.setDeviceMetricsOverride","Emulation.setTouchEmulationEnabled",
                    "Tracing.start","Tracing.end","IO.read","IO.close","DOM.enable","CSS.enable","DOM.getDocument",
                    "DOM.querySelector","CSS.getPlatformFontsForNode","Fetch.fulfillRequest","Fetch.failRequest"),"COMMAND_OWNER")
            if method=="Page.navigate":
                require(params=={"url":"chrome://sandbox/" if self.role=="PROBE" else DOC},"NAVIGATION")
        return super().send(method,params,session)

    def pump(self,expected=None,owner=None):
        packet=json.loads(self.frame(b"\0",1048576))
        if "id" not in packet:
            self.event(packet["method"],packet.get("params",{}),packet.get("sessionId"))
        elif packet["id"] in self.pending:
            require(self.source and packet.get("sessionId")==self.session and
                    packet.get("result")=={} and "error" not in packet,"FULFILL_ACK")
            handle,submitted=self.pending.pop(packet["id"])
            self.ack_ns+=time.monotonic_ns()-submitted
            self.source.rpc("ACK",handle)
        else:
            require(expected is not None and packet["id"]==expected and packet.get("sessionId")==owner
                    and "result" in packet and "error" not in packet,"CDP_COMMAND")
            return packet["result"]
        return None

    def call(self,method,params=None,session=None):
        expected=self.send(method,params or {},session)
        while True:
            result=self.pump(expected,session)
            if result is not None:return result

    def event(self,m,p,s):
        if (s and s==self.session and self.navigation==DOC and self.trace_phase in ("ACTIVE","ENDING")
                and m.startswith(("Page.","Network.","Target.","Runtime."))):
            self.log_bytes+=len(json.dumps(p))
            require(len(self.log)<16000 and self.log_bytes<=4*1024*1024,"LOG_LIMIT")
            self.log.append({"method":m,"params":p})
        if m.startswith("Target."):
            self.owner.event(m,p,s)
            return
        if m.startswith(("Network.","Fetch.")):
            try:self.network_event(m,p,s)
            except (Stop,KeyError,TypeError,ValueError,OSError):
                u=p.get("request",{}).get("url",p.get("response",{}).get("url"))
                bucket="fixed" if isinstance(u,str) and u in ASSETS else "redacted" if u else "missing"
                self.r["paths"][bucket]+=1
                if m=="Fetch.requestPaused" and s==self.session and self.owner.granted and ident(p.get("requestId")) and p["requestId"] not in self.handles:
                    self.send("Fetch.failRequest",{"requestId":p["requestId"],"errorReason":"BlockedByClient"},s)
                    self.r["cdp_denied"]+=1
                raise
            return
        if (m=="Inspector.detached" and self.owner.closing and s==self.session and
                p.get("reason")=="target_closed"):
            return
        require(s==self.session and self.owner.granted and not self.owner.closing,"FOREIGN_EVENT")
        if m=="Page.frameStartedNavigating":
            require(self.navigation and p.get("frameId")==self.frame_key and p.get("url")==self.navigation
                    and self.loader is None and ident(p.get("loaderId")) and p["loaderId"]!=self.initial_loader,"NAVIGATION")
            self.loader=p["loaderId"]
        elif m=="Page.frameNavigated":
            f=p["frame"]
            require(f.get("id")==self.frame_key and "parentId" not in f and f.get("url") in self.owner.urls
                    and f.get("loaderId") in (self.initial_loader,self.loader),"FRAME")
            if self.loader and f.get("loaderId")==self.loader:
                require(f.get("url")==self.navigation,"FRAME")
                self.owner.urls={self.navigation}
        elif m=="Page.lifecycleEvent" and p.get("name")=="load" and self.loader:
            require(p.get("frameId")==self.frame_key and p.get("loaderId")==self.loader,"FRAME")
            self.load=True
        elif m=="Tracing.tracingComplete":
            require(self.trace_phase=="ENDING" and self.stream is None and p.get("dataLossOccurred") is False
                    and ident(p.get("stream")),"TRACE_STREAM")
            self.stream=p["stream"]
        elif m.startswith(("Inspector.","Tracing.","Page.frameAttached","Page.frameDetached","Page.navigatedWithinDocument")):
            raise Stop("FOREIGN_EVENT")

    def network_event(self,m,p,s):
        if m=="Fetch.requestPaused":
            self.r["pauses"]+=1
            require(self.r["pauses"]<=400,"PAUSE_BIND")
        require(s==self.session and self.owner.granted and not self.owner.closing,"NETWORK_OWNER")
        if self.role=="PROBE":
            # Internal chrome://sandbox may emit WebUI resources. No such event can read a source.
            u=p.get("request",{}).get("url",p.get("response",{}).get("url"))
            require(not m.startswith(("Fetch.","Network.webSocket","Network.webTransport")) and
                    (u is None or isinstance(u,str) and u.startswith("chrome://")),"PROBE_NETWORK")
            return
        require(self.source is not None and self.navigation==DOC,"PREGRANT")
        if m=="Network.requestWillBeSent":
            key=p["request"]["url"]
            require(key in ASSETS and p.get("frameId")==self.frame_key and self.loader and p.get("loaderId")==self.loader
                    and ident(p.get("requestId")) and p["requestId"] not in self.issued,"NETWORK_BIND")
            self.issued.add(p["requestId"])
            self.source.rpc("START",p)
        elif m=="Fetch.requestPaused":
            handle=p.get("requestId")
            require(self.r["pauses"]<=400 and p.get("networkId") in self.issued and p.get("frameId")==self.frame_key
                    and ident(handle) and handle not in self.handles,"PAUSE_BIND")
            started=time.monotonic_ns()
            params=self.source.rpc("PAUSE",p).get("params")
            self.source_ns+=time.monotonic_ns()-started
            require(isinstance(params,dict) and params.get("requestId")==handle and params.get("responseCode")==200,"BROKER_POLICY")
            self.handles.add(handle)
            self.delivered_bytes+=len(base64.b64decode(params["body"],validate=True))
            submitted=time.monotonic_ns()
            self.pending[self.send("Fetch.fulfillRequest",params,s)]=(handle,submitted)
        elif m in ("Network.responseReceived","Network.loadingFinished","Network.loadingFailed"):
            require(p.get("requestId") in self.issued,"TERMINAL")
            self.source.rpc(m,p)
        elif m.startswith(("Fetch.","Network.webSocket","Network.webTransport","Network.direct","Network.requestServedFromCache")):
            raise Stop("NETWORK_POLICY")

    def evaluate(self,expression):
        r=self.call("Runtime.evaluate",{"expression":expression,"returnByValue":True},self.session)
        require("exceptionDetails" not in r,"EVALUATION")
        return r["result"].get("value")

    def frame_read(self,url):
        t=self.call("Page.getFrameTree",session=self.session)["frameTree"]
        f=t["frame"]
        require(not t.get("childFrames") and not f.get("parentId") and f.get("url")==url
                and ident(f.get("id")) and ident(f.get("loaderId")),"FRAME")
        return f["id"],f["loaderId"]

    def bind(self):
        a=self.owner
        v=self.call("Browser.getVersion")
        require(v.get("product")==self.expected_product and v.get("protocolVersion")=="1.3","VERSION")
        self.r["chrome"]=v["product"];self.host_ua=v["userAgent"]
        root=self.call("Target.getTargetInfo")["targetInfo"]
        require(root.get("type")=="browser" and ident(root.get("targetId")),"ROOT")
        a.root=root["targetId"]
        self.call("Target.setAutoAttach",capture(ROOT))
        self.call("Target.setDiscoverTargets",{"discover":True,"filter":ALL})
        getctx=lambda:self.call("Target.getBrowserContexts")
        before=getctx()
        require(before.get("browserContextIds")==[] and ident(before.get("defaultBrowserContextId")),"CONTEXT")
        a.context=self.call("Target.createBrowserContext",{"disposeOnDetach":True})["browserContextId"]
        after=getctx()
        require(ident(a.context) and after.get("browserContextIds")==[a.context] and
                before["defaultBrowserContextId"]==after.get("defaultBrowserContextId")!=a.context,"CONTEXT")
        a.creating=True
        a.page=self.call("Target.createTarget",{"url":"about:blank","browserContextId":a.context,"forTab":False})["targetId"]
        a.prove(self.call,"about:blank")
        a.creating=False
        self.session=a.session
        # Allow only fixed setup commands until the independent frame + loader are proven.
        for method,params in [("Target.setAutoAttach",capture(CHILD)),("Page.getFrameTree",{})]:
            cmd=Wire.send(self,method,params,self.session)
            while (res:=self.pump(cmd,self.session)) is None:pass
            if method=="Page.getFrameTree":
                t=res["frameTree"];f=t["frame"]
                require(f.get("url")=="about:blank" and not f.get("parentId") and not t.get("childFrames")
                        and ident(f.get("id")) and ident(f.get("loaderId")),"FRAME")
                self.frame_key,self.initial_loader=f["id"],f["loaderId"]
        a.prove(self.call,"about:blank")
        a.granted=True
        self.call("Page.enable",session=self.session)
        self.call("Page.setLifecycleEventsEnabled",{"enabled":True},self.session)
        self.call("Network.enable",session=self.session)
        self.call("Fetch.enable",{"patterns":[{"urlPattern":x+"://*","requestStage":"Request"} for x in ("https","http")]},self.session)
        require(self.frame_read("about:blank")== (self.frame_key,self.initial_loader),"FRAME")
        self.call("Runtime.runIfWaitingForDebugger",session=self.session)
        require(self.evaluate("document.visibilityState")=="visible","PAGE")
        self.r["page_bound"]=True;self.r["page_targets"]=1

    def navigate(self,url):
        self.navigation=url
        self.owner.urls.add(url)
        r=self.call("Page.navigate",{"url":url},self.session)
        require("errorText" not in r and r.get("frameId")==self.frame_key and ident(r.get("loaderId")),"NAVIGATION")
        # The command ACK can precede the independent frameStartedNavigating event.
        while self.loader is None:self.pump()
        require(r["loaderId"]==self.loader,"NAVIGATION")

    def collect(self):
        profile=auditor("--profile")
        s=self.session
        self.host_dpr=self.evaluate("devicePixelRatio")
        methods=["Network.setUserAgentOverride","Emulation.setDeviceMetricsOverride","Emulation.setTouchEmulationEnabled"]
        require([op["method"] for op in profile["plans"]]==methods,"MOBILE_PROFILE")
        for op in profile["plans"]:
            self.call(op["method"],op["params"],s)
        require(self.evaluate("[devicePixelRatio,screen.width,screen.height,navigator.userAgent,navigator.maxTouchPoints>0]")==
                [profile["dpr"],profile["width"],profile["height"],profile["ua"],True],"MOBILE_PROFILE")
        self.source=Sidecar(s,self.frame_key)
        try:
            self.r["stage"]="TRACE"
            self.call("Tracing.start",{"categories":",".join(profile["categories"]),"transferMode":"ReturnAsStream",
                                      "options":"sampling-frequency=10000"},s)
            self.trace_phase="ACTIVE"
            stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
            self.r["stage"]="NAVIGATION"
            self.navigate(DOC)
            while True:
                proof=self.source.rpc("SUMMARY")
                if self.load and proof.get("passed") is True and not self.pending:break
                self.pump()
            # Fixed observation window following successful load and the last of five terminals.
            # Service incoming traffic without page-side polling or forced font loads.
            end=time.monotonic()+2
            while time.monotonic()<end:
                if b"\0" in self.buf or select.select([self.child.stdout],[],[],max(0,end-time.monotonic()))[0]:
                    self.pump()
            self.trace_phase="ENDING"
            self.call("Tracing.end",session=s)
            while self.stream is None:self.pump()
            buf=bytearray()
            for _ in range(480):
                part=self.call("IO.read",{"handle":self.stream,"size":131072},s)
                chunk=part["data"]
                buf.extend(base64.b64decode(chunk,validate=True) if part.get("base64Encoded") else chunk.encode())
                require(len(buf)<=30*1024*1024 and (chunk or part.get("eof") is True),"TRACE_LIMIT")
                if part.get("eof") is True:break
            else:raise Stop("TRACE_LIMIT")
            self.call("IO.close",{"handle":self.stream},s)
            self.trace_phase="SEALED"
            self.r.update(trace_closed=True,trace_bytes=len(buf))
            self.r["stage"]="RENDER"
            require(self.frame_read(DOC)==(self.frame_key,self.loader) and self.evaluate(OBSERVE) is True,"RENDER")
            self.call("DOM.enable",session=s);self.call("CSS.enable",session=s)
            root=self.call("DOM.getDocument",{"depth":0},s)["root"]["nodeId"]
            node=self.call("DOM.querySelector",{"nodeId":root,"selector":"p.a"},s)["nodeId"]
            fonts=self.call("CSS.getPlatformFontsForNode",{"nodeId":node},s)["fonts"]
            require(any(f.get("isCustomFont") is True and f.get("glyphCount",0)>0 for f in fonts),"FONT")
            self.r.update(rendered=True,custom_font=True)
            self.owner.prove(self.call,DOC)
            proof=self.source.rpc("SUMMARY")
            require(proof["passed"] and len(self.handles)==len(self.issued)==self.r["pauses"]==5 and
                    proof["reads"]==proof["finished"]==proof["acks"]==proof["terminals"]==5 and
                    proof["marked"]==1 and 1<=proof["peak"]<=6 and not self.pending,"COMPLETION")
            self.r.update({k:proof[k] for k in ("reads","finished","acks","terminals","marked","peak")})
            self.r.update(source_rpc_us=self.source_ns//1000,fulfill_ack_us=self.ack_ns//1000,
                          delivered_body_bytes=self.delivered_bytes)
            self.artifacts=dict(trace=json.loads(buf),log=self.log,frame=self.frame_key,loader=self.loader,
                                fetchTime=stamp,hostUA=self.host_ua,hostDPR=self.host_dpr)
        finally:
            self.r["source_closed"]=self.source.close(True)
            self.r["source_removed"]=self.source.physical
            self.source=None
        require(self.r["source_closed"] and self.r["source_removed"],"BROKER_CLEANUP")

    def exercise(self):
        self.r["stage"]="BIND"
        self.bind()
        if self.role=="PROBE":
            self.r["stage"]="SANDBOX"
            self.navigate("chrome://sandbox/")
            self.until(SANDBOX)
            require(self.frame_read("chrome://sandbox/")== (self.frame_key,self.loader),"FRAME")
            self.owner.prove(self.call,"chrome://sandbox/")
            self.r["renderer_sandbox"]=True
        else:
            require(self.role=="MEASURE","ROLE")
            self.collect()
        self.owner.closing=True
        self.call("Browser.close")
        self.r["clean_protocol"]=True

    def ended(self):
        return self.r["clean_protocol"] and not self.pending and not any(self.r["paths"].values())

class Probe(Single):
    role="PROBE"
class Measure(Single):
    role="MEASURE"
