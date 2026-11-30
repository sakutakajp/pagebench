"""Observe known targets after irreversible grant revocation. Never issue a command here."""
from dataclasses import dataclass
from types import MappingProxyType

from authority import require
from owned import ident
from shutdown import TerminalSingle


@dataclass(frozen=True)
class ClosedTarget:
    kind: str
    url: str
    context: str | None
    session: str | None


def tab_presentation(data):
    required = {"tabStripIndex", "tabActive", "tabPinned"}
    return (isinstance(data, dict) and required <= data.keys() <= required | {"tabGroupId"}
            and type(data["tabStripIndex"]) is int and 0 <= data["tabStripIndex"] < 2**31
            and type(data["tabActive"]) is bool and type(data["tabPinned"]) is bool
            and ("tabGroupId" not in data or ident(data["tabGroupId"])))


class ProjectedSingle(TerminalSingle):
    def __init__(self, *args):
        super().__init__(*args)
        self.frozen = None
        self.cleared = set()
        self.terminal.update(lastInfoKind="NONE", infoObservations=0, infoRetirements=0)

    def call(self, method, params=None, session=None):
        if method == "Browser.close":
            a = self.owner
            require(self.frozen is None and self.close_phase is None and a.closing and a.granted
                    and not a.detached and not a.destroyed and set(self.direct) == a.created == set(a.rows),
                    "CLOSE_STATE")
            targets = {}
            for key, kind in a.rows.items():
                t = self.direct[key]
                sid = a.attached.get(key)
                ctx = None if kind == "browser" else a.context
                require(a.inspect(t) == (key, kind) and t.get("browserContextId") == ctx
                        and type(t.get("url")) is str and len(t["url"]) <= 8192
                        and t["attached"] is (kind in ("page", "browser_ui", "browser"))
                        and (sid is not None) == (kind in ("page", "browser_ui")), "CLOSE_STATE")
                if kind == "page":
                    require(key == a.page and sid == self.session and t["url"] == self.navigation, "CLOSE_STATE")
                if "embedderData" in t:
                    require(kind == "tab" and tab_presentation(t["embedderData"]), "CLOSE_STATE")
                targets[key] = ClosedTarget(kind, t["url"], ctx, sid)
            self.frozen = MappingProxyType(targets)
        value = super().call(method, params, session)
        if method == "Target.getTargetInfo" and not params and session is None:
            t = value["targetInfo"]
            self.direct[t["targetId"]] = t
        return value

    def root_event(self, method, params):
        if method != "Target.targetInfoChanged":
            return super().root_event(method, params)
        # read_close_packet has already proved this is a root event on the close pipe.
        if (self.close_phase not in ("WAIT_ACK", "DRAIN") or self.frozen is None
                or self.owner.granted or self.source is not None or self.pending):
            self.fail("INFO_STATE")
        self.terminal["lastInfoKind"] = "UNKNOWN"
        info = params.get("targetInfo")
        if set(params) != {"targetInfo"} or not isinstance(info, dict):
            self.fail("INFO_FIELDS")
        key = info.get("targetId")
        target = self.frozen.get(key) if ident(key) else None
        if target is None or key in self.owner.destroyed:
            self.fail("INFO_ID")
        kind = target.kind
        self.terminal["lastInfoKind"] = {"browser":"BROWSER", "browser_ui":"UI", "page":"PAGE", "tab":"TAB"}[kind]
        fields = {"targetId", "type", "attached", "title", "url", "canAccessOpener"}
        if target.context is not None:
            fields.add("browserContextId")
        if (not fields <= info.keys() <= fields | ({"embedderData"} if kind == "tab" else set())
                or info["canAccessOpener"] is not False or info["type"] != kind
                or info.get("browserContextId") != target.context):
            self.fail("INFO_AUTHORITY")
        if (not isinstance(info["title"], str) or len(info["title"]) > 8192
                or not isinstance(info["url"], str) or len(info["url"]) > 8192
                or ("embedderData" in info and not tab_presentation(info["embedderData"]))):
            self.fail("INFO_FIELDS")

        # A wrapper can lose its primary frame. For executable page/UI targets an
        # empty display URL also needs independent evidence of terminal retirement.
        url = info["url"]
        if key in self.cleared and url:
            self.fail("INFO_LOCATION")
        if url != target.url:
            retired = (target.session in self.inspector_ended or target.session in self.owner.detached
                       or (kind == "page" and self.frame_step == 2))
            if url or not (kind == "tab" or (kind in ("page", "browser_ui") and retired)):
                self.fail("INFO_LOCATION")
            self.cleared.add(key)

        attached = info["attached"]
        if type(attached) is not bool:
            self.fail("INFO_ATTACHMENT")
        if target.session is None:
            if attached != (kind == "browser"):
                self.fail("INFO_ATTACHMENT")
        elif attached:
            if key in self.info_unattached or target.session in self.owner.detached:
                self.fail("INFO_REATTACH")
        elif key not in self.info_unattached:
            # The inherited EOF gate still requires an independent root detach.
            self.info_unattached.add(key)
            self.terminal["infoRetirements"] += 1
        self.terminal["infoObservations"] += 1


class Probe(ProjectedSingle):
    role = "PROBE"


class Measure(ProjectedSingle):
    role = "MEASURE"
