"""Root inventory is never filtered by the page selection. Identities stay in RAM."""
from protocol import Wire, SANDBOX, FIXTURE, RENDER
from runtime import Stop

ALL = [{}]
PAGE_ONLY = [{"type":"page"}, {"exclude":True}]
ROOT = [{"type":"browser","exclude":True},{"type":"tab","exclude":True},{}]
CHILD = [{"type":kind,"exclude":True} for kind in ("browser","tab","browser_ui","page")] + [{}]
KINDS = {"browser":"ROOT","browser_ui":"UI","tab":"TAB","page":"PAGE","worker":"WORKER",
         "service_worker":"WORKER","shared_worker":"WORKER","iframe":"FRAME"}

def ident(value):
    return isinstance(value,str) and 0 < len(value) <= 256

def capture(rules):
    return {"autoAttach":True,"waitForDebuggerOnStart":True,"flatten":True,"filter":rules}

class OwnedWire(Wire):
    def __init__(self, child, receipt):
        super().__init__(child,receipt)
        self.root = self.context = self.target = None
        self.active = {}
        self.attached = {}
        self.seen_ids = set()
        self.seen_sessions = set()
        self.target_contexts = {}
        self.retiring = set()
        self.events = 0
        self.role = "STARTUP"
        self.closing = False
        self.r["target_lifecycle"] = {"stage":"STARTUP","event":"NONE","kind":"UNKNOWN",
                                      "probe_bound":False,"fixture_bound":False,"ui_paused":0}

    def call(self,method,params=None,session=None):
        # Publish only the name of this fixed controller operation.
        op={"Browser.getVersion":"VERSION","Target.getTargetInfo":"ROOT_INFO",
            "Target.setDiscoverTargets":"DISCOVER","Target.setAutoAttach":"CAPTURE",
            "Target.getTargets":"INVENTORY","Target.createBrowserContext":"CONTEXT_CREATE",
            "Target.createTarget":"PAGE_CREATE","Page.getFrameTree":"FRAME",
            "Runtime.runIfWaitingForDebugger":"OWNED_RESUME","Fetch.enable":"FETCH_GUARD",
            "Network.enable":"NETWORK","Page.navigate":"NAVIGATE","Runtime.evaluate":"EVALUATE",
            "Target.disposeBrowserContext":"CONTEXT_REMOVE","Browser.close":"CLOSE"}
        self.r["target_lifecycle"].update(stage=self.role, operation=op.get(method,"UNKNOWN"))
        return super().call(method,params,session)

    def reject(self, why):
        raise Stop(why)

    def info(self, t):
        if not isinstance(t,dict) or not ident(t.get("targetId")):
            self.reject("TARGET_METADATA")
        key,kind = t["targetId"],KINDS.get(t.get("type"),"UNKNOWN")
        self.r["target_lifecycle"]["kind"] = kind
        if t.get("subtype") or kind in {"WORKER","FRAME","UNKNOWN"}:
            self.reject("TARGET_UNEXPECTED")
        if kind=="ROOT" and key!=self.root:
            self.reject("TARGET_ROOT")
        if key in self.target_contexts and self.target_contexts[key]!=t.get("browserContextId"):
            self.reject("TARGET_MUTATION")
        if self.active.get(key,kind)!=kind or (key in self.attached and self.attached[key][1]!=kind):
            self.reject("TARGET_MUTATION")
        if kind=="PAGE":
            allowed=("", "about:blank")
            if self.r["phase"]=="SANDBOX" and self.role=="PROBE": allowed+=("chrome://sandbox/",)
            if self.r["phase"]=="FIXTURE" and self.role=="FIXTURE": allowed+=(FIXTURE,)
            if t.get("url") not in allowed: self.reject("TARGET_FOREIGN")
        if kind in ("PAGE","TAB"):
            if not self.context or t.get("browserContextId")!=self.context:
                self.reject("TARGET_FOREIGN")
            if key not in self.active and (self.closing or kind in self.active.values()):
                self.reject("TARGET_EXTRA")
            if kind=="PAGE" and self.target and key!=self.target:
                self.reject("TARGET_EXTRA")
        return key,kind

    def event(self, method, p, session):
        if method in ("Inspector.detached","Inspector.targetCrashed","Fetch.authRequired",
                      "Network.webSocketCreated","Network.webTransportCreated"):
            self.reject("TARGET_UNEXPECTED")
        if not isinstance(method,str) or not method.startswith("Target."):
            return super().event(method,p,session)
        self.events+=1
        life=self.r["target_lifecycle"]
        life["stage"]=self.role
        life["kind"]="UNKNOWN"
        life["event"]={"Target.targetCreated":"CREATED","Target.targetInfoChanged":"CHANGED",
                       "Target.attachedToTarget":"ATTACHED","Target.detachedFromTarget":"DETACHED",
                       "Target.targetDestroyed":"DESTROYED","Target.targetCrashed":"CRASHED"}.get(method,"OTHER")
        if self.events>192: self.reject("TARGET_LIMIT")
        if session is not None: self.reject("TARGET_NESTED")
        if method in ("Target.targetCreated","Target.targetInfoChanged","Target.attachedToTarget"):
            key,kind=self.info(p.get("targetInfo"))
            if method=="Target.targetCreated":
                if self.closing or self.retiring: self.reject("TARGET_ORDER")
                if key in self.seen_ids or len(self.seen_ids)>=24: self.reject("TARGET_REUSE")
                self.seen_ids.add(key)
                self.active[key]=kind
                self.target_contexts[key]=p["targetInfo"].get("browserContextId")
                if kind=="PAGE": self.r["page_targets"]+=1
            elif method=="Target.targetInfoChanged":
                if key not in self.active: self.reject("TARGET_ORDER")
            else:
                if self.closing or self.retiring: self.reject("TARGET_ORDER")
                sid=p.get("sessionId")
                if key in self.seen_ids and key not in self.active: self.reject("TARGET_REUSE")
                if kind not in ("UI","PAGE") or not ident(sid) or sid in self.seen_sessions or key in self.attached:
                    self.reject("TARGET_ATTACHMENT")
                if p.get("waitingForDebugger") is not True: self.reject("TARGET_NOT_PAUSED")
                if kind=="PAGE" and p["targetInfo"].get("url") not in ("","about:blank"):
                    self.reject("TARGET_FOREIGN")
                if len(self.seen_sessions)>=24: self.reject("TARGET_LIMIT")
                self.seen_sessions.add(sid)
                self.attached[key]=(sid,kind)
                if kind=="UI": life["ui_paused"]+=1
            return
        if method=="Target.detachedFromTarget":
            rows=[k for k,v in self.attached.items() if v[0]==p.get("sessionId")]
            if len(rows)!=1 or p.get("targetId",rows[0])!=rows[0]: self.reject("TARGET_ATTACHMENT")
            key=rows[0]
            life["kind"]=self.attached[key][1]
            if not self.closing and key not in self.retiring: self.reject("TARGET_LOST")
            del self.attached[key]
            return
        if method=="Target.targetDestroyed":
            key=p.get("targetId")
            if key not in self.active: self.reject("TARGET_ORDER")
            life["kind"]=self.active[key]
            if not self.closing and key not in self.retiring: self.reject("TARGET_LOST")
            del self.active[key]
            return
        self.reject("TARGET_UNEXPECTED")

    def check_inventory(self):
        rows=self.call("Target.getTargets",{"filter":ALL}).get("targetInfos")
        self.r["target_lifecycle"].update(stage=self.role,event="ALL_INVENTORY",kind="UNKNOWN")
        if not isinstance(rows,list) or len(rows)>24: self.reject("TARGET_LIMIT")
        snapshot=dict(self.info(t) for t in rows)
        self.r["target_lifecycle"]["kind"]="UNKNOWN"
        if len(snapshot)!=len(rows) or snapshot!=self.active: self.reject("TARGET_INVENTORY")
        required={k for k,v in snapshot.items() if v in ("UI","PAGE")}
        if required!=set(self.attached) or any(self.attached[k][1]!=snapshot[k] for k in required):
            self.reject("TARGET_UNPROVEN")

    def select(self,role):
        self.role=role
        self.r["target_lifecycle"]["stage"]=role
        context=self.call("Target.createBrowserContext",{"disposeOnDetach":True}).get("browserContextId")
        if not ident(context) or context in self.contexts: self.reject("TARGET_FOREIGN")
        self.contexts.add(context)
        self.context=context
        target=self.call("Target.createTarget",{"url":"about:blank","browserContextId":context}).get("targetId")
        if not ident(target): self.reject("TARGET_METADATA")
        self.target=target
        self.check_inventory()
        pages=self.call("Target.getTargets",{"filter":PAGE_ONLY}).get("targetInfos")
        self.r["target_lifecycle"].update(stage=self.role,event="PAGE_SELECTION",kind="UNKNOWN")
        if not isinstance(pages,list) or len(pages)!=1 or self.info(pages[0])!=(target,"PAGE"):
            self.reject("TARGET_SELECTION")
        if target not in self.attached or self.attached[target][1]!="PAGE": self.reject("TARGET_UNPROVEN")
        sid=self.attached[target][0]
        self.session=sid
        self.call("Target.setAutoAttach",capture(CHILD),sid)
        self.call("Network.enable",session=sid)
        self.call("Fetch.enable",{"patterns":[{"urlPattern":s+"://*","requestStage":"Request"}
                                               for s in ("http","https")]},sid)
        tree=self.call("Page.getFrameTree",session=sid).get("frameTree",{})
        frame=tree.get("frame",{})
        if (frame.get("url")!="about:blank" or not ident(frame.get("id")) or
            tree.get("childFrames") or frame.get("parentId")): self.reject("TARGET_FRAME")
        self.check_inventory()
        self.call("Runtime.runIfWaitingForDebugger",session=sid)
        self.r["target_lifecycle"]["probe_bound" if role=="PROBE" else "fixture_bound"]=True
        return frame["id"]

    def retire(self):
        self.check_inventory()
        self.retiring={k for k,v in self.active.items() if self.target_contexts.get(k)==self.context and
                       (v in ("PAGE","TAB") or (v=="UI" and k in self.attached))}
        # Context disposal can also destroy a UI wrapper. It never resumes any UI.
        self.call("Target.disposeBrowserContext",{"browserContextId":self.context})
        self.check_inventory()
        if self.target in self.active or self.target in self.attached or "TAB" in self.active.values():
            self.reject("TARGET_LOST")
        self.context=self.target=self.session=None
        self.retiring.clear()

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
        self.role="CLOSE"
        self.closing=True
        self.call("Browser.close")
        if not self.ended() or self.r["page_targets"]!=2: raise Stop("FINAL_COVERAGE")
