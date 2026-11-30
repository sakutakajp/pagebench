"""Closed-only collector: initialize the inspector once on the bound blank page."""
import base64
import datetime
import json
import select
import time

from authority import require
from dispatcher import DOC, OBSERVE, Sidecar
from pairing import Measure as PairedMeasure
from runtime import Stop
from single import Single, auditor


class FontCollection(Single):
    def collect(self):
        profile=auditor("--profile")
        s=self.session
        self.host_dpr=self.evaluate("devicePixelRatio")
        methods=["Network.setUserAgentOverride","Emulation.setDeviceMetricsOverride","Emulation.setTouchEmulationEnabled"]
        require([op["method"] for op in profile["plans"]]==methods,"MOBILE_PROFILE")
        for op in profile["plans"]:
            self.call(op["method"],op["params"],s)
        require(self.evaluate("[devicePixelRatio,screen.width,screen.height,navigator.userAgent,navigator.maxTouchPoints>0]")==
                [profile["dpr"],profile["width"],profile["height"],profile["ua"],True],"MOBILE_PROFILE")
        # Chrome 158 CSS.enable enumerates the current document's resources.
        # Bind the empty frame before enabling. No fixture navigation or broker
        # exists here. Wait for both enabled-domain replies before tracing.
        self.r["stage"] = "FONT_SETUP"
        self.terminal["fontStep"] = "BLANK_FRAME"
        require(self.navigation is None and self.loader is None and self.source is None
                and self.frame_read("about:blank") == (self.frame_key, self.initial_loader), "FRAME")
        self.terminal["fontStep"] = "DOM_ENABLE"
        require(self.call("DOM.enable", session=s) == {}, "CDP_COMMAND")
        self.terminal["fontStep"] = "CSS_ENABLE"
        require(self.call("CSS.enable", session=s) == {}, "CDP_COMMAND")
        self.terminal["fontStep"] = "BLANK_READY"
        self.source=Sidecar(s,self.frame_key)
        try:
            self.r["stage"]="TRACE"
            self.call("Tracing.start",{"categories":",".join(profile["categories"]),"transferMode":"ReturnAsStream",
                                      "options":"sampling-frequency=10000"},s)
            self.trace_phase="ACTIVE"
            stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
            self.r["stage"]="NAVIGATION"
            self.navigate(DOC)
            while True:
                proof=self.source.rpc("SUMMARY")
                if self.load and proof.get("passed") is True and not self.pending:break
                self.pump()
            # Fixed observation window following successful load and the last of five terminals.
            # Service incoming traffic without page-side polling or forced font loads.
            end=time.monotonic()+2
            while time.monotonic()<end:
                if b"\0" in self.buf or select.select([self.child.stdout],[],[],max(0,end-time.monotonic()))[0]:
                    self.pump()
            self.trace_phase="ENDING"
            self.call("Tracing.end",session=s)
            while self.stream is None:self.pump()
            buf=bytearray()
            for _ in range(480):
                part=self.call("IO.read",{"handle":self.stream,"size":131072},s)
                chunk=part["data"]
                buf.extend(base64.b64decode(chunk,validate=True) if part.get("base64Encoded") else chunk.encode())
                require(len(buf)<=30*1024*1024 and (chunk or part.get("eof") is True),"TRACE_LIMIT")
                if part.get("eof") is True:break
            else:raise Stop("TRACE_LIMIT")
            self.call("IO.close",{"handle":self.stream},s)
            self.trace_phase="SEALED"
            self.r.update(trace_closed=True,trace_bytes=len(buf))
            self.r["stage"]="RENDER"
            self.terminal["fontStep"] = "RENDER_FRAME"
            require(self.frame_read(DOC) == (self.frame_key, self.loader), "RENDER")
            self.terminal["fontStep"] = "VISIBLE_FACE"
            require(self.evaluate(OBSERVE) is True, "RENDER")
            self.terminal["fontStep"] = "DOM_DOCUMENT"
            root=self.call("DOM.getDocument",{"depth":0},s)["root"]["nodeId"]
            self.terminal["fontStep"] = "DOM_SELECTOR"
            node=self.call("DOM.querySelector",{"nodeId":root,"selector":"p.a"},s)["nodeId"]
            require(type(node) is int and node > 0, "FONT")
            self.terminal["fontStep"] = "PLATFORM_GLYPHS"
            fonts=self.call("CSS.getPlatformFontsForNode",{"nodeId":node},s)["fonts"]
            require(isinstance(fonts, list) and any(
                isinstance(f, dict) and f.get("isCustomFont") is True
                and type(f.get("glyphCount")) is int and f["glyphCount"] > 0 for f in fonts
            ), "FONT")
            self.terminal["fontStep"] = "CUSTOM_GLYPHS_VERIFIED"
            self.r.update(rendered=True,custom_font=True)
            self.owner.prove(self.call,DOC)
            proof=self.source.rpc("SUMMARY")
            require(proof["passed"] and len(self.handles)==len(self.issued)==self.r["pauses"]==5 and
                    proof["reads"]==proof["finished"]==proof["acks"]==proof["terminals"]==5 and
                    proof["marked"]==1 and 1<=proof["peak"]<=6 and not self.pending,"COMPLETION")
            self.r.update({k:proof[k] for k in ("reads","finished","acks","terminals","marked","peak")})
            self.r.update(source_rpc_us=self.source_ns//1000,fulfill_ack_us=self.ack_ns//1000,
                          delivered_body_bytes=self.delivered_bytes)
            self.artifacts=dict(trace=json.loads(buf),log=self.log,frame=self.frame_key,loader=self.loader,
                                fetchTime=stamp,hostUA=self.host_ua,hostDPR=self.host_dpr)
        finally:
            self.r["source_closed"]=self.source.close(True)
            self.r["source_removed"]=self.source.physical
            self.source=None
        require(self.r["source_closed"] and self.r["source_removed"],"BROKER_CLEANUP")

class Measure(PairedMeasure, FontCollection):
    """Keep the inherited pairing, source revocation and context retirement."""
