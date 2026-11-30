"""Only the returned page can own commands. Titles and tab mirror URLs are never consumed."""
from runtime import Stop
from owned import ident

def require(ok, code):
    if not ok:
        raise Stop(code)

class Authority:
    def __init__(self):
        self.root = self.context = self.page = self.session = None
        self.rows = {}
        self.created = set()
        self.attached = {}
        self.events = 0
        self.granted = self.closing = self.creating = False
        self.urls = {"", "about:blank"}
        self.detached = set()
        self.destroyed = set()

    def inspect(self, t):
        key, kind, ctx = (t.get(k) for k in ("targetId", "type", "browserContextId"))
        require(ident(key), "IDENTITY")
        if kind == "browser":
            require(key == self.root and t.get("attached") is True and t.get("canAccessOpener") is False
                    and not set(t)-{"targetId","type","attached","title","url","canAccessOpener"}, "ROOT")
            return key, kind
        require(kind in ("page", "browser_ui", "tab"), "ACTIVE_TARGET")
        require(ident(self.context) and ctx == self.context and key != self.root, "CONTEXT")
        fields = {"type","targetId","browserContextId","title","url","attached","canAccessOpener"}
        require(not set(t) - (fields | {"embedderData"}) and t.get("canAccessOpener") is False
                and type(t.get("attached")) is bool, "TARGET_RIGHTS")
        if kind == "tab":
            require(not t["attached"], "TAB_ATTACHED")
        elif kind == "page":
            require(t.get("url") in self.urls and (self.page is None or key == self.page), "PAGE")
        else:
            # The protocol class restricts operations. No UI command except owner self lookup.
            require(isinstance(t.get("url"),str) and len(t["url"])<=8192, "UI_CLASS")
        require(self.rows.get(key, kind) == kind and key not in self.destroyed, "TARGET_DRIFT")
        return key, kind

    def event(self, name, p, sender):
        self.events += 1
        require(self.events <= 192 and sender is None, "TARGET_EVENTS")
        if name in ("Target.targetCreated","Target.targetInfoChanged","Target.attachedToTarget"):
            key, kind = self.inspect(p["targetInfo"])
            require(not self.closing or key in self.rows, "TARGET_LATE")
            if key not in self.rows:
                require(not self.granted and (kind=="browser" or self.creating) and name != "Target.targetInfoChanged", "TARGET_LATE")
                require(list(self.rows.values()).count(kind) < {"browser":1,"page":1,"browser_ui":1,"tab":2}[kind], "EXTRA_TARGET")
                self.rows[key] = kind
            if name == "Target.targetCreated":
                require(key not in self.created, "TARGET_DUPLICATE")
                self.created.add(key)
            if name == "Target.attachedToTarget":
                sid = p.get("sessionId")
                require(kind in ("page","browser_ui") and key not in self.attached and
                        ident(sid) and sid not in self.attached.values() and
                        p.get("waitingForDebugger") is True and p["targetInfo"]["attached"], "UNPAUSED")
                self.attached[key] = sid
            if key in self.attached:
                require(p["targetInfo"]["attached"], "ATTACH_DRIFT")
        elif name == "Target.detachedFromTarget":
            sid = p.get("sessionId")
            require(self.closing and sid in self.attached.values() and sid not in self.detached, "EARLY_DETACH")
            require(p.get("targetId",next(k for k,v in self.attached.items() if v==sid)) in
                    [k for k,v in self.attached.items() if v==sid], "FOREIGN")
            self.detached.add(sid)
        elif name == "Target.targetDestroyed":
            key = p.get("targetId")
            require(self.closing and key in self.created and key not in self.destroyed, "EARLY_DESTROY")
            self.destroyed.add(key)
        else:
            raise Stop("TARGET_EVENTS")

    def prove(self, call, page_url):
        require(self.inspect(call("Target.getTargetInfo")["targetInfo"])==(self.root,"browser"), "ROOT")
        rows = call("Target.getTargets", {"filter":[{}]})["targetInfos"]
        require(isinstance(rows,list) and len(rows)<=5, "INVENTORY")
        pairs = [self.inspect(t) for t in rows]
        require(len(dict(pairs)) == len(pairs) and set(pairs) <= set(self.rows.items()), "INVENTORY")
        require(self.created == set(self.rows) and self.rows.get(self.page)=="page" and
                (self.page,"page") in pairs and self.rows.get(self.root)=="browser", "PAGE")
        require({k for k,v in self.rows.items() if v in ("page","browser_ui")} == set(self.attached), "ATTACH_DRIFT")
        for t in rows:
            if t["type"] in ("page","browser_ui"):
                require(t["attached"] is True, "ATTACH_DRIFT")
        # Every discovery-only non-root row is directly corroborated; no mirror metadata matching.
        keys = dict(self.rows)
        for key,kind in keys.items():
            if kind=="browser":
                continue
            direct = call("Target.getTargetInfo", {"targetId":key})["targetInfo"]
            require(self.inspect(direct)==(key,kind), "DIRECT")
            if kind=="page":
                require(direct.get("url")==page_url, "PAGE_LOCATION")
            if kind in ("page","browser_ui"):
                require(direct["attached"], "ATTACH_DRIFT")
                own = call("Target.getTargetInfo", {}, self.attached[key])["targetInfo"]
                require(self.inspect(own)==(key,kind) and own["attached"], "SESSION_SELF")
                if kind=="page":require(own.get("url")==page_url, "PAGE_LOCATION")
        require(self.rows==keys and not self.detached and not self.destroyed, "INVENTORY")
        self.session = self.attached[self.page]
