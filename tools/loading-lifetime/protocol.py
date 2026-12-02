"""Fixed Chrome internal sandbox page, followed by a closed in-memory fixture."""
import json
import os
import select
import time
from urllib.parse import quote

from runtime import Stop

DENIED = "https://pagebench-canary.invalid/denied-image"
FIXTURE = "data:text/html;charset=utf-8," + quote(
    '<!doctype html><meta charset=utf-8><style>#fixed{width:47px}</style>'
    '<p id=fixed>PAGEBENCH</p><img src="' + DENIED + '">', safe="")
SANDBOX = """(() => {
 const row = n => {const rows=[...document.querySelectorAll('tr')];
 const r=rows.find(r=>r.cells[0]?.textContent.trim()===n);return r?.cells[1]?.textContent.trim();};
 return location.href==='chrome://sandbox/' && row('Layer 1 Sandbox')==='Namespace' &&
 document.querySelector('#evaluation')?.textContent.trim()==='You are adequately sandboxed.' &&
 ['PID namespaces','Network namespaces','Seccomp-BPF sandbox','Seccomp-BPF sandbox supports TSYNC']
 .every(n=>row(n)==='Yes');
})()"""
RENDER = """(() => {const e=document.querySelector('#fixed');return location.protocol==='data:' &&
 e?.textContent==='PAGEBENCH' && e.getBoundingClientRect().width===47;})()"""


