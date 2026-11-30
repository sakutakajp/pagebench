"""Dispose the single settled context under continuous discovery, then close its browser."""
import json

from authority import require
from owned import ALL, ident
from protocol import Wire
from runtime import Stop
from shutdown import TerminalSingle, nonfinite, unique


class RetiringSingle(TerminalSingle):
    def __init__(self, *args):
        super().__init__(*args)
        self.default = None
        self.terminal.update(disposeAck=False, detaches=0, destructions=0, observations=0,
                             contextsEmpty=False, inventoryEmpty=False, rootSelf=False)

    def call(self, method, params=None, session=None):
        require(self.close_phase is None, "CLOSE_STATE")
        if method == "Browser.close":
            require(params is None and session is None, "CLOSE_STATE")
            return self.retire()
        result = super().call(method, params, session)
        if method == "Target.getBrowserContexts" and session is None:
            default = result.get("defaultBrowserContextId")
            require(ident(default) and self.default in (None, default), "CONTEXT")
            self.default = default
        elif method == "Target.getTargetInfo" and not params and session is None:
            root = result["targetInfo"]
            self.direct[root["targetId"]] = root
        return result

    def retire(self):
        a = self.owner
        require(a.closing and a.granted and self.r["page_bound"] and not a.creating and
                not a.detached and not a.destroyed and set(self.direct) == a.created == set(a.rows)
                and a.rows.get(a.root) == "browser" and a.rows.get(a.page) == "page"
                and a.attached.get(a.page) == self.session == a.session and ident(self.default)
                and ident(a.context) and a.context != self.default, "CLOSE_STATE")
        for key, info in self.direct.items():
            kind = a.rows[key]
            require(a.inspect(info) == (key, kind) and info["attached"] is (kind != "tab")
                    and (key in a.attached) == (kind in ("page", "browser_ui")), "CLOSE_STATE")
        require(self.direct[a.page].get("url") == self.navigation and
                self.source is None and not self.pending and not self.probe_open
                and not any(self.r["paths"].values()), "CLOSE_UNSETTLED")
        if self.role == "PROBE":
            require(self.r["renderer_sandbox"] and not self.handles and not self.issued, "CLOSE_UNSETTLED")
        else:
            require(self.role == "MEASURE" and self.r["source_closed"] and self.r["source_removed"]
                    and self.trace_phase == "SEALED" and self.r["finished"] == self.r["acks"]
                    == self.r["terminals"] == 5, "CLOSE_UNSETTLED")

        # Only the fixed root commands below can be sent after this line.
        a.granted = False
        self.phase("DISPOSE")
        reply = self.root_reply("Target.disposeBrowserContext", {"browserContextId": a.context})
        if reply != {}:
            self.fail("DISPOSE_REPLY")
        self.terminal["disposeAck"] = True
        self.phase("RETIRE")
        remaining = a.created - {a.root}
        while a.destroyed != remaining or a.detached != set(a.attached.values()):
            self.read_close_packet()

        self.phase("CONTEXTS")
        reply = self.root_reply("Target.getBrowserContexts", {})
        if reply != {"browserContextIds": [], "defaultBrowserContextId": self.default}:
            self.fail("CONTEXT_READBACK")
        self.terminal["contextsEmpty"] = True
        self.phase("INVENTORY")
        reply = self.root_reply("Target.getTargets", {"filter": ALL})
        rows = reply.get("targetInfos")
        if set(reply) != {"targetInfos"} or not isinstance(rows, list) or len(rows) > 1:
            self.fail("INVENTORY_READBACK")
        if rows and not self.is_root(rows[0]):
            self.fail("INVENTORY_READBACK")
        self.terminal["inventoryEmpty"] = True
        self.phase("ROOT_SELF")
        reply = self.root_reply("Target.getTargetInfo", {})
        if set(reply) != {"targetInfo"} or not self.is_root(reply["targetInfo"]):
            self.fail("ROOT_READBACK")
        self.terminal["rootSelf"] = True
        self.phase("WAIT_ACK")
        self.close_id = Wire.send(self, "Browser.close", {})
        while not self.terminal["ack"]:
            self.read_close_packet()
        return {}

    def ended(self):
        required = ("disposeAck", "contextsEmpty", "inventoryEmpty", "rootSelf")
        return (all(self.terminal[k] for k in required) and not self.owner.granted
                and self.source is None and super().ended())

    def phase(self, phase):
        self.close_phase = self.terminal["phase"] = phase

    def is_root(self, info):
        try:
            return (isinstance(info, dict) and info.get("targetId") == self.owner.root
                    and self.owner.inspect(info) == (self.owner.root, "browser"))
        except Stop:
            return False

    def root_reply(self, method, params):
        a = self.owner
        operations = {"DISPOSE": ("Target.disposeBrowserContext", {"browserContextId": a.context}),
                      "CONTEXTS": ("Target.getBrowserContexts", {}),
                      "INVENTORY": ("Target.getTargets", {"filter": ALL}),
                      "ROOT_SELF": ("Target.getTargetInfo", {})}
        require(not a.granted and self.source is None and operations.get(self.close_phase) == (method, params),
                "CLOSE_STATE")
        expected = Wire.send(self, method, params)
        while True:
            try:
                raw = self.frame(b"\0", 1048576)
            except Stop as exc:
                self.fail("PIPE_END" if str(exc) == "UNIT_OR_BROWSER_EXIT" else "PIPE_BOUND")
            try:
                packet = json.loads(raw, object_pairs_hook=unique, parse_constant=nonfinite)
            except (ValueError, UnicodeError, RecursionError):
                self.fail("FORMAT")
            if not isinstance(packet, dict):
                self.fail("FORMAT")
            if "id" in packet:
                if (set(packet) != {"id", "result"} or type(packet["id"]) is not int
                        or packet["id"] != expected or not isinstance(packet["result"], dict)):
                    self.fail("REPLY")
                return packet["result"]
            # Dispatch this complete frame through the very same terminal event
            # reader used during Browser.close. It consumes it before reading more.
            self.buf[:0] = raw + b"\0"
            self.read_close_packet()

    def root_event(self, method, params):
        a = self.owner
        if method == "Target.targetInfoChanged":
            info = params.get("targetInfo")
            if (a.granted or self.source is not None or not isinstance(info, dict)
                    or set(params) != {"targetInfo"} or not ident(info.get("targetId"))
                    or info["targetId"] not in a.created - a.destroyed):
                self.fail("INFO_ID")
            # This pipe is the only client. Target lifetime is independently
            # accounted by explicit events and readbacks. Metadata has no rights.
            if (not all(isinstance(info.get(k), str) for k in ("type", "title", "url"))
                    or type(info.get("attached")) is not bool):
                self.fail("INFO_FIELDS")
            self.terminal["observations"] += 1
            return
        super().root_event(method, params)
        self.terminal["detaches"] = len(a.detached)
        self.terminal["destructions"] = len(a.destroyed)


class Probe(RetiringSingle):
    role = "PROBE"


class Measure(RetiringSingle):
    role = "MEASURE"
