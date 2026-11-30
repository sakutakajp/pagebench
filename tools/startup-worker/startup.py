"""Closed startup compartment. Nothing in this module can read an upstream."""
import json
import time
from owned import ALL, ROOT, OwnedWire, ident
from runtime import Stop

TYPES = {"worker":"DEDICATED","service_worker":"SERVICE","shared_worker":"SHARED"}
CHANGES = {"Target.targetCreated":"CREATED","Target.targetInfoChanged":"CHANGED",
           "Target.attachedToTarget":"ATTACHED","Target.detachedFromTarget":"DETACHED",
           "Target.targetDestroyed":"DESTROYED"}
RELATIONS = ("parentId","parentFrameId","openerId","openerFrameId")

class StartupWire(OwnedWire):
    def __init__(self, child, receipt):
        super().__init__(child,receipt)
        self.startup_open=False
        self.default_id=None
        self.worker=None
        self.worker_session=None
        self.worker_type=None
        self.worker_context=None
        self.wr=receipt["startup_worker"]={
            "type":"NONE","wait":"UNOBSERVED","context":"UNKNOWN","discovery":False,
            "attachment":False,"disposition":"NONE","close_ack":False,"detached":False,
            "destroyed":False,"absent":False,"commands_to_worker":0}

    def send(self,method,params,session=None):
        if self.worker_session is not None and session==self.worker_session:
            if method!="Fetch.failRequest": raise Stop("WORKER_COMMAND")
            self.wr["commands_to_worker"]+=1
        if method in ("Target.getBrowserContexts","Target.closeTarget"):
            self.r["target_lifecycle"]["operation"]=("CONTEXT_INVENTORY" if method.endswith("Contexts") else "WORKER_CLOSE")
        return super().send(method,params,session)

    def call(self,method,params=None,session=None):
        if method=="Target.setAutoAttach" and session is None and params.get("filter")==ROOT:
            inventory=super().call("Target.getBrowserContexts")
            if inventory.get("browserContextIds")!=[]: raise Stop("WORKER_CONTEXT")
            self.default_id=inventory.get("defaultBrowserContextId")
            if "defaultBrowserContextId" in inventory and not ident(self.default_id): raise Stop("WORKER_CONTEXT")
            self.startup_open=True
        result=super().call(method,params,session)
        if method=="Target.createBrowserContext" and self.default_id is not None and result.get("browserContextId")==self.default_id:
            raise Stop("WORKER_CONTEXT")
        return result

    def worker_info(self,t):
        key=t.get("targetId")
        kind=TYPES.get(t.get("type"))
        ctx=t.get("browserContextId")
        self.r["target_lifecycle"]["kind"]="WORKER"
        if self.worker is None:
            self.wr["type"]=kind or "UNKNOWN"
            if not self.startup_open or self.role!="STARTUP" or self.context or self.target or self.closing:
                raise Stop("WORKER_LATE")
            if kind not in ("SERVICE","SHARED"): raise Stop("WORKER_KIND")
            if not ident(key) or key==self.root or key in self.active or key in self.seen_ids:
                raise Stop("WORKER_IDENTITY")
            self.worker,self.worker_type,self.worker_context=key,kind,ctx
        if (key!=self.worker or kind!=self.worker_type or self.wr["absent"]
                or ctx!=self.worker_context or any(k in t for k in RELATIONS)
                or t.get("subtype") or t.get("canAccessOpener",False) is not False):
            raise Stop("WORKER_IDENTITY")
        if ctx is not None and (not ident(ctx) or self.default_id is not None and ctx!=self.default_id):
            raise Stop("WORKER_CONTEXT")
        if ctx is not None and (ctx==self.context or ctx in self.contexts):
            raise Stop("WORKER_CONTEXT")
        self.wr["context"]="DEFAULT" if ident(ctx) and ctx==self.default_id else "UNPROVEN"
        return key,kind

    def info(self,t):
        if isinstance(t,dict):
            if t.get("type") in TYPES:
                row=self.worker_info(t)
                if t.get("attached") is not True: raise Stop("WORKER_UNPROVEN")
                return row
            if self.worker and t.get("targetId")==self.worker: raise Stop("WORKER_IDENTITY")
            if t.get("type") in ("page","tab") and self.context is not None and self.context==self.worker_context:
                raise Stop("WORKER_CONTEXT")
        return super().info(t)

    def event(self,method,p,session):
        t=p.get("targetInfo")
        is_worker=isinstance(t,dict) and t.get("type") in TYPES
        known_session=self.worker_session is not None and session==self.worker_session
        detach=(method=="Target.detachedFromTarget" and self.worker_session is not None and
                p.get("sessionId")==self.worker_session)
        destroy=method=="Target.targetDestroyed" and self.worker and p.get("targetId")==self.worker
        if known_session:
            if method in ("Fetch.requestPaused","Network.requestWillBeSent"):
                super().event(method,p,session)  # retains existing refusal and redacted-path accounting
            raise Stop("WORKER_ACTIVITY")
        if not (is_worker or detach or destroy):
            if method=="Target.attachedToTarget" and self.worker_session and p.get("sessionId")==self.worker_session:
                raise Stop("WORKER_IDENTITY")
            return super().event(method,p,session)
        self.events+=1
        self.r["target_lifecycle"].update(stage=self.role,event=CHANGES.get(method,"OTHER"),kind="WORKER")
        if self.events>192: raise Stop("TARGET_LIMIT")
        if session is not None: raise Stop("WORKER_NESTED")
        if method=="Target.attachedToTarget":
            wait=p.get("waitingForDebugger")
            if not self.wr["attachment"]:
                self.wr["wait"]="TRUE" if wait is True else "FALSE" if wait is False else "MISSING_OR_INVALID"
        if is_worker:
            key,kind=self.worker_info(t)
            if method=="Target.targetCreated":
                if not self.startup_open or key in self.seen_ids or len(self.seen_ids)>=24:
                    raise Stop("WORKER_IDENTITY")
                self.seen_ids.add(key); self.active[key]=kind
                self.wr["discovery"]=True
            elif method=="Target.attachedToTarget":
                sid=p.get("sessionId")
                if (not self.startup_open or self.worker_session is not None or not ident(sid) or
                        sid in self.seen_sessions or len(self.seen_sessions)>=24 or t.get("attached") is not True):
                    raise Stop("WORKER_ATTACHMENT")
                if type(wait) is not bool: raise Stop("WORKER_WAIT")
                self.worker_session=sid
                self.seen_sessions.add(sid)
                self.wr["attachment"]=True
            elif method=="Target.targetInfoChanged":
                if key not in self.active or self.wr["disposition"]=="HELD" and t.get("attached") is not True:
                    raise Stop("WORKER_LOST")
            else: raise Stop("WORKER_ACTIVITY")
            return
        if not self.closing and self.wr["disposition"]!="CLOSING": raise Stop("WORKER_LOST")
        if detach:
            if self.wr["detached"] or p.get("targetId",self.worker)!=self.worker: raise Stop("WORKER_IDENTITY")
            self.wr["detached"]=True
        if destroy:
            if self.wr["destroyed"] or self.worker not in self.active: raise Stop("WORKER_IDENTITY")
            self.wr["destroyed"]=True
            del self.active[self.worker]

    def check_inventory(self):
        super().check_inventory()
        if self.worker is not None and self.worker in self.active:
            if not self.wr["discovery"] or not self.wr["attachment"]: raise Stop("WORKER_UNPROVEN")

    def remove_worker(self):
        self.wr["disposition"]="CLOSING"
        result=self.call("Target.closeTarget",{"targetId":self.worker})
        if result!={"success":True}: raise Stop("WORKER_CLOSE")
        self.wr["close_ack"]=True
        previous=self.deadline
        self.deadline=min(previous,time.monotonic()+2)
        try:
            while not (self.wr["detached"] and self.wr["destroyed"]):
                packet=json.loads(self.frame(b"\0",1048576))
                if "id" in packet: raise Stop("WORKER_CLOSE")
                self.event(packet.get("method"),packet.get("params",{}),packet.get("sessionId"))
        except Stop as exc:
            if str(exc)=="PIPE_TIMEOUT": raise Stop("WORKER_CLOSE_INCOMPLETE") from None
            raise
        finally:
            self.deadline=previous
        self.check_inventory()  # independent complete browser readback must agree with both events
        if self.worker in self.active: raise Stop("WORKER_CLOSE_INCOMPLETE")
        self.wr.update(disposition="REMOVED",absent=True)

    def select(self,role):
        if role=="PROBE":
            self.startup_open=False
            if self.worker is not None:
                if self.worker not in self.active or not self.wr["attachment"]: raise Stop("WORKER_UNPROVEN")
                if self.wr["wait"]=="TRUE" and self.wr["context"]=="DEFAULT":
                    self.wr["disposition"]="HELD"
                else:
                    self.remove_worker()
        return super().select(role)