class Wire:
    expected_product = "Chrome/158.0.8127.36"
    def __init__(self, child, receipt):
        self.child = child
        self.r = receipt
        self.buf = bytearray()
        self.seq = 0
        self.session = None
        self.acks = {}
        self.network = {}
        self.binding = {}
        self.frame_id = self.loader_id = None
        self.pauses = set()
        self.deadline = time.monotonic() + 35

    def frame(self, delimiter, cap):
        while True:
            pos = self.buf.find(delimiter)
            if pos > cap or (pos < 0 and len(self.buf) > cap):
                raise Stop("PIPE_LIMIT")
            if pos >= 0:
                data = bytes(self.buf[:pos])
                del self.buf[:pos + 1]
                return data
            wait = self.deadline - time.monotonic()
            if wait <= 0 or not select.select([self.child.stdout], [], [], wait)[0]:
                raise Stop("PIPE_TIMEOUT")
            data = os.read(self.child.stdout.fileno(), 65536)
            if not data:
                raise Stop("UNIT_OR_BROWSER_EXIT")
            self.buf.extend(data)

    def send(self, method, params, session=None):
        budget = getattr(self, "command_budget", None)
        if budget is not None:
            budget.reserve(self, method, params, session)
        elif self.seq >= 400:
            raise Stop("COMMAND_LIMIT")
        self.seq += 1
        packet = {"id": self.seq, "method": method, "params": params}
        if session:
            packet["sessionId"] = session
        self.child.stdin.write(json.dumps(packet).encode()+b"\0")
        self.child.stdin.flush()
        return self.seq

    def event(self, method, p, session):
        if method == "Fetch.requestPaused":
            self.r["cdp_denied"] += 1
            req, handle, net = p.get("request", {}), p.get("requestId"), p.get("networkId")
            label = "fixed" if req.get("url") == DENIED else "redacted" if req.get("url") else "missing"
            self.r["paths"][label] += 1
            if self.r["cdp_denied"] > 400 or not isinstance(handle,str) or not handle or handle in self.pauses:
                raise Stop("PAUSE_BOUNDARY")
            self.pauses.add(handle)
            ack = self.send("Fetch.failRequest", {"requestId": handle, "errorReason": "BlockedByClient"}, session)
            self.acks[ack] = session
            if (not self.session or session != self.session or self.r["phase"] != "FIXTURE" or
                    label != "fixed" or req.get("method") != "GET" or p.get("resourceType") != "Image"
                    or not net or self.r["cdp_denied"] != 1):
                raise Stop("UNEXPECTED_REQUEST")
            self.binding["pause_frame"] = p.get("frameId")
            self.network.setdefault(net, set()).add("pause")
        elif method == "Network.requestWillBeSent":
            req = p.get("request", {})
            if str(req.get("url","")).startswith(("http://","https://")):
                self.r["observed_http"] += 1
                self.r["observed_paths"]["fixed" if req["url"]==DENIED else "redacted"] += 1
                if (req["url"] != DENIED or session != self.session or self.r["phase"] != "FIXTURE"
                        or self.r["observed_http"] != 1 or p.get("redirectResponse") or not p.get("requestId")
                        or req.get("method")!="GET" or p.get("type")!="Image"):
                    raise Stop("OBSERVATION_GAP")
                self.binding["issue_frame"] = p.get("frameId")
                self.binding["loader"] = p.get("loaderId")
                self.network.setdefault(p["requestId"],set()).add("issued")
        elif method == "Network.loadingFailed":
            net = p.get("requestId")
            if net in self.network and session == self.session:
                if p.get("type") != "Image" or p.get("errorText") != "net::ERR_BLOCKED_BY_CLIENT":
                    raise Stop("TERMINAL")
                self.network[net].add("failed")
        elif method == "Network.responseReceived" and (p.get("requestId") in self.network or
                str(p.get("response",{}).get("url","")).startswith(("http://","https://"))):
            raise Stop("UNEXPECTED_RESPONSE")
        elif method == "Network.loadingFinished" and p.get("requestId") in self.network:
            raise Stop("UNEXPECTED_RESPONSE")
        elif method == "Target.targetCreated":
            if p["targetInfo"]["type"] == "page":
                self.r["page_targets"] += 1
                if self.r["page_targets"] > 1:
                    raise Stop("TARGET_COUNT")
            else:
                raise Stop("TARGET_TYPE")

    def call(self, method, params=None, session=None):
        expected = self.send(method, params or {}, session)
        while True:
            packet = json.loads(self.frame(b"\0",1048576))
            ident = packet.get("id")
            if ident in self.acks:
                if packet.get("sessionId") != self.acks.pop(ident) or packet.get("result") != {}:
                    raise Stop("ABORT_ACK")
                self.r["abort_acks"] += 1
            elif ident == expected:
                if "error" in packet or packet.get("sessionId") != session:
                    raise Stop("CDP_COMMAND")
                return packet["result"]
            elif ident is not None:
                raise Stop("CDP_BINDING")
            else:
                self.event(packet.get("method"),packet.get("params",{}),packet.get("sessionId"))

    def until(self, expr, terminal=False):
        for _ in range(50):
            result = self.call("Runtime.evaluate", {"expression": expr, "returnByValue":True}, self.session)
            if (not result.get("exceptionDetails") and result.get("result",{}).get("value") is True and
                    (not terminal or self.ended())):
                return
            time.sleep(.08)
        raise Stop("FIXTURE_CHECK" if terminal else "CHROME_SANDBOX")

    def ended(self):
        return (self.r["observed_http"] == self.r["cdp_denied"] == self.r["abort_acks"] == 1 and
                list(self.network.values()) == [{"issued","pause","failed"}] and not self.acks and
                self.frame_id and self.loader_id and self.binding == {"pause_frame":self.frame_id,
                "issue_frame":self.frame_id,"loader":self.loader_id} and
                self.r["paths"] == {"fixed":1,"redacted":0,"missing":0})

    def exercise(self):
        result = self.call("Browser.getVersion")
        version = result.get("product","")
        if version != self.expected_product:
            raise Stop("VERSION")
        self.r["chrome"] = version
        self.call("Target.setDiscoverTargets", {"discover":True,"filter":[{"type":"browser","exclude":True},{"type":"tab","exclude":True},{}]})
        target = self.call("Target.createTarget",{"url":"about:blank"})["targetId"]
        self.session = self.call("Target.attachToTarget",{"targetId":target,"flatten":True})["sessionId"]
        self.call("Network.enable",session=self.session)
        self.call("Fetch.enable",{"patterns":[{"urlPattern":scheme+"://*","requestStage":"Request"}
                                               for scheme in ("http","https")]},self.session)
        self.r["phase"] = "SANDBOX"
        self.call("Page.navigate",{"url":"chrome://sandbox/"},self.session)
        self.until(SANDBOX)
        self.r["renderer_sandbox"] = True
        self.r["phase"] = "FIXTURE"
        nav=self.call("Page.navigate",{"url":FIXTURE},self.session)
        self.frame_id,self.loader_id=nav.get("frameId"),nav.get("loaderId")
        if "errorText" in nav or not self.frame_id or not self.loader_id: raise Stop("CDP_BINDING")
        self.until(RENDER,terminal=True)
        self.r["rendered"] = True
        self.r["terminal_verified"] = True
        self.call("Browser.close")
        if not self.ended() or self.r["page_targets"] != 1:
            raise Stop("FINAL_COVERAGE")

    def drain(self):
        # Consume trailing events up to the real pipe EOF. Truncated frames and
        # unresolved HTTP observations cannot convert to a complete fixture.
        while True:
            try:
                packet = json.loads(self.frame(b"\0",1048576))
            except Stop as exc:
                if str(exc)=="UNIT_OR_BROWSER_EXIT" and not self.buf:
                    return
                raise
            if "id" in packet:
                raise Stop("CDP_BINDING")
            self.event(packet.get("method"),packet.get("params",{}),packet.get("sessionId"))
