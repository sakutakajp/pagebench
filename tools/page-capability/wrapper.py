"""Read-only root inventory of Chrome's tab wrappers, independent of page grants."""
import json
from dispatcher import DOC, FiveWire
from owned import ALL, ident
from protocol import FIXTURE
from rootwire import RootWire
from runtime import Stop

# These identify Chrome UI controllers only. No request is sent to these URLs.
UI = {"chrome://webui-browser/": "WEB_SHELL",
      "chrome://webui-toolbar.top-chrome/": "TOOLBAR",
      "chrome://tab-search.top-chrome/": "TAB_SEARCH"}
FIELDS = {"targetId", "type", "title", "url", "attached", "canAccessOpener", "browserContextId"}
KINDS = {"tab": "TAB", "browser_ui": "UI", "page": "PAGE"}


def url_class(url):
    # Chromium declares this document for split view. The probe never requests
    # split view. Report the exact constant without making it eligible.
    if url == "chrome://tab-search.top-chrome/split_new_tab_page.html":
        return "SPLIT_VIEW_DOCUMENT"
    if url in UI:
        return UI[url]
    if url == "":
        return "EMPTY"
    if url == "about:blank":
        return "BLANK"
    return "OTHER_INTERNAL" if url.startswith("chrome://") else "OTHER"


def ordinary_strip(row):
    e = row.get("embedderData")
    return (isinstance(e,dict) and set(e) == {"tabStripIndex","tabActive","tabPinned"}
            and type(e["tabStripIndex"]) is int and e["tabStripIndex"] == 0
            and type(e["tabActive"]) is bool and e["tabActive"]
            and type(e["tabPinned"]) is bool and not e["tabPinned"])


