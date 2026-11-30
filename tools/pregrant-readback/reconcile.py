"""One read-only acquisition window. Exposed authority is invariant even on a discarded pass."""
from boundary import CapabilityWire
from dispatcher import ASSETS, FiveWire
from protocol import DENIED
from owned import ALL, PAGE_ONLY, ident
from rootwire import RootWire
from wrapper import WrapperWire, ordinary_strip
from runtime import Stop


class ReconciledWire(CapabilityWire):
    MAX_CHANGES = 8
    MAX_PASSES = 4  # includes one preliminary and one final quiet pass

    def __init__(self, child, receipt, known):
        super().__init__(child, receipt, known)
        self.latest = {}
        self.pregrant = False
        self.changes = self.passes = 0
        self.changed_ids = set()
        self.pregrant_paths = receipt["pregrant_network_paths"] = dict(fixed=0, redacted=0, missing=0, no_path=0)
        self.proof = receipt["reconciliation"] = dict(passes=0, discarded=0, identical=0, title=0,
                                                       committed=0, traffic=0, stage="START", difference="NONE", fault="NONE")

    def stop_proof(self, label):
        self.proof["fault"] = label
        self.fail(label)

    @staticmethod
    def authority(t):
        return {k:v for k,v in t.items() if k != "title"}

    def owner_for(self, key, row):
        kind = row["type"]
        if key in self.tabs and kind == "tab" and not row["attached"] and key not in self.attached:
            return None
        holder = self.attached.get(key)
        role = {"browser_ui":"UI", "page":"PAGE"}.get(kind)
        if (not holder or not role or not row["attached"] or holder[1] != role
                or not ident(holder[0]) or self.active.get(key) != role
                or self.target_contexts.get(key) != self.context
                or (role == "PAGE" and key != self.target)
                or (role == "UI" and holder[0] not in self.seen_ui_sessions)):
            self.stop_proof("UNFIXED_OWNER")
        return holder

    def require_row(self, key, row):
        saved = self.latest.get(key)
        if (not saved or not isinstance(row,dict) or row.get("targetId")!=key
                or not self.same(self.authority(row), self.authority(saved))):
            reason="FIELDS"
            if not saved or not isinstance(row,dict):
                reason="UNKNOWN_ID_OR_ROW"
            else:
                for field,label in (("targetId","ID"),("browserContextId","CONTEXT"),("type","TYPE"),
                                    ("attached","ATTACHMENT"),("url","LOCATION"),("canAccessOpener","OPENER"),
                                    ("embedderData","STRIP")):
                    if (field in row)!=(field in saved) or not self.same(row.get(field),saved.get(field)):
                        reason=label
                        break
            self.proof["difference"]=reason
            self.stop_proof("AUTHORITY_CHANGE")
        super().schema(row, saved["type"])
        if self.owner_for(key, row) != self.holders[key]:
            self.stop_proof("SESSION_CHANGE")
        if row["type"] == "page" and (row["url"] != "about:blank" or row["title"] not in ("","about:blank")):
            self.stop_proof("PAGE_PRESENTATION")

    def schema(self,row,kind):
        # WrapperWire.direct calls this before it sends the next read.
        if self.pregrant:
            self.require_row(row.get("targetId"),row)
        return super().schema(row,kind)

    def event(self, method, params, session):
        info=params.get("targetInfo")
        if self.pregrant and isinstance(method,str) and method.startswith("Target."):
            if (session is not None or method != "Target.targetInfoChanged" or not isinstance(info,dict)
                    or set(params) != {"targetInfo"}):
                self.log_quarantine(method,params,session)
                self.stop_proof("LIFECYCLE_CHANGE")
            key=info.get("targetId")
            try:
                self.require_row(key,info)
            except Stop:
                self.log_quarantine(method,params,session)
                raise
            if self.changes >= self.MAX_CHANGES:
                self.log_quarantine(method,params,session)
                self.stop_proof("CHANGE_LIMIT")
            self.changes += 1
            self.proof["identical" if self.same(self.latest[key],info) else "title"] += 1
            self.changed_ids.add(key)
        traffic = isinstance(method,str) and method.startswith(("Network.","Fetch."))
        if self.pregrant and traffic:
            self.proof["traffic"] += 1
            record = params.get("request",params.get("response",{}))
            url = record.get("url") if isinstance(record,dict) else None
            if isinstance(url,str) and url:
                label = "fixed" if url in ASSETS or url == DENIED else "redacted"
            else:
                label = "missing" if method in ("Fetch.requestPaused","Network.requestWillBeSent","Network.responseReceived") else "no_path"
            self.pregrant_paths[label] += 1
            if method in ("Fetch.requestPaused","Network.requestWillBeSent"):
                # Original recorder counts the denial/issue before stopping. No source exists.
                super().event(method,params,session)
            else:
                self.log_quarantine(method,params,session)
            self.stop_proof("PREGRANT_TRAFFIC")
        if self.pregrant and session is not None:
            self.log_quarantine(method,params,session)
            self.stop_proof("UNGRANTED_SESSION_EVENT")
        collect = self.creating or self.pregrant
        if collect and isinstance(info,dict) and info.get("type") in ("tab","browser_ui","page"):
            key=info.get("targetId")
            prior=self.latest.get(key)
            if prior is not None and not self.pregrant:
                expected=self.authority(prior)
                if method=="Target.attachedToTarget" and prior["attached"] is False:
                    expected["attached"]=True
                if not self.same(expected,self.authority(info)):
                    self.log_quarantine(method,params,session)
                    self.stop_proof("CREATION_AUTHORITY_CHANGE")
            super().event(method,params,session)
            self.latest[key]=dict(info)
            return
        return super().event(method,params,session)

    def send(self, method, params, session=None):
        if self.pregrant and method not in ("Target.getTargetInfo","Target.getTargets","Fetch.failRequest"):
            self.stop_proof("WRITE_BEFORE_PROOF")
        if self.pregrant and method=="Target.getTargetInfo":
            if session is None:
                if params and (set(params)!={"targetId"} or params["targetId"] not in self.holders):
                    self.stop_proof("UNBOUND_READ")
            elif params or (session != self.ui_read_session and
                            (session != self.session or self.holders.get(self.target)!=(session,"PAGE"))):
                self.stop_proof("UNBOUND_READ")
        if self.pregrant and method=="Target.getTargets" and (session or params not in ({"filter":ALL},{"filter":PAGE_ONLY})):
            self.stop_proof("UNBOUND_READ")
        return super().send(method,params,session)

    def check_inventory(self):
        if self.pregrant:self.stop_proof("ACQUISITION_REENTRY")
        if not (self.target and self.session is None and self.fingerprint is None):
            return super().check_inventory()
        if self.owner or self.source or self.creating or self.disposing or self.closing:
            self.stop_proof("ACQUISITION_ORDER")
        expected=self.tabs | {k for k,v in self.active.items() if v in ("PAGE","UI")}
        if set(self.latest)!=expected or self.target not in expected or len(expected)>4:
            self.stop_proof("EVENT_SET")
        self.holders={k:self.owner_for(k,t) for k,t in self.latest.items()}
        self.pregrant=True
        self.reconcile(final=False)

    def read_inventory(self, params):
        if not self.pregrant:
            return super().read_inventory(params)
        self.proof["stage"]="FIRST_DIRECT"
        first=self.direct()
        self.proof["stage"]="FULL_INVENTORY"
        answer=FiveWire.call(self,"Target.getTargets",params)
        raw=answer.get("targetInfos")
        if not isinstance(raw,list) or len(raw)>24 or any(not isinstance(t,dict) or not ident(t.get("targetId")) for t in raw):
            self.stop_proof("BULK_SCHEMA")
        bulk={t["targetId"]:t for t in raw}
        if len(bulk)!=len(raw):
            self.stop_proof("BULK_DUPLICATE")
        tabs={k for k,t in bulk.items() if t["type"]=="tab"}
        if len(tabs)!=1 or not tabs<=self.tabs or len(self.tabs) not in (1,2):
            self.stop_proof("STRIP_SET")
        normal,=tabs
        for k in self.latest:
            if (k not in self.tabs or k==normal) != (k in bulk):
                self.stop_proof("BULK_MEMBERSHIP")
            if k in bulk:self.require_row(k,bulk[k])
        if set(bulk)-self.active.keys()-self.tabs-{self.root}:
            self.stop_proof("BULK_MEMBERSHIP")
        self.proof["stage"]="SECOND_DIRECT"
        second=self.direct()
        if first.keys()!=self.latest.keys() or second.keys()!=self.latest.keys():
            self.stop_proof("DIRECT_SET")
        if not ordinary_strip(second[normal]):self.stop_proof("STRIP_ROLE")
        extras=self.tabs-tabs
        uis={k for k,v in self.active.items() if v=="UI"}
        if len(uis)!=len(extras):self.stop_proof("UI_PAIR")
        ui=next(iter(uis),None); extra=next(iter(extras),None)
        if ui and ("embedderData" in second[extra] or second[ui]["url"]!=second[extra]["url"]
                   or not second[ui]["url"].startswith("chrome://") or
                   self.registered_ui_urls.get(ui)!=second[ui]["url"]):
            self.stop_proof("UI_ROLE")
        if second[normal]["url"]!=second[self.target]["url"]:self.stop_proof("PAGE_MIRROR")
        observations=[first, second, {k:bulk[k] for k in bulk if k in self.latest}]
        if ui:
            self.proof["stage"]="UI_SELF"
            self.ui_read_session=self.holders[ui][0]
            try:
                t=self.self_row(ui,self.ui_read_session)
            finally:self.ui_read_session=None
            observations.append({ui:t});self.w["ui_self_reads"]+=1
        self.sample=(second,observations,normal,extra,ui)
        self.w.update(operation="READBACK",phase=self.role,returned_page=True,
                      tabs_bulk=len(tabs),tabs_direct=len(self.tabs),ui_bulk=len(uis))
        return {"targetInfos":[t for t in raw if t["type"]!="tab"]}

    def self_row(self,key,session):
        reply=FiveWire.call(self,"Target.getTargetInfo",{},session)
        if set(reply)!={"targetInfo"}:self.stop_proof("SELF_SCHEMA")
        self.require_row(key,reply["targetInfo"])
        return reply["targetInfo"]

    def page_only(self,answer):
        rows=answer.get("targetInfos")
        if not isinstance(rows,list) or len(rows)!=1:self.stop_proof("PAGE_SELECTION")
        self.require_row(self.target,rows[0])
        return rows[0]

    def reconcile(self, *, final):
        self.in_inventory=True
        try:
            while self.passes < self.MAX_PASSES:
                self.passes+=1;self.proof["passes"]+=1
                start=self.changes
                self.proof["stage"]="ROOT_SELF"
                RootWire.check_inventory(self)
                last,samples,normal,extra,ui=self.sample
                if final:
                    self.proof["stage"]="FILTERED_PAGE"
                    selected=self.page_only(FiveWire.call(self,"Target.getTargets",{"filter":PAGE_ONLY}))
                    self.proof["stage"]="PAGE_SELF"
                    own=self.self_row(self.target,self.session)
                    samples.extend(({self.target:selected},{self.target:own}))
                if self.changes!=start:
                    self.proof["discarded"]+=1
                    continue
                # All authority was checked even on a noisy pass. A quiet pass
                # must agree byte-for-byte, including title, at every read source.
                self.proof["stage"]="QUIET_AGREEMENT"
                for view in samples:
                    if any(not self.same(t,last[k]) for k,t in view.items()):
                        self.stop_proof("QUIET_READ_DIFFERENCE")
                # TAB titles can be mirrored from their primary agent; a TAB
                # change that was actually delivered must itself reconcile.
                for k in self.changed_ids | {self.target} | ({ui} if ui else set()):
                    if not self.same(self.latest[k],last[k]):
                        self.stop_proof("EVENT_READ_DIFFERENCE")
                p=last[self.target]
                if last[normal]["title"]!=p["title"] or ui and last[ui]["title"]!=last[extra]["title"]:
                    self.stop_proof("MIRROR_TITLE")
                if final:
                    self.fingerprint=(normal,extra,ui,last[ui]["url"] if ui else None,last[ui]["title"] if ui else None)
                    self.valid_epoch=self.epoch;self.page_snapshot=dict(p)
                    self.w.update(shape="STRIP_AND_PAUSED_UI" if ui else "STRIP_ONLY",proofs=self.w["proofs"]+1)
                    self.proof["committed"]+=1
                    self.proof["stage"]="COMMITTED"
                return
            self.stop_proof("PASS_LIMIT")
        finally:self.in_inventory=False

    def call(self,method,params=None,session=None):
        if method=="Target.createTarget":
            self.proof["stage"]="CREATE"
            self.latest.clear();self.changed_ids.clear();self.changes=self.passes=0
        if self.pregrant and method=="Target.setAutoAttach" and session is not None:
            self.verify_owner(session)
            if self.owner or self.source or self.fingerprint or self.holders[self.target]!=(session,"PAGE"):
                self.stop_proof("COMMIT_ORDER")
            self.reconcile(final=True)
            self.pregrant=False
            self.owner=(self.context,self.target,session)
            self.audit["page_self_checks"]+=1
            self.audit["quarantined_contexts"]+=int(self.fingerprint[2] is not None)
            return WrapperWire.call(self,method,params,session)
        answer=super().call(method,params,session)
        if self.pregrant and method=="Target.getTargets" and params=={"filter":PAGE_ONLY}:
            self.page_only(answer)
        return answer
