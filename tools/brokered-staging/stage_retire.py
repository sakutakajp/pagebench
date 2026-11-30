"""Scope the publication's context retirement to a reconciled variable-size page."""
from retire import Measure as ClosedMeasure
from authority import require
from owned import ALL,ident
from protocol import Wire

class Measure(ClosedMeasure):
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
                    == self.r["terminals"] == self.r["pauses"] and 1 <= self.r["pauses"] <= 400, "CLOSE_UNSETTLED")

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
