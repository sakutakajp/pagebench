"""Closed measurement only. Pair independently checked browser events before the source RPC."""
import base64
from dataclasses import dataclass
import time

from dispatcher import ASSETS, BASE, DOC
from owned import ident
from retire import Measure as RetiredMeasure
from runtime import Stop

KINDS = {DOC: "DOCUMENT", BASE+"/fixture.css": "STYLE", BASE+"/fixture.js": "SCRIPT",
         BASE+"/font-a.ttf": "FONT", BASE+"/closed-prefetch.txt": "PREFETCH"}
TYPES = {"DOCUMENT": ("Document",), "STYLE": ("Stylesheet",), "SCRIPT": ("Script",),
         "FONT": ("Font",), "PREFETCH": ("Fetch","Other","Prefetch")}
assert set(KINDS) == ASSETS
FORBIDDEN = {"cookie", "cookie2", "authorization", "proxy-authorization", "content-length",
             "transfer-encoding", "x-api-key", "x-goog-api-key"}
PAIR_SECONDS = 4

def kind_of(event):
    r = event.get("request")
    u = r.get("url") if isinstance(r, dict) else None
    return KINDS.get(u, "OTHER") if isinstance(u, str) else "OTHER"

@dataclass
class Half:
    expires: float
    kind: str
    binding: tuple
    pause: dict | None  # The Network half has already passed the original START checks.


