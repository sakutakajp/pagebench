"""Reconcile Chrome's pipe owner separately from its enumerable targets."""
from dispatcher import FiveWire
from inventory import REL, TYPES
from owned import ALL, KINDS, ident
from runtime import Stop
from protocol import SANDBOX


class RootWire(FiveWire):
    def __init__(self, child, receipt, known):
        super().__init__(child, receipt, known)
        self.discovering = False
        self.root_state = receipt["root_inventory"] = {
            "bound": False, "discovered": False, "destroyed": False,
            "snapshot": "UNOBSERVED", "self_reads": 0, "checks": 0,
            "phase": "STARTUP", "probe_frame_verified": False, "contexts_created": 0, "contexts_retired": 0, "fault": "NONE", "nonroot": self.counts(),
        }

    @staticmethod
    def counts():
        return dict(discovered=0, enumerated=0, missing=0, extra=0,
                    duplicates=0, kind=0, context=0, attachment=0, metadata=0, owner=0)

    def stop_inventory(self, reason):
        self.root_state.update(phase=self.role, fault=reason)
        raise Stop("TARGET_INVENTORY")

    def root_info(self, t):
        # BuildTargetInfo for the already-attached browser pipe owner has no
        # browserContextId, parent/opener, subtype or tab-specific embedder data.
        if not isinstance(t, dict) or not ident(t.get("targetId")):
            self.stop_inventory("ROOT_SCHEMA")
        if self.root is not None and t["targetId"] != self.root:
            self.stop_inventory("ROOT_ID")
        if (set(t) != {"targetId", "type", "title", "url", "attached", "canAccessOpener"}
                or t["type"] != "browser" or t["title"] != "" or t["url"] != ""
                or t["attached"] is not True or t["canAccessOpener"] is not False):
            self.stop_inventory("ROOT_METADATA")
        return t["targetId"]

    def call(self, method, params=None, session=None):
        if method == "Target.setDiscoverTargets":
            if self.discovering or not self.root_state["bound"] or session is not None or params != {"discover":True,"filter":ALL}:
                self.stop_inventory("DISCOVERY_ORDER")
            self.discovering = True
        if method == "Target.getTargetInfo" and (params is not None or session is not None):
            self.stop_inventory("SELF_COMMAND")
        if method == "Target.createTarget":
            if session is not None or not self.context or params != {"url":"about:blank","browserContextId":self.context}:
                self.stop_inventory("PAGE_COMMAND")
            # Chromium otherwise selects tab vs. frame using the session mode.
            params = {**params, "forTab":False}
        answer = super().call(method, params, session)
        if method in ("Target.createBrowserContext", "Target.disposeBrowserContext"):
            creating = method == "Target.createBrowserContext"
            ctx = answer.get("browserContextId") if creating else params.get("browserContextId")
            contexts = super().call("Target.getBrowserContexts")
            default = contexts.get("defaultBrowserContextId")
            if (not ident(ctx) or default is not None and not ident(default) or default == ctx
                    or self.default is not None and default != self.default
                    or contexts.get("browserContextIds") != ([ctx] if creating else [])):
                self.stop_inventory("CONTEXT_INVENTORY")
            if default is not None:
                self.default = default
            self.root_state["contexts_created" if creating else "contexts_retired"] += 1
        if method == "Page.navigate" and self.role == "PROBE":
            self.probe_navigation = (session, answer.get("frameId"), answer.get("loaderId"))

        if method == "Target.getTargetInfo":
            if set(answer) != {"targetInfo"}:
                self.stop_inventory("ROOT_SCHEMA")
            self.root = self.root_info(answer["targetInfo"])
            self.root_state["bound"] = True
            self.root_state["self_reads"] += 1
        return answer

    def info(self, target):
        if isinstance(target, dict) and target.get("type") in ("tab", "page"):
            if target.get("canAccessOpener") is not False or any(key in target for key in REL):
                self.stop_inventory("NONROOT_RELATION")
        return super().info(target)

    def until(self, expr, terminal=False):
        super().until(expr, terminal)
        if expr != SANDBOX:
            return
        session, frame, loader = self.probe_navigation
        if not self.session or session != self.session or not ident(frame) or not ident(loader):
            raise Stop("TARGET_FRAME")
        tree = self.call("Page.getFrameTree", session=session).get("frameTree", {})
        actual = tree.get("frame", {})
        if (tree.get("childFrames") or actual.get("parentId") or actual.get("id") != frame
                or actual.get("loaderId") != loader or actual.get("url") != "chrome://sandbox/"):
            raise Stop("TARGET_FRAME")
        self.r["root_inventory"]["probe_frame_verified"] = True

    def event(self, method, p, session):
        t = p.get("targetInfo")
        root_row = isinstance(t, dict) and (t.get("type") == "browser" or
                    self.root is not None and t.get("targetId") == self.root)
        root_event = self.root is not None and p.get("targetId") == self.root
        if not root_row and not root_event:
            return super().event(method, p, session)
        self.events += 1
        if self.events > 192:
            self.stop_inventory("EVENT_LIMIT")
        if session is not None or not self.discovering or not self.root_state["bound"]:
            self.stop_inventory("ROOT_EVENT_SCOPE")
        if method == "Target.targetCreated" and root_row:
            self.root_info(t)
            if self.root_state["discovered"] or self.role != "STARTUP" or self.root in self.seen_ids or len(self.seen_ids) >= 24:
                self.stop_inventory("ROOT_DISCOVERY_REUSE")
            self.seen_ids.add(self.root)
            self.root_state["discovered"] = True
        elif method == "Target.targetDestroyed" and self.closing and root_event and self.root_state["discovered"] and not self.root_state["destroyed"]:
            self.root_state["destroyed"] = True
        else:
            self.stop_inventory({
                "Target.attachedToTarget":"ROOT_ATTACHMENT", "Target.detachedFromTarget":"ROOT_ATTACHMENT",
                "Target.targetInfoChanged":"ROOT_CHANGED", "Target.targetDestroyed":"ROOT_DESTROY_ORDER",
            }.get(method, "ROOT_EVENT"))

    def check_inventory(self):
        state = self.root_state
        state.update(phase=self.role, snapshot="UNOBSERVED", nonroot=self.counts())
        state["checks"] += 1
        # Untargeted on the root pipe, never an ID learned from discovery.
        self.call("Target.getTargetInfo")
        rows = self.call("Target.getTargets", {"filter":ALL}).get("targetInfos")
        self.r["target_lifecycle"].update(stage=self.role, event="ALL_INVENTORY", kind="UNKNOWN")
        if not isinstance(rows, list) or len(rows) > 24:
            self.stop_inventory("SNAPSHOT_BOUND")
        if not state["discovered"] or state["destroyed"]:
            self.stop_inventory("ROOT_DISCOVERY_MISSING")
        counts = state["nonroot"]
        counts["discovered"] = len(self.active)
        state["snapshot"] = "ABSENT"
        nonroot = {}
        for t in rows:
            if not isinstance(t,dict) or not ident(t.get("targetId")):
                self.stop_inventory("SNAPSHOT_SCHEMA")
            k = t["targetId"]
            if t.get("type") == "browser" or k == self.root:
                try:
                    self.root_info(t)
                except Stop:
                    state["snapshot"] = "INVALID"
                    raise
                if state["snapshot"] == "PRESENT":
                    state["snapshot"] = "DUPLICATE"
                    self.stop_inventory("ROOT_SNAPSHOT_DUPLICATE")
                state["snapshot"] = "PRESENT"
                continue
            counts["enumerated"] += 1
            counts["duplicates"] += int(k in nonroot)
            nonroot[k] = t
        counts["missing"] = len(self.active.keys() - nonroot.keys())
        counts["extra"] = len(nonroot.keys() - self.active.keys())
        for k in self.active.keys() & nonroot.keys():
            t = nonroot[k]
            typ = t.get("type")
            if not isinstance(typ,str):
                self.stop_inventory("SNAPSHOT_SCHEMA")
            kind = TYPES.get(typ, KINDS.get(typ, "UNKNOWN"))
            counts["kind"] += int(kind != self.active[k])
            ctx = self.rows[k][1] if k in self.rows else self.target_contexts[k]
            counts["context"] += int(t.get("browserContextId") != ctx)
            if kind in ("PAGE","UI","TAB","SERVICE","SHARED","DEDICATED"):
                expected = k in self.attached or k in self.rows and self.rows[k][3]["attached"] and not self.rows[k][3]["detached"]
                counts["attachment"] += int(t.get("attached") is not bool(expected))
        if any(counts[n] for n in ("missing","extra","duplicates","kind","context","attachment")):
            self.stop_inventory("NONROOT_DIFFERENCE")
        for t in nonroot.values():
            try:
                self.info(t)
            except Stop:
                counts["metadata"] += 1
                if state["fault"] == "NONE":
                    state["fault"] = "NONROOT_METADATA"
                raise
        required = {k for k,v in self.active.items() if v in ("PAGE","UI")}
        counts["owner"] = len(required ^ self.attached.keys()) + sum(
            self.attached[k][1] != self.active[k] for k in required & self.attached.keys())
        if counts["owner"]:
            self.stop_inventory("NONROOT_OWNER")
