"""Only reader/writer of the Chrome pipe. The sidecar accepts no browser connections."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import tempfile
from inventory import InventoryWire
from owned import ident,capture,ROOT,ALL
from protocol import Wire, SANDBOX, FIXTURE, RENDER
from runtime import Stop

BASE="http://127.0.0.1:47500"
DOC=BASE+"/fixture"
ASSETS={DOC,BASE+"/fixture.css",BASE+"/fixture.js",BASE+"/font-a.ttf",BASE+"/closed-prefetch.txt"}
OBSERVE="""(()=>{const p=document.querySelector('p.a'),f=[...document.fonts].filter(f=>f.family==='FixtureA');
return location.href==='http://127.0.0.1:47500/fixture'&&document.querySelector('main')?.dataset.ready==='yes'&&
!!p&&p.checkVisibility()&&p.getBoundingClientRect().height>0&&getComputedStyle(p).color==='rgb(23, 45, 67)'&&
p.textContent==='Font comparison ABC 123'&&f.length===1&&f[0].status==='loaded'})()"""

class Sidecar:
    def __init__(self,sid,frame):
        node=shutil.which("node")
        if not node: raise Stop("BROKER_SETUP")
        self.temp=Path(tempfile.mkdtemp(prefix="pb-five-sidecar-"))
        try:self.p=subprocess.Popen([os.path.realpath(node),str(Path(__file__).with_name("sidecar.mjs"))],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,close_fds=True,
                cwd="/",env={"PATH":"/usr/bin:/bin","LANG":"C","TMPDIR":str(self.temp)})
        except BaseException:
            self.temp.rmdir();raise
        self.io=Wire(self.p,{})
        self.sid=sid
        try:self.rpc("BIND",f=frame)
        except BaseException:
            self.close(False);raise

    def read(self):
        self.io.deadline=time.monotonic()+4
        try:return json.loads(self.io.frame(b"\0",1048576))
        except (ValueError,Stop,OSError):raise Stop("BROKER_IO") from None
    def rpc(self,op,p=None,**extra):
        data=json.dumps(dict(op=op,s=self.sid,p=p,**extra),separators=(",",":")).encode()
        if len(data)>1048576:raise Stop("BROKER_IO")
        self.p.stdin.write(data+b"\n");self.p.stdin.flush()
        result=self.read()
        if not isinstance(result,dict) or "fault" in result:raise Stop("BROKER_POLICY")
        return result
    def close(self,orderly):
        ok=False
        try:
            if orderly:ok=self.rpc("CLOSE")=={"closed":True}
        except (OSError,Stop):pass
        finally:
            try:self.p.stdin.close()
            except BrokenPipeError:pass
            try:rc=self.p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.p.kill();self.p.wait();rc=-1
            self.p.stdout.close()
        self.physical=not any(self.temp.iterdir()) and self.p.poll() is not None
        shutil.rmtree(self.temp)
        self.physical=self.physical and not self.temp.exists()
        return ok and rc==0 and self.physical

class FiveWire(InventoryWire):
    def __init__(self,child,receipt,known):
        super().__init__(child,receipt,known)
        self.document_loader=None;self.closed_sid=None;self.source=None;self.pending={};self.handles=set();self.issued=set();self.submitted=set()
        self.r["five"]={"render":False,"platform_font":False,"complete":False,"source_closed":False,"source_removed":False,"dispositions":0,
                        "pauses":0,"refused":0,"denied":{"fixed":0,"redacted":0,"missing":0}}
    def info(self,t):
        # During BROKER the only additional page URL is our exact fixed document.
        if self.role=="BROKER" and self.r["phase"]=="BROKER" and self.source is not None and isinstance(t,dict) and t.get("type")=="page" and t.get("url")==DOC:
            if t.get("targetId")!=self.target or t.get("browserContextId")!=self.context:raise Stop("TARGET_FOREIGN")
            t={**t,"url":"about:blank"}
        return super().info(t)

    def call(self,method,params=None,session=None):
        if self.source is None:return super().call(method,params,session)
        expected=self.send(method,params or {},session)
        while True:
            pkt=json.loads(self.frame(b"\0",1048576))
            n=pkt.get("id")
            if n is None:self.event(pkt.get("method"),pkt.get("params",{}),pkt.get("sessionId"));continue
            if n in self.pending:
                handle=self.pending.pop(n)
                if pkt.get("sessionId")!=self.session or pkt.get("result")!={} or "error" in pkt:raise Stop("BROKER_ACK")
                self.source.rpc("ACK",handle);continue
            if n!=expected or pkt.get("sessionId")!=session or "error" in pkt:raise Stop("CDP_BINDING")
            return pkt["result"]

    def event(self,method,p,sid):
        if self.closed_sid and sid==self.closed_sid and isinstance(method,str) and method.startswith(("Network.","Fetch.")):
            raise Stop("BROKER_AFTER_RETIRE")
        if self.source is None or not (method=="Fetch.requestPaused" or isinstance(method,str) and method.startswith("Network.")):
            return super().event(method,p,sid)
        req=p.get("request",{});url=req.get("url")
        ok_owner=self.role=="BROKER" and sid==self.session and sid not in self.workers
        if method=="Fetch.requestPaused":
            r=self.r["five"];r["pauses"]+=1;handle=p.get("requestId")
            try:
                if (not ok_owner or not ident(handle) or handle in self.handles or url not in ASSETS or
                    p.get("frameId")!=self.bframe or req.get("method")!="GET" or r["pauses"]+self.r["cdp_denied"]>400):
                    raise Stop("BROKER_REQUEST")
                self.handles.add(handle)
                params=self.source.rpc("PAUSE",p).get("params")
                if not isinstance(params,dict) or params.get("requestId")!=handle or params.get("responseCode")!=200:
                    raise Stop("BROKER_POLICY")
                self.submitted.add(handle)
                self.pending[self.send("Fetch.fulfillRequest",params,sid)]=handle
            except (Stop,OSError):
                self.record_refusal(url)
                if ident(handle) and handle not in self.submitted:
                    self.send("Fetch.failRequest",{"requestId":handle,"errorReason":"BlockedByClient"},sid)
                    r["dispositions"]+=1
                raise
        elif method=="Network.requestWillBeSent":
            if not ok_owner or url not in ASSETS or p.get("frameId")!=self.bframe or not ident(p.get("requestId")):
                self.record_refusal(url);raise Stop("BROKER_NETWORK")
            if url==DOC:
                if self.document_loader is not None or not ident(p.get("loaderId")):
                    self.record_refusal(url);raise Stop("BROKER_FRAME")
                self.document_loader=p["loaderId"]
            self.issued.add(p["requestId"])
            try:self.source.rpc("START",p)
            except Stop:
                self.record_refusal(url);raise
        elif method in ("Network.responseReceived","Network.loadingFinished","Network.loadingFailed"):
            if not ok_owner or p.get("requestId") not in self.issued:raise Stop("BROKER_NETWORK")
            self.source.rpc(method,p)
        elif not ok_owner or method in ("Network.webSocketCreated","Network.webTransportCreated"):
            raise Stop("BROKER_NETWORK")

    def record_refusal(self,url):
        r=self.r["five"];r["refused"]+=1
        key="fixed" if isinstance(url,str) and url in ASSETS else "redacted" if url else "missing"
        r["denied"][key]+=1

    def five_assets(self):
        self.bframe=self.select("BROKER");self.r["phase"]="BROKER"
        self.source=Sidecar(self.session,self.bframe)
        try:
            nav=self.call("Page.navigate",{"url":DOC},self.session)
            if "errorText" in nav or nav.get("frameId")!=self.bframe or not ident(nav.get("loaderId")):raise Stop("BROKER_FRAME")
            for _ in range(50):
                result=self.call("Runtime.evaluate",{"expression":OBSERVE,"returnByValue":True},self.session)
                proof=self.source.rpc("SUMMARY")
                if result.get("result",{}).get("value") is True and not result.get("exceptionDetails") and proof.get("passed") is True:break
                time.sleep(.08)
            else:raise Stop("BROKER_INCOMPLETE")
            self.r["five"]["render"]=True
            self.call("DOM.enable",session=self.session);self.call("CSS.enable",session=self.session)
            root=self.call("DOM.getDocument",{"depth":0},self.session)["root"]["nodeId"]
            node=self.call("DOM.querySelector",{"nodeId":root,"selector":"p.a"},self.session)["nodeId"]
            fonts=self.call("CSS.getPlatformFontsForNode",{"nodeId":node},self.session)["fonts"]
            if not any(f.get("isCustomFont") is True and f.get("glyphCount",0)>0 for f in fonts):raise Stop("BROKER_FONT")
            tree=self.call("Page.getFrameTree",session=self.session)["frameTree"];fr=tree["frame"]
            if fr.get("url")!=DOC or fr.get("id")!=self.bframe or fr.get("loaderId")!=nav["loaderId"] or tree.get("childFrames") or fr.get("parentId"):raise Stop("BROKER_FRAME")
            self.check_inventory()
            if self.document_loader!=nav["loaderId"]:raise Stop("BROKER_FRAME")
            if self.pending or self.r["five"]["pauses"]!=5:raise Stop("BROKER_INCOMPLETE")
            self.r["five"].update(platform_font=True,complete=True,**{k:proof[k] for k in ("reads","finished","marked","acks","terminals","peak")})
            self.closed_sid=self.session
            self.retire()
        finally:
            self.r["five"]["source_closed"]=self.source.close(True)
            self.r["five"]["source_removed"]=self.source.physical
            self.source=None
        if not self.r["five"]["source_closed"]:raise Stop("BROKER_CLEANUP")

    def exercise(self):
        self.contexts=set()
        if self.call("Browser.getVersion").get("product")!="Chrome/158.0.8127.36": raise Stop("VERSION")
        self.r["chrome"]="Chrome/158.0.8127.36"
        root=self.call("Target.getTargetInfo").get("targetInfo",{})
        if root.get("type")!="browser" or not ident(root.get("targetId")): self.reject("TARGET_ROOT")
        self.root=root["targetId"]
        self.call("Target.setAutoAttach",capture(ROOT))
        self.call("Target.setDiscoverTargets",{"discover":True,"filter":ALL})
        self.check_inventory()
        probe_frame=self.select("PROBE")
        self.r["phase"]="SANDBOX"
        nav=self.call("Page.navigate",{"url":"chrome://sandbox/"},self.session)
        if "errorText" in nav or nav.get("frameId")!=probe_frame or not ident(nav.get("loaderId")):
            self.reject("TARGET_FRAME")
        self.until(SANDBOX)
        self.r["renderer_sandbox"]=True
        self.retire()
        fixture_frame=self.select("FIXTURE")
        self.r["phase"]="FIXTURE"
        nav=self.call("Page.navigate",{"url":FIXTURE},self.session)
        self.frame_id,self.loader_id=nav.get("frameId"),nav.get("loaderId")
        if "errorText" in nav or self.frame_id!=fixture_frame or not ident(self.loader_id):
            self.reject("TARGET_FRAME")
        self.until(RENDER,terminal=True)
        self.r["rendered"]=True
        self.r["terminal_verified"]=True
        self.check_inventory()
        self.retire()
        self.five_assets()
        self.role="CLOSE"
        self.closing=True
        self.call("Browser.close")
        if not self.ended() or self.r["page_targets"]!=3 or not self.r["five"]["complete"]: raise Stop("FINAL_COVERAGE")
