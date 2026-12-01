"""Finite CDP accounting. The existing command, target and transport guards run first."""
import base64
import binascii
import time

from runtime import Stop

MAX_READS = 480
CHUNK = 131072
MAX_BYTES = 30 * 1024 * 1024


class CommandBudget:
    def __init__(self, tally):
        self.counts = tally["commandBudget"] = dict(ordinary=0, fulfill=0, read=0, close=0,
                                                    traceBytes=0, firstFault=None)
        self.delivered = set()
        self.state = "UNOPENED"
        self.handle = None
        self.ticket = None

    def reject(self, label, reason="COMMAND_LIMIT"):
        if self.counts["firstFault"] is None:
            self.counts["firstFault"] = label
        raise Stop(reason)

    def owner(self, w, session):
        return (w.role == "MEASURE" and w.owner.granted and not w.owner.closing
                and w.close_phase is None and not w.cut and w.source is not None
                and session and session == w.session == w.owner.session)

    def reserve(self, w, method, params, session):
        if method == "Fetch.fulfillRequest":
            h = params.get("requestId")
            n = w.handle_ids.get(h)
            rec = w.resources.get(n, {})
            if not (self.owner(w, session) and w.tally["stage"] == "NAVIGATION"
                    and w.trace_phase == "ACTIVE" and params is getattr(w, "_delivery_packet", None)
                    and n in w.active and rec.get("handle") == h and rec.get("network") == n
                    and h in w.broker_replies and h in w.closed_dispatch and not rec.get("ack")):
                self.reject("DELIVERY_BIND", "COMMAND_OWNER")
            if h in self.delivered or len(self.delivered) >= 400:
                self.reject("DELIVERY_LIMIT")
            self.delivered.add(h)
            self.counts["fulfill"] += 1
        elif method in ("IO.read", "IO.close"):
            ticket = self.ticket
            if not (ticket and method == ticket[0] and params is ticket[1]
                    and self.owner(w, session) and w.tally["stage"] == "TRACE"
                    and w.trace_phase == "ENDING" and params.get("handle") == self.handle == w.stream):
                self.reject("STREAM_BIND", "TRACE_STREAM")
            if method == "IO.read":
                expected = {"handle": self.handle, "size": self.read_size(w)}
                valid = self.state == "READING"
            else:
                expected = {"handle": self.handle}
                valid = self.state == "EOF"
            if not valid or params != expected:
                self.reject("STREAM_ORDER_OR_PARAMS", "TRACE_STREAM")
            if time.monotonic() >= w.deadline:
                self.reject("STREAM_DEADLINE", "PIPE_TIMEOUT")
            self.ticket = None
            lane = "read" if method == "IO.read" else "close"
            if self.counts[lane] >= (MAX_READS if lane == "read" else 1):
                self.reject("STREAM_COMMAND_LIMIT")
            self.counts[lane] += 1
        else:
            if self.counts["ordinary"] >= 400:
                self.reject("ORDINARY_LIMIT")
            self.counts["ordinary"] += 1

    def command(self, w, method, params):
        self.ticket = (method, params)
        try:
            result = w.call(method, params, w.session)
            if self.ticket is not None:
                self.reject("STREAM_UNSENT", "TRACE_STREAM")
            return result
        finally:
            self.ticket = None

    def read_size(self, w):
        return 64 if w.fixture_burst and self.counts["read"] < 400 else CHUNK

    def read_trace(self, w):
        if self.state != "UNOPENED" or not w.stream or not self.owner(w, w.session):
            self.reject("STREAM_REUSE_OR_OWNER", "TRACE_STREAM")
        self.state = "READING"
        self.handle = w.stream  # supplied by the unique owned lossless tracingComplete event
        try:
            return self.drain(w)
        finally:
            self.state = "RETIRED"

    def drain(self, w):
        buf = bytearray()
        for _ in range(MAX_READS):
            # Exercise wire ids beyond 400 on the real, closed fourth fixture only.
            size = self.read_size(w)
            reply = self.command(w, "IO.read", {"handle": self.handle, "size": size})
            if (not isinstance(reply, dict) or not isinstance(reply.get("data"), str)
                    or type(reply.get("base64Encoded", False)) is not bool
                    or type(reply.get("eof", False)) is not bool):
                self.reject("STREAM_REPLY", "TRACE_STREAM")
            data = reply["data"]
            encoded = reply.get("base64Encoded", False)
            if len(data) > (4 * ((size + 2) // 3) if encoded else size):
                self.reject("STREAM_CHUNK", "TRACE_LIMIT")
            try:
                piece = base64.b64decode(data, validate=True) if encoded else data.encode()
            except (ValueError, UnicodeError, binascii.Error):
                self.reject("STREAM_ENCODING", "TRACE_STREAM")
            if len(piece) > size or len(buf) + len(piece) > MAX_BYTES:
                self.reject("STREAM_BYTES", "TRACE_LIMIT")
            eof = reply.get("eof", False)
            if not piece and not eof:
                self.reject("STREAM_EMPTY", "TRACE_LIMIT")
            buf.extend(piece)
            self.counts["traceBytes"] = len(buf)
            if eof:
                self.state = "EOF"
                if self.command(w, "IO.close", {"handle": self.handle}) != {}:
                    self.reject("STREAM_CLOSE_REPLY", "TRACE_STREAM")
                if time.monotonic() >= w.deadline:
                    self.reject("STREAM_DEADLINE", "PIPE_TIMEOUT")
                return buf
        self.reject("STREAM_READ_LIMIT", "TRACE_LIMIT")
