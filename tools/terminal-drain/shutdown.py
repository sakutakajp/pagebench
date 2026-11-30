"""Consume the close command reply and terminal notifications up to actual pipe EOF."""
import json
from authority import require
from dispatcher import ASSETS
from owned import ident
from runtime import Stop
from single import Single


def nonfinite(_):
    raise ValueError()


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


class TerminalSingle(Single):
    def __init__(self, *args):
        super().__init__(*args)
        self.close_phase = None
        self.direct = {}
        self.probe_open = set()
        self.inspector_ended = set()
        self.info_unattached = set()
        self.frame_step = 0
        self.terminal = self.r["shutdown"] = dict(phase="OPEN", events=0, ack=False, eof=False,
                                                 domain="NONE", owner="NONE", reason="NONE")

    def network_event(self, method, params, session):
        super().network_event(method, params, session)
        if self.role == "PROBE":
            rid = params.get("requestId")
            if method == "Network.requestWillBeSent":
                require(ident(rid) and rid not in self.probe_open and len(self.probe_open) < 400, "PROBE_NETWORK")
                self.probe_open.add(rid)
            elif method in ("Network.loadingFinished", "Network.loadingFailed"):
                require(method == "Network.loadingFinished" and rid in self.probe_open, "PROBE_NETWORK")
                self.probe_open.remove(rid)

    def call(self, method, params=None, session=None):
        if method != "Browser.close":
            value = super().call(method, params, session)
            if method == "Target.getTargetInfo" and params and "targetId" in params and session is None:
                self.direct[params["targetId"]] = value["targetInfo"]
            return value
        require(session is None and params is None and self.owner.closing and self.close_phase is None, "CLOSE_STATE")
        # No observer is detached or disabled. A late operation cannot enter the broker.
        require(self.owner.granted and self.source is None and not self.pending and not self.probe_open
                and not any(self.r["paths"].values()), "CLOSE_UNSETTLED")
        if self.role == "PROBE":
            require(self.r["renderer_sandbox"] and not self.issued and not self.handles, "CLOSE_UNSETTLED")
        else:
            require(self.r["source_closed"] and self.r["source_removed"] and self.trace_phase == "SEALED"
                    and self.r["finished"] == self.r["acks"] == self.r["terminals"] == 5, "CLOSE_UNSETTLED")
        self.owner.granted = False
        self.close_phase = self.terminal["phase"] = "WAIT_ACK"
        self.close_id = super().send(method, {})
        while not self.terminal["ack"]:
            self.read_close_packet()
        return {}

    def send(self, method, params, session=None):
        require(self.close_phase is None, "CLOSE_STATE")
        return super().send(method, params, session)

    def fail(self, reason):
        self.terminal["reason"] = reason
        raise Stop("CLOSE_EVENT")

    def read_close_packet(self):
        self.terminal.update(domain="WIRE", owner="UNKNOWN")
        try:
            data = self.frame(b"\0", 1048576)
        except Stop as exc:
            if str(exc) == "UNIT_OR_BROWSER_EXIT" and not self.buf and self.close_phase == "DRAIN":
                if (any(self.owner.attached[k] not in self.owner.detached for k in self.info_unattached)
                        or (self.frame_step == 1 and self.session not in self.owner.detached)):
                    self.fail("INCOMPLETE")
                self.close_phase = self.terminal["phase"] = "EOF"
                self.terminal.update(eof=True, domain="NONE", owner="NONE")
                return
            self.fail("PIPE_END" if str(exc) == "UNIT_OR_BROWSER_EXIT" else "PIPE_BOUND")
        try:
            packet = json.loads(data, object_pairs_hook=unique, parse_constant=nonfinite)
        except (ValueError, UnicodeError, RecursionError):
            self.fail("FORMAT")
        if not isinstance(packet, dict):
            self.fail("FORMAT")
        if "id" in packet:
            if (self.close_phase != "WAIT_ACK" or set(packet) != {"id", "result"} or
                    type(packet["id"]) is not int or packet["id"] != self.close_id or packet["result"] != {}):
                self.fail("REPLY")
            self.close_phase = self.terminal["phase"] = "DRAIN"
            self.terminal["ack"] = True
            return
        self.terminal["events"] += 1
        method, p, sender = (packet.get(k) for k in ("method", "params", "sessionId"))
        if not isinstance(method, str):
            self.fail("FORMAT")
        domain = method.partition(".")[0]
        self.terminal["domain"] = domain.upper() if domain in (
            "Inspector", "Page", "Target", "Network", "Fetch", "Tracing", "Runtime", "DOM", "CSS") else "OTHER"
        owner = next((k for k, sid in self.owner.attached.items() if sid == sender), None)
        kind = self.owner.rows.get(owner)
        self.terminal["owner"] = "ROOT" if "sessionId" not in packet else {"page":"PAGE", "browser_ui":"UI"}.get(kind, "UNKNOWN")
        if domain in ("Network", "Fetch"):
            # An incoming pause is already blocked. Never send a command or start a source here.
            item = p.get("request", p.get("response")) if isinstance(p, dict) else None
            url = item.get("url") if isinstance(item, dict) else None
            self.r["paths"]["fixed" if isinstance(url, str) and url in ASSETS else "redacted" if url else "missing"] += 1
            if method == "Fetch.requestPaused":
                self.r["pauses"] += 1
            self.fail("NETWORK")
        if self.terminal["events"] > 32:
            self.fail("BOUND")
        if (not isinstance(p, dict) or ("sessionId" in packet and not ident(sender)) or
                set(packet) - {"method", "params", "sessionId"}):
            self.fail("FORMAT")
        if sender is None:
            self.root_event(method, p)
            return
        if not owner or sender in self.owner.detached or owner in self.owner.destroyed or owner in self.info_unattached:
            self.fail("OWNER")
        if sender in self.inspector_ended:
            self.fail("ORDER")
        if method == "Inspector.detached":
            if p != {"reason":"Render process gone."}:
                self.fail("INSPECTOR")
            self.inspector_ended.add(sender)
            return
        if method in ("Page.frameSubtreeWillBeDetached", "Page.frameDetached"):
            if kind != "page" or p.get("frameId") != self.frame_key:
                self.fail("FRAME")
            if method == "Page.frameSubtreeWillBeDetached" and self.frame_step == 0 and set(p) == {"frameId"}:
                self.frame_step = 1
                return
            if method == "Page.frameDetached" and self.frame_step == 1 and p == {"frameId":self.frame_key, "reason":"remove"}:
                self.frame_step = 2
                return
            self.fail("ORDER")
        self.fail("ACTIVITY")

    def root_event(self, method, p):
        a = self.owner
        if method == "Target.detachedFromTarget":
            sid = p.get("sessionId")
            key = next((k for k, v in a.attached.items() if v == sid), None)
            if (key is None or sid in a.detached or key in a.destroyed or set(p) - {"sessionId", "targetId"}
                    or p.get("targetId", key) != key):
                self.fail("DETACH")
            a.detached.add(sid)
        elif method == "Target.targetDestroyed":
            key = p.get("targetId")
            if (set(p) != {"targetId"} or not ident(key) or key == a.root or key not in a.created or key in a.destroyed
                    or (key in a.attached and a.attached[key] not in a.detached)):
                self.fail("DESTROY")
            a.destroyed.add(key)
        elif method == "Target.targetInfoChanged":
            t = p.get("targetInfo")
            key = t.get("targetId") if isinstance(t, dict) else None
            if (set(p) != {"targetInfo"} or not ident(key) or key not in a.attached or key in a.destroyed
                    or key in self.info_unattached or key not in self.direct or t.get("attached") is not False
                    or self.direct[key].get("attached") is not True
                    or json.dumps(t, sort_keys=True) != json.dumps({**self.direct[key], "attached":False}, sort_keys=True)):
                self.fail("INFO")
            self.info_unattached.add(key)
        else:
            self.fail("ACTIVITY")

    def drain(self):
        require(self.close_phase == "DRAIN" and self.r["clean_protocol"], "CLOSE_STATE")
        while self.close_phase != "EOF":
            self.read_close_packet()

    def ended(self):
        return self.terminal["eof"] and self.terminal["ack"] and super().ended()


class Probe(TerminalSingle):
    role = "PROBE"


class Measure(TerminalSingle):
    role = "MEASURE"
