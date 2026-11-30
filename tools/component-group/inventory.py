"""Root inventory, disjoint from page/session grants. Identities live only in RAM."""
from owned import OwnedWire,ROOT,ident
from runtime import Stop
from catalog import origin

TYPES={"worker":"DEDICATED","shared_worker":"SHARED","service_worker":"SERVICE"}
REL=("parentId","openerId","parentFrameId","openerFrameId")

class InventoryWire(OwnedWire):
    def __init__(self,child,receipt,known):
        super().__init__(child,receipt)
        self.known=known
        self.rows={}
        self.workers={}
        self.default=None
        self.startup=False
        self.frozen=False
        self.inv=receipt["workers"]={"rows":[],"stage":"NONE","failure":"NONE","issued_closes":0,
                                     "close_disposition":"NOT_REQUESTED","active_profile_exclusion":"UNPROVEN"}

    def stop_worker(self,why):
        self.inv["failure"]=why
        raise Stop("WORKER_INVENTORY")

    def call(self,method,params=None,session=None):
        if method=="Target.setAutoAttach" and session is None and params.get("filter")==ROOT:
            c=super().call("Target.getBrowserContexts")
            if c.get("browserContextIds")!=[]:self.stop_worker("PREEXISTING_CONTEXT")
            self.default=c.get("defaultBrowserContextId")
            if self.default is not None and not ident(self.default):self.stop_worker("CONTEXT_SCHEMA")
            self.startup=True
        r=super().call(method,params,session)
        if method=="Target.createBrowserContext" and self.default and r.get("browserContextId")==self.default:
            self.stop_worker("DEFAULT_CONTEXT_REUSED")
        return r

    def row(self,t,*,new=False):
        k=t.get("targetId")
        if not ident(k) or k==self.root:self.stop_worker("TARGET_ID")
        ctx=t.get("browserContextId"); typ=TYPES[t["type"]]; url=t.get("url")
        if not isinstance(url,str) or len(url)>8192:self.stop_worker("URL_SCHEMA")
        if any(key in t for key in REL) or t.get("canAccessOpener") is not False:
            self.stop_worker("RELATION")
        if t.get("subtype"):self.stop_worker("SUBTYPE")
        if k not in self.rows:
            if not new or not self.startup or self.frozen or self.role!="STARTUP":self.stop_worker("LATE_OR_UNSEEN")
            if len(self.rows)>=8:self.stop_worker("CAPACITY")
            if k in self.seen_ids or k in self.active:self.stop_worker("TARGET_ALIAS")
            o={"type":typ,"origin":origin(url,self.known),"context":"DEFAULT" if ident(ctx) and ctx==self.default else "UNPROVEN",
               "waiting":"UNOBSERVED","created":False,"attached":False,"detached":False,"destroyed":False}
            self.inv["rows"].append(o)
            # Exact private equality prevents two unknown URLs in the same public class aliasing.
            self.rows[k]=(typ,ctx,url,o)
        old,oldctx,oldurl,o=self.rows[k]
        if old!=typ:self.stop_worker("TYPE_MUTATION")
        if oldctx!=ctx:self.stop_worker("CONTEXT_MUTATION")
        if oldurl!=url:self.stop_worker("URL_MUTATION")
        return k,typ,o

    def info(self,t):
        if isinstance(t,dict) and t.get("type") in TYPES:
            k,typ,o=self.row(t)
            if t.get("attached") is not True:self.stop_worker("ATTACHMENT_UNPROVEN")
            return k,typ
        if isinstance(t,dict) and t.get("targetId") in self.rows:self.stop_worker("TYPE_MUTATION")
        return super().info(t)

    def send(self,method,params,session=None):
        if (session in self.workers and method!="Fetch.failRequest") or method=="Target.closeTarget":
            self.stop_worker("WORKER_COMMAND")
        return super().send(method,params,session)

    def event(self,method,p,session):
        info=p.get("targetInfo",{})
        if session in self.workers:
            if method in ("Fetch.requestPaused","Network.requestWillBeSent"):
                super().event(method,p,session)
            self.stop_worker("WORKER_ACTIVITY")
        if isinstance(info,dict) and info.get("targetId") in self.rows and info.get("type") not in TYPES:
            self.stop_worker("TYPE_MUTATION")
        if method=="Target.attachedToTarget" and p.get("sessionId") in self.workers and info.get("type") not in TYPES:
            self.stop_worker("SESSION_ALIAS")
        if method=="Target.detachedFromTarget" and p.get("sessionId") in self.workers:
            key=self.workers[p["sessionId"]]
            if session is not None or p.get("targetId",key)!=key:self.stop_worker("DETACH_BINDING")
            o=self.rows[key][3]
            if o["detached"]:self.stop_worker("DETACH_REPLAY")
            o["detached"]=True
            if not self.closing:self.stop_worker("DETACHED_ABSENCE_UNPROVEN")
            return
        if method=="Target.targetDestroyed" and p.get("targetId") in self.rows:
            key=p["targetId"]
            if session is not None or key not in self.active:self.stop_worker("DESTROY_BINDING")
            del self.active[key];self.rows[key][3]["destroyed"]=True
            if not self.closing:self.stop_worker("EARLY_DESTROY")
            return
        if not isinstance(info,dict) or info.get("type") not in TYPES:return super().event(method,p,session)
        self.events+=1
        if self.events>192:self.stop_worker("EVENT_LIMIT")
        if session is not None:self.stop_worker("NESTED")
        self.inv["stage"]={"Target.targetCreated":"CREATED","Target.attachedToTarget":"ATTACHED",
                           "Target.targetInfoChanged":"CHANGED"}.get(method,"OTHER")
        k,typ,o=self.row(info,new=method in ("Target.targetCreated","Target.attachedToTarget"))
        if method=="Target.targetCreated":
            if self.frozen or o["created"] or k in self.seen_ids or len(self.seen_ids)>=24:self.stop_worker("CREATE_REUSE")
            self.active[k]=typ;self.seen_ids.add(k);o["created"]=True
        elif method=="Target.attachedToTarget":
            sid=p.get("sessionId");wait=p.get("waitingForDebugger")
            if self.frozen or o["attached"]:self.stop_worker("REATTACH")
            if not ident(sid) or sid in self.seen_sessions or len(self.seen_sessions)>=24:self.stop_worker("SESSION_ALIAS")
            if info.get("attached") is not True:self.stop_worker("ATTACHMENT_UNPROVEN")
            o["waiting"]="TRUE" if wait is True else "FALSE" if wait is False else "MISSING_OR_INVALID"
            if type(wait) is not bool:self.stop_worker("WAIT_SCHEMA")
            self.workers[sid]=k;self.seen_sessions.add(sid);o["attached"]=True
        elif method=="Target.targetInfoChanged":
            if not o["created"] or self.frozen and info.get("attached") is not True:self.stop_worker("ATTACHMENT_LOST")
        else:self.stop_worker("UNEXPECTED_EVENT")

    def select(self,role):
        if role=="PROBE":
            self.frozen=True
            self.inv["stage"]="RECONCILED"
            for _,_,_,o in self.rows.values():
                if not (o["created"] and o["attached"]):self.stop_worker("INCOMPLETE")
                if o["type"]!="SERVICE" or o["origin"] not in ("SPEECH","GEMINI"):self.stop_worker("ORIGIN_UNPROVEN")
                if o["context"]!="DEFAULT":self.stop_worker("CONTEXT_UNPROVEN")
                # Neither reviewed manifest proves effective incognito exclusion.
                if o["waiting"]!="TRUE":self.stop_worker("ACTIVE_PROFILE_ACCESS_UNPROVEN")
        return super().select(role)