class Measure(RetiredMeasure):
    def __init__(self, *args):
        super().__init__(*args)
        self.halves = {}
        self.matched = {}
        self.completed = set()
        self.disposed = set()
        self.observation = ("NONE","UNKNOWN","UNKNOWN")
        self.correlation = self.terminal["pauseBinding"] = dict(
            first="NONE", kind="NONE", side="NONE", networkId="UNKNOWN", frame="UNKNOWN", earlyPauses=0, earlyStarts=0, peakWaiting=0,
            paired=0, fulfilled=0, fulfillAck=0, failSent=0, failWriteUncertain=0, failAck="NOT_SENT")

    def fault(self, reason, kind):
        if self.correlation["first"] == "NONE":
            side, network, frame = self.observation
            self.correlation.update(first=reason, kind=kind, side=side, networkId=network, frame=frame)
        raise Stop("PAUSE_BIND")

    def expire(self):
        for half in self.halves.values():
            if time.monotonic() >= half.expires:
                self.observation = ("PAUSE" if half.pause else "START", "WAITING", "BOUND")
                self.fault("ISSUE_PENDING_TIMEOUT" if half.pause is not None else "PAUSE_PENDING_TIMEOUT", half.kind)

    def frame(self, delimiter, cap):
        if not self.halves:
            return super().frame(delimiter, cap)
        self.expire()
        saved = self.deadline
        self.deadline = min(saved, *(h.expires for h in self.halves.values()))
        try:
            raw = super().frame(delimiter, cap)
            self.expire()
            return raw
        except Stop:
            self.expire()
            raise
        finally:
            self.deadline = saved

    def reject_pause(self, p, sender):
        kind = kind_of(p)
        req = p.get("request")
        url = req.get("url") if isinstance(req, dict) else None
        self.r["paths"]["fixed" if kind != "OTHER" else "redacted" if url else "missing"] += 1
        handle = p.get("requestId")
        if (sender == self.session and self.owner.granted and not self.owner.closing and
                ident(handle) and handle not in self.disposed):
            self.disposed.add(handle)  # Never repeat even if the pipe write is ambiguous.
            self.correlation["failAck"] = "UNOBSERVED"
            try:
                self.send("Fetch.failRequest", {"requestId":handle,"errorReason":"BlockedByClient"}, sender)
            except (Stop, OSError):
                self.correlation["failWriteUncertain"] += 1
                raise
            self.r["cdp_denied"] += 1
            self.correlation["failSent"] += 1

    def event(self, method, p, sender):
        if method != "Fetch.requestPaused":
            return super().event(method, p, sender)  # Preserve the original Lighthouse log.
        self.r["pauses"] += 1
        try:
            self.half(p, sender, pause=True)
        except (Stop, KeyError, TypeError, ValueError, OSError):
            self.reject_pause(p, sender)
            raise

    def collect(self):
        try:
            super().collect()
            if self.halves:
                half = next(iter(self.halves.values()))
                self.fault("INCOMPLETE", half.kind)
        finally:
            # The source is already closed by Single.collect. Revoke retained
            # pauses without ever reading a source or resuming a request.
            held, self.halves = self.halves, {}
            for h in held.values():
                if h.pause is None:
                    self.r["paths"]["fixed"] += 1
                else:
                    try:
                        self.reject_pause(h.pause, h.binding[0])
                    except (Stop, OSError):
                        # The parent exception already rejects this run. Keep
                        # accounting for every other retained notification.
                        pass

    def pump(self, expected=None, owner=None):
        before = len(self.pending)
        result = super().pump(expected, owner)
        if len(self.pending) < before:
            self.correlation["fulfillAck"] += 1
        return result

    def network_event(self, method, p, sender):
        if method == "Network.requestWillBeSent":
            return self.half(p, sender, pause=False)
        if method in ("Network.responseReceived","Network.loadingFinished","Network.loadingFailed"):
            n = p.get("requestId")
            if not ident(n) or n not in self.matched:
                half = self.halves.get(n) if ident(n) else None
                self.observation = ("TERMINAL", "WAITING" if half else "UNMATCHED", "UNKNOWN")
                self.fault("TERMINAL_UNPAIRED", half.kind if half else "OTHER")
        super().network_event(method, p, sender)
        if method == "Network.loadingFinished":
            self.completed.add(p["requestId"])

    def half(self, p, sender, *, pause):
        self.expire()
        k = kind_of(p)
        n = p.get("networkId" if pause else "requestId")
        fid = p.get("frameId")
        state = "ABSENT" if n is None else "INVALID" if not ident(n) else (
            "MATCHED" if n in self.matched else "WAITING" if n in self.halves else "UNMATCHED")
        self.observation = ("PAUSE" if pause else "START", state,
                            "ABSENT" if fid is None else "BOUND" if fid == self.frame_key else "OTHER")
        if pause and self.r["pauses"] > 400:
            self.fault("PAUSE_LIMIT", k)
        if (not self.owner.granted or self.owner.closing or self.source is None or
                self.navigation != DOC or sender != self.session or not ident(sender)):
            self.fault("OWNER", k)
        if not ident(self.frame_key) or p.get("frameId") != self.frame_key:
            self.fault("FRAME", k)
        if not ident(n):
            self.fault("ID_ABSENT" if n is None else "ID_INVALID", k)
        if n in self.matched or (not pause and n in self.issued):
            self.fault("ID_REUSE", k)
        if not ident(self.loader) or (not pause and p.get("loaderId") != self.loader):
            self.fault("LOADER", k)
        request = p.get("request")
        if (k == "OTHER" or request.get("method") != "GET" or not isinstance(request.get("headers"),dict)
                or any(name.lower() in FORBIDDEN for name in request["headers"])
                or request.get("hasPostData") or "postData" in request or "postDataEntries" in request
                or any(key in p for key in ("redirectResponse","redirectedRequestId","responseStatusCode",
                                            "responseErrorReason","responseHeaders","responseStatusText"))
                or p.get("redirectHasExtraInfo") or (not pause and k != "DOCUMENT" and p.get("documentURL") != DOC)):
            self.fault("REQUEST_POLICY", k)
        if (pause or "type" in p) and p.get("resourceType" if pause else "type") not in TYPES[k]:
            self.fault("RESOURCE_TYPE", k)
        if pause:
            h = p.get("requestId")
            if not ident(h) or h in self.disposed or any(v.pause and v.pause["requestId"] == h for v in self.halves.values()):
                self.fault("HANDLE", k)
        other = self.halves.get(n)
        binding = (sender,self.frame_key,self.loader)
        if other and other.binding != binding:
            self.fault("BINDING_CHANGED", k)
        if other and (other.kind != k or (other.pause is not None) == pause):
            self.fault("PAIR_CONFLICT", k)
        if not other:
            unacked = {handle for handle,_ in self.pending.values()}
            active = sum(nid not in self.completed or handle in unacked for nid,handle in self.matched.items())
            if len(self.halves) + active >= 6:
                self.fault("INFLIGHT_LIMIT", k)
        if not pause:
            if len(self.issued) >= 400:
                self.fault("ISSUE_LIMIT", k)
            super().network_event("Network.requestWillBeSent", p, sender)
        if other is None:
            self.halves[n] = Half(time.monotonic()+PAIR_SECONDS, k, binding, p if pause else None)
            self.correlation["earlyPauses" if pause else "earlyStarts"] += 1
            self.correlation["peakWaiting"] = max(self.correlation["peakWaiting"],len(self.halves))
            return
        event = p if pause else other.pause
        handle = event["requestId"]
        self.expire()
        self.correlation["paired"] += 1
        # The existing private broker independently checks BOTH halves again
        # before its sole source read, including purpose, exact route and loader.
        started = time.monotonic_ns()
        try:
            params = self.source.rpc("PAUSE", event).get("params")
        except Stop:
            self.fault("BROKER_POLICY", k)
        self.source_ns += time.monotonic_ns()-started
        if not isinstance(params,dict) or params.get("requestId") != handle or params.get("responseCode") != 200:
            self.fault("BROKER_REPLY", k)
        self.delivered_bytes += len(base64.b64decode(params["body"],validate=True))
        self.handles.add(handle)
        self.disposed.add(handle)
        self.matched[n] = handle
        del self.halves[n]
        submitted = time.monotonic_ns()
        command = self.send("Fetch.fulfillRequest",params,sender)
        self.pending[command] = (handle,submitted)
        self.correlation["fulfilled"] += 1