class WrapperWire(RootWire):
    def __init__(self, child, receipt, known):
        super().__init__(child, receipt, known)
        self.page_snapshot = None
        self.tabs = set()
        self.creating = self.disposing = self.in_inventory = False
        self.fingerprint = None
        self.valid_epoch = -1
        self.epoch = 0
        self.seen_ui_sessions = set()
        self.ui_read_session = None
        self.registered_ui_urls = {}
        self.last_page_info = None
        self.settling = False
        self.changed_page = False
        self.previous_rows = None
        self.w = receipt["wrappers"] = {
            "fresh_reads":0,"page_updates":0,"phase":"STARTUP","fault":"NONE","operation":"NONE","pending_peak":0,
            "returned_page":False,"tabs_bulk":0,"tabs_direct":0,"ui_bulk":0,
            "ui_class":"UNOBSERVED","extra_class":"UNOBSERVED","ui_title":"UNOBSERVED",
            "ui_self_reads":0,"activity":"NONE","last_proven_bulk_tabs":0,"last_proven_direct_tabs":0,
            "shape":"UNPROVEN","proofs":0,"lookups":0,"retired_contexts":0,"absence_reads":0}

    def fail(self, code):
        self.w.update(fault=code,phase=self.role)
        raise Stop("WRAPPER_PROOF")

    def schema(self, t, kind):
        fields = set(t)
        if (fields != FIELDS and not (kind=="tab" and fields == FIELDS|{"embedderData"})):
            self.fail("METADATA_FIELDS")
        if (not ident(t.get("targetId")) or t.get("type") != kind
                or not self.context or t.get("browserContextId") != self.context
                or t.get("canAccessOpener") is not False or type(t.get("attached")) is not bool
                or not all(isinstance(t[k],str) and len(t[k])<=8192 for k in ("title","url"))):
            self.fail("METADATA_VALUES")

    def event(self, method, p, session):
        if isinstance(method,str) and method.startswith("Target."):
            self.epoch += 1
        t = p.get("targetInfo", {})
        k = t.get("targetId") if isinstance(t,dict) else None
        if self.settling and isinstance(method,str) and method.startswith("Target."):
            # During the ungranted first page inventory only a root-level
            # observation of the exact already-paused page is provisional.
            if (method != "Target.targetInfoChanged" or session is not None or
                    not isinstance(t,dict) or k != self.target or
                    self.attached.get(k,(None,None))[1] != "PAGE"):
                self.fail("INVENTORY_LIFECYCLE")
            self.schema(t,"page")
            if (not self.last_page_info or not t["attached"] or t["url"] != "about:blank"
                    or not self.presentation(self.last_page_info,t,allow_title=True)):
                self.fail("PAGE_AUTHORITY_OR_METADATA_CHANGED")
            self.changed_page = True
            self.w["page_updates"] += 1
        if isinstance(t,dict) and t.get("type")=="page" and method in (
                "Target.targetCreated","Target.targetInfoChanged","Target.attachedToTarget"):
            self.last_page_info = dict(t)
        if isinstance(t,dict) and (t.get("type")=="tab" or k in self.tabs):
            self.events += 1
            if self.events>192 or session is not None or self.closing:
                self.fail("WRAPPER_EVENT_BOUNDARY")
            self.schema(t,"tab")
            if t["attached"] or method=="Target.attachedToTarget" or k in self.attached:
                self.fail("ATTACHED_WRAPPER")
            if method=="Target.targetCreated":
                if not self.creating or self.disposing or self.session is not None or self.source is not None:
                    self.fail("LATE_WRAPPER")
                if k in self.seen_ids or len(self.seen_ids)>=24 or len(self.tabs)>=2:
                    self.fail("WRAPPER_CAPACITY_OR_REUSE")
                self.tabs.add(k)
                self.seen_ids.add(k)
                self.w["pending_peak"] = max(self.w["pending_peak"],len(self.tabs))
            elif method!="Target.targetInfoChanged" or k not in self.tabs:
                self.fail("WRAPPER_EVENT_ORDER")
            self.check_frozen(t)
            return
        if p.get("targetId") in self.tabs:
            self.events += 1
            if self.events>192 or session is not None or method!="Target.targetDestroyed" or not self.disposing:
                self.fail("WRAPPER_LOST")
            self.tabs.remove(p["targetId"])
            return
        if isinstance(t,dict) and t.get("type")=="browser_ui":
            self.schema(t,"browser_ui")
            self.w["ui_class"]=url_class(t["url"])
            self.w["ui_title"]="PRESENT" if t["title"] else "EMPTY"
            url=t["url"]
            # Trusted browser_ui type is necessary. A contradictory web/blank
            # location cannot establish a quarantined internal surface.
            if not url.startswith("chrome://"):
                self.fail("UI_LOCATION_CONFLICT")
            if k in self.registered_ui_urls and self.registered_ui_urls[k]!=url:
                self.fail("UI_IDENTITY_CHANGED")
            self.registered_ui_urls[k]=url
            others = {i for i,v in self.active.items() if v=="UI"} | {i for i,v in self.attached.items() if v[1]=="UI"}
            if (others-{k}) or (not self.creating and k not in others):
                self.fail("UI_OUTSIDE_CREATION")
            self.check_frozen(t)
            if method=="Target.attachedToTarget" and ident(p.get("sessionId")):
                self.seen_ui_sessions.add(p["sessionId"])
        unowned_network = (isinstance(method,str) and method.startswith(("Fetch.","Network."))
                           and (session is None or session != self.session))
        if session in self.seen_ui_sessions or unowned_network:
            self.w["activity"]="UI_SESSION" if session in self.seen_ui_sessions else "UNBOUND_SESSION"
            # Let the original recorder abort and classify any actual request.
            if method in ("Fetch.requestPaused","Network.requestWillBeSent"):
                super().event(method,p,session)
            self.fail("NONPAGE_ACTIVITY")
        return super().event(method,p,session)

    def check_frozen(self,t):
        if self.fingerprint is None or self.disposing:
            return
        normal, extra, ui, url, title = self.fingerprint
        k=t["targetId"]
        if k in (extra,ui) and (t["url"]!=url or t["title"]!=title or "embedderData" in t
                                  or t["attached"] is not (k==ui)):
            self.fail("UI_IDENTITY_CHANGED")
        if k==normal and (not ordinary_strip(t) or t["url"] not in self.page_urls()):
            self.fail("NORMAL_WRAPPER_CHANGED")

    def page_urls(self):
        allowed={"about:blank"}
        if self.r["phase"]=="SANDBOX" and self.role=="PROBE":
            allowed.add("chrome://sandbox/")
        if self.r["phase"]=="FIXTURE" and self.role=="FIXTURE":
            allowed.add(FIXTURE)
        if self.r["phase"]=="BROKER" and self.role=="BROKER" and self.source is not None:
            allowed.add(DOC)
        return allowed

    def direct(self):
        ids=self.tabs | {k for k,v in self.active.items() if v in ("PAGE","UI")}
        if len(ids)>4:
            self.fail("DIRECT_BOUND")
        out={}
        for k in sorted(ids):
            # Call the exact root transport, distinct from RootWire's untargeted self read.
            try:
                answer=FiveWire.call(self,"Target.getTargetInfo",{"targetId":k})
            except Stop as exc:
                if str(exc) in ("CDP_COMMAND","CDP_BINDING"):
                    self.fail("DIRECT_READ_ERROR")
                raise
            self.w["lookups"]+=1
            t=answer.get("targetInfo")
            if not isinstance(t,dict) or set(answer)!={"targetInfo"} or t.get("targetId")!=k:
                self.fail("DIRECT_ID")
            typ="tab" if k in self.tabs else {"PAGE":"page","UI":"browser_ui"}[self.active[k]]
            self.schema(t,typ)
            if self.settling:
                if typ=="browser_ui":
                    self.w["ui_class"]=url_class(t["url"])
                    if not t["url"].startswith("chrome://"):
                        self.fail("UI_LOCATION_CONFLICT")
                    if self.registered_ui_urls.get(k)!=t["url"]:
                        self.fail("UI_IDENTITY_CHANGED")
                    if t["attached"] is not True or self.attached.get(k,(None,None))[1]!="UI":
                        self.fail("UI_PAUSE_BINDING")
                if typ=="tab" and t["attached"]:
                    self.fail("ATTACHED_WRAPPER")
                if typ=="page" and (k!=self.target or t["url"]!="about:blank" or t["attached"] is not True):
                    self.fail("PAGE_AUTHORITY_OR_METADATA_CHANGED")
            out[k]=t
        return out

    @staticmethod
    def same(first,second):
        # Python equality equates a JSON integer to a boolean.
        return json.dumps(first,sort_keys=True) == json.dumps(second,sort_keys=True)

    def presentation(self, old, new, *, allow_title):
        if self.same(old,new):
            return True
        # Only the initial blank page's empty title acquiring its fixed
        # display title may settle. All authority and identity fields match.
        return (allow_title and old.get("title")=="" and new.get("title")=="about:blank"
                and self.same({**old,"title":"about:blank"},new))

    def compare_rows(self, old, new):
        if old.keys()!=new.keys():
            self.fail("DIRECT_ID_SET_CHANGED")
        for k,t in old.items():
            eligible = (self.settling and self.changed_page and t["url"]=="about:blank" and
                        (k==self.target or (k in self.tabs and ordinary_strip(t))))
            if not self.presentation(t,new[k],allow_title=eligible):
                self.fail("DIRECT_METADATA_CHANGED")

    def confirm_ui_session(self, key, expected):
        owner=self.attached.get(key)
        if owner is None or owner[1]!="UI" or owner[0] not in self.seen_ui_sessions:
            self.fail("UI_PAUSE_BINDING")
        self.ui_read_session=owner[0]
        try:
            try:
                reply=FiveWire.call(self,"Target.getTargetInfo",{},owner[0])
            except Stop as exc:
                if str(exc) in ("CDP_COMMAND","CDP_BINDING"):
                    self.fail("UI_SELF_READ_ERROR")
                raise
        finally:
            self.ui_read_session=None
        self.w["ui_self_reads"]+=1
        if not self.same(reply,{"targetInfo":expected}):
            self.fail("UI_SELF_DIFFERENCE")

    def read_inventory(self,params):
        self.w.update(operation="READBACK",phase=self.role)
        epoch=self.epoch
        first=self.direct()
        answer=super().call("Target.getTargets",params)
        rows=answer.get("targetInfos")
        if not isinstance(rows,list) or len(rows)>24 or any(not isinstance(t,dict) or not ident(t.get("targetId")) for t in rows):
            self.fail("BULK_SCHEMA")
        bulk={t["targetId"]:t for t in rows}
        if len(rows)!=len(bulk):
            self.fail("BULK_DUPLICATE")
        check=self.direct()
        if self.previous_rows is not None:
            self.compare_rows(self.previous_rows,first)
        self.compare_rows(first,check)
        if self.settling:
            self.previous_rows=check
        if self.settling and not self.changed_page and self.target in check:
            if not self.same(check[self.target],self.last_page_info):
                self.fail("PAGE_EVENT_READBACK_DIFFERENCE")
        if self.epoch!=epoch and not (self.settling and self.changed_page):
            self.fail("TARGET_EVENT_DURING_READ")
        tab_rows={k for k,t in bulk.items() if t.get("type")=="tab"}
        self.w.update(tabs_bulk=len(tab_rows),tabs_direct=len(self.tabs),
                      ui_bulk=sum(t.get("type")=="browser_ui" for t in rows))
        if not tab_rows<=self.tabs:
            self.fail("UNSEEN_BULK_TAB")
        if not first and not tab_rows:
            return answer
        if len(self.tabs) not in (1,2) or self.target not in first or self.active.get(self.target)!="PAGE":
            self.fail("CREATE_PAGE_ID")
        self.w["returned_page"]=True
        page=first[self.target]
        if (page["attached"] is not True or self.attached.get(self.target,(None,None))[1]!="PAGE"
                or page["url"] not in self.page_urls()):
            self.fail("PAGE_OWNER")
        # The tab partition is verified here in full. RootWire receives every
        # remaining bulk row unchanged and performs its original non-tab checks.
        for k,t in first.items():
            if k in bulk:
                allow=(self.settling and self.changed_page and t["url"]=="about:blank"
                       and (k==self.target or (k in self.tabs and ordinary_strip(t))))
                if not (self.presentation(t,bulk[k],allow_title=allow) and
                        self.presentation(bulk[k],check[k],allow_title=allow)):
                    self.fail("DIRECT_BULK_DIFFERENCE")
        if len(tab_rows)!=1:
            self.fail("NORMAL_BULK_CARDINALITY")
        normal,=tab_rows
        # Compare the second direct observations after a presentation update.
        # The quiet barrier still checks both direct passes against actual bulk.
        n=check[normal]
        page=check[self.target]
        if (n["attached"] or not ordinary_strip(n) or
                (n["url"],n["title"])!=(page["url"],page["title"])):
            self.fail("NORMAL_PAGE_MIRROR")
        extra=ui=None
        url=title=None
        uis=[k for k,v in self.active.items() if v=="UI"]
        if len(self.tabs)==2:
            extra,=self.tabs-tab_rows
            x=first[extra]
            self.w["extra_class"]=url_class(x["url"])
            if len(uis)!=1:
                self.fail("UI_CARDINALITY")
            ui,=uis
            u=first[ui]
            self.w.update(ui_class=url_class(u["url"]),ui_title="PRESENT" if u["title"] else "EMPTY")
            if not u["attached"]:
                self.fail("UI_PAUSE_BINDING")
            self.confirm_ui_session(ui,u)
            if self.epoch!=epoch and not (self.settling and self.changed_page):
                self.fail("TARGET_EVENT_DURING_READ")
            if ui not in bulk:
                self.fail("INITIAL_TOOLBAR_UI_BULK_MISSING" if u["url"] in UI and UI[u["url"]]=="TOOLBAR"
                          else "UI_BULK_MISSING")
            url,title=u["url"],u["title"]
            if (x["attached"] or "embedderData" in x or (x["url"],x["title"])!=(url,title)
                    or page["url"]==url):
                self.fail("EXTRA_UI_MIRROR")
        elif uis:
            self.fail("UNPAIRED_UI")
        signature=(normal,extra,ui,url,title)
        if self.fingerprint is not None and self.fingerprint!=signature:
            self.fail("IDENTITY_REPLACED")
        self.fingerprint=signature
        # Only a complete quiet pass can authorize a later page resume.
        if self.settling and self.changed_page:
            self.valid_epoch=-1
            return {"targetInfos":[t for t in rows if t["type"]!="tab"]}
        self.page_snapshot=dict(page)
        self.valid_epoch=epoch
        self.w.update(last_proven_bulk_tabs=len(tab_rows),last_proven_direct_tabs=len(self.tabs),
                      shape="STRIP_AND_PAUSED_UI" if ui else "STRIP_ONLY",proofs=self.w["proofs"]+1)
        return {"targetInfos":[t for t in rows if t["type"]!="tab"]}

    def send(self,method,params,session=None):
        if method in ("Target.attachToTarget","Target.autoAttachRelated","Target.detachFromTarget"):
            self.fail("WRAPPER_COMMAND")
        if self.settling and method not in ("Target.getTargetInfo","Target.getTargets","Fetch.failRequest"):
            self.fail("COMMAND_WHILE_SETTLING")
        if session is not None and session!=self.session and method!="Fetch.failRequest":
            if not (method=="Target.getTargetInfo" and params=={} and session==self.ui_read_session
                    and session in self.seen_ui_sessions):
                self.fail("NONPAGE_COMMAND")
        if method=="Runtime.runIfWaitingForDebugger" and (
                self.creating or self.fingerprint is None or self.valid_epoch!=self.epoch
                or not session or self.attached.get(self.target)!=(session,"PAGE")):
            self.fail("RESUME_WITHOUT_PROOF")
        return super().send(method,params,session)

    def absent_by_id(self,k):
        if self.acks or self.pending or not self.disposing:
            self.fail("RETIREMENT_PENDING")
        n=self.send("Target.getTargetInfo",{"targetId":k})
        while True:
            msg=json.loads(self.frame(b"\0",1048576))
            if "id" in msg:
                if msg!={"id":n,"error":{"code":-32602,"message":"No target with given id found"}}:
                    self.fail("RETIREMENT_LOOKUP")
                self.w["absence_reads"]+=1
                return
            self.event(msg.get("method"),msg.get("params",{}),msg.get("sessionId"))

    def call(self,method,params=None,session=None):
        if method=="Target.createTarget":
            if self.tabs or self.fingerprint or self.session or self.source or self.creating:
                self.fail("CREATE_ORDER")
            self.w.update(operation="CREATE",phase=self.role,returned_page=False,shape="UNPROVEN",
                          ui_class="UNOBSERVED",ui_title="UNOBSERVED",extra_class="UNOBSERVED")
            self.creating=True
            try:
                return super().call(method,params,session)
            finally:
                self.creating=False
        if method=="Target.getTargets" and self.in_inventory and params=={"filter":ALL} and session is None:
            return self.read_inventory(params)
        if method=="Target.disposeBrowserContext":
            if not self.fingerprint or self.disposing:
                self.fail("DISPOSE_ORDER")
            ids=self.tabs | {k for k,v in self.active.items() if v in ("UI","PAGE")}
            self.disposing=True
            self.w["operation"]="RETIRE"
            try:
                result=super().call(method,params,session)
                for k in sorted(ids):
                    self.absent_by_id(k)
                if self.tabs or ids.intersection(self.attached) or ids.intersection(self.active):
                    self.fail("RETIREMENT_EVENTS")
                self.w["retired_contexts"]+=1
                self.fingerprint=None
                self.valid_epoch=-1
                return result
            finally:
                self.disposing=False
        return super().call(method,params,session)

    def check_inventory(self):
        self.in_inventory=True
        self.settling=bool(self.target and self.session is None and self.fingerprint is None
                           and not self.creating and not self.disposing and not self.closing
                           and self.source is None and self.attached.get(self.target,(None,None))[1]=="PAGE")
        self.changed_page=False
        self.previous_rows=None
        try:
            super().check_inventory()
            if self.settling and self.changed_page:
                self.w["fresh_reads"]+=1
                self.changed_page=False
                # Re-run the whole root self / direct / bulk / direct / UI
                # self / non-root owner check. There is no browser resume,
                # request retry or new context between these barriers.
                super().check_inventory()
                if self.changed_page:
                    self.fail("PAGE_CHANGE_DID_NOT_SETTLE")
        finally:
            self.settling=False
            self.previous_rows=None
            self.in_inventory=False
