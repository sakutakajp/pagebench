"""The only operational session is the returned, self-attested page."""
from dispatcher import ASSETS, FiveWire
from protocol import DENIED
from owned import ident
from wrapper import WrapperWire


ROOT_COMMANDS = frozenset({
    "Target.getTargetInfo", "Target.getTargets", "Target.getBrowserContexts",
    "Target.setDiscoverTargets", "Target.setAutoAttach", "Target.createBrowserContext",
    "Target.createTarget", "Target.disposeBrowserContext", "Browser.getVersion", "Browser.close",
})
PAGE_COMMANDS = frozenset({
    "Target.getTargetInfo", "Target.setAutoAttach", "Network.enable", "Fetch.enable",
    "Runtime.runIfWaitingForDebugger", "Page.getFrameTree", "Page.navigate", "Runtime.evaluate",
    "Fetch.fulfillRequest", "DOM.enable", "CSS.enable", "DOM.getDocument",
    "DOM.querySelector", "CSS.getPlatformFontsForNode",
})


class CapabilityWire(WrapperWire):
    def __init__(self, child, receipt, known):
        super().__init__(child, receipt, known)
        self.quarantine_events = receipt["quarantine_events"] = []
        self.owner = None
        self.blank_frame = None
        self.audit = receipt["page_capability"] = {
            "page_self_checks": 0, "blank_frame_pairs": 0, "resumes": 0,
            "quarantined_contexts": 0, "foreign_dispatch_refusals": 0,
        }

    def verify_owner(self, session):
        if (not ident(session) or session != self.session or not self.context
                or self.attached.get(self.target) != (session, "PAGE")
                or self.active.get(self.target) != "PAGE"
                or self.target_contexts.get(self.target) != self.context):
            self.fail("PAGE_CAPABILITY_OWNER")

    def send(self, method, params, session=None):
        # The five-asset source has no listener accessible to Chrome. Blocking
        # commands here also covers the asynchronous fulfill path in FiveWire.
        if session is None and method not in ROOT_COMMANDS:
            self.fail("ROOT_COMMAND_SCOPE")
        if session is not None and method not in PAGE_COMMANDS and method != "Fetch.failRequest":
            self.fail("NON_FIXTURE_DISPATCH")
        if (session is not None and method != "Fetch.failRequest" and session != self.session
                and not (method == "Target.getTargetInfo" and not params and session == self.ui_read_session)):
            self.fail("NONPAGE_COMMAND")
        if (method == "Target.setAutoAttach" and session is not None
                and self.owner != (self.context, self.target, session)):
            self.fail("PAGE_CAPABILITY_OWNER")
        if (method.startswith(("Page.", "DOM.", "CSS.", "Network.", "Fetch.", "Runtime."))
                and method != "Fetch.failRequest"):
            if self.owner != (self.context, self.target, session) or not session:
                self.audit["foreign_dispatch_refusals"] += 1
                self.fail("PAGE_CAPABILITY_OWNER")
            self.verify_owner(session)
        return super().send(method, params, session)

    def log_quarantine(self, method, params, session):
        info = params.get("targetInfo", {})
        key = info.get("targetId", params.get("targetId")) if isinstance(info, dict) else None
        kind = info.get("type") if isinstance(info,dict) else None
        if kind == "browser_ui" or self.active.get(key) == "UI" or session in self.seen_ui_sessions:
            group = "UI"
        elif kind == "tab" or key in self.tabs:
            group = "TAB"
        elif session is not None and session != self.session:
            group = "UNBOUND"
        elif session is None and isinstance(method,str) and method.startswith(("Network.","Fetch.")):
            group = "UNBOUND"
        else:
            return
        operation = {
            "Target.targetCreated":"CREATE", "Target.attachedToTarget":"ATTACH",
            "Target.targetInfoChanged":"CHANGE", "Target.detachedFromTarget":"DETACH",
            "Target.targetDestroyed":"DESTROY", "Network.requestWillBeSent":"ISSUE",
            "Fetch.requestPaused":"PAUSE",
        }.get(method,"OTHER")
        path = "NO_PATH"
        if operation in ("ISSUE", "PAUSE"):
            request = params.get("request")
            url = request.get("url") if isinstance(request,dict) else None
            path = ("MISSING" if not isinstance(url,str) or not url else
                    "FIXED" if url == DENIED or url in ASSETS else "REDACTED")
        if len(self.quarantine_events) >= 192:
            self.fail("QUARANTINE_EVENT_LIMIT")
        self.quarantine_events.append([self.role,group,operation,path])

    def event(self, method, params, session):
        self.log_quarantine(method, params, session)
        t = params.get("targetInfo")
        if self.owner and not self.disposing and isinstance(t, dict) and t.get("targetId") == self.target:
            self.schema(t, "page")
            if t["attached"] is not True or t["url"] not in self.page_urls():
                self.fail("PAGE_AUTHORITY_OR_METADATA_CHANGED")
        if (session is not None and session != self.session and session not in self.seen_ui_sessions
                and not (isinstance(method, str) and method.startswith(("Fetch.", "Network.")))):
            self.fail("UNBOUND_SESSION_EVENT")
        return super().event(method, params, session)

    def call(self, method, params=None, session=None):
        if method == "Target.setAutoAttach" and session is not None:
            self.verify_owner(session)
            if (self.owner or self.valid_epoch != self.epoch or self.fingerprint is None
                    or not self.page_snapshot or self.page_snapshot["targetId"] != self.target):
                self.fail("PAGE_CAPABILITY_ORDER")
            reply = FiveWire.call(self, "Target.getTargetInfo", {}, session)
            if self.valid_epoch != self.epoch or not self.same(reply, {"targetInfo": self.page_snapshot}):
                self.fail("PAGE_SELF_DIFFERENCE")
            self.owner = (self.context, self.target, session)
            self.audit["page_self_checks"] += 1
            self.audit["quarantined_contexts"] += int(self.fingerprint[2] is not None)
        if method == "Runtime.runIfWaitingForDebugger":
            self.verify_owner(session)
            self.blank_identity(FiveWire.call(self, "Page.getFrameTree", {}, session), compare=True)
            self.audit["blank_frame_pairs"] += 1
        answer = super().call(method, params, session)
        if method == "Page.getFrameTree" and self.blank_frame is None:
            self.blank_identity(answer, compare=False)
        if method == "Runtime.runIfWaitingForDebugger":
            self.audit["resumes"] += 1
        if method == "Target.disposeBrowserContext":
            self.owner = self.blank_frame = self.page_snapshot = None
        return answer

    def blank_identity(self, result, *, compare):
        tree = result.get("frameTree", {})
        frame = tree.get("frame", {})
        pair = (frame.get("id"), frame.get("loaderId"))
        if (frame.get("url") != "about:blank" or frame.get("parentId") or tree.get("childFrames")
                or not all(map(ident, pair)) or compare and pair != self.blank_frame):
            self.fail("BLANK_FRAME_LOADER")
        self.blank_frame = pair
