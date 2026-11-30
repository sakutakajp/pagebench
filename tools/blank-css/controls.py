"""Model Chrome's blank/fixture state on real CDP pipes; use the actual private broker."""
from pathlib import Path
from runpy import run_path
from unittest.mock import patch
import io
import json
import sys
import types
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import closed
from dispatcher import DOC, Sidecar
from font import FontCollection, Measure, PairedMeasure
from runtime import Stop

prior = run_path(str(HERE.parent / "context-retirement/controls.py"))
encode = prior["encode"]


def peer(role, case):
    stream, out = sys.stdin.buffer, sys.stdout.buffer
    state = dict(dom=False, css=False, nav=0, sealed=False, late=False)
    pending = {}
    held = {}

    class Reader:
        data = bytearray()

        def read(self, count):
            if not self.data:
                raw = bytearray()
                while len(raw) < 1048576:
                    b = stream.read(1)
                    if not b:
                        return b""
                    if b == b"\0":
                        break
                    raw.extend(b)
                c = json.loads(raw)
                op = c["method"]
                pending[c["id"]] = op
                if op == "Fetch.failRequest":
                    assert state["late"] and c["sessionId"] == "page-session"
                    assert c["params"] == {"requestId":"sixth", "errorReason":"BlockedByClient"}
                    return b""  # Refusal sent; no modeled ACK.
                if role == "MEASURE":
                    if op == "DOM.enable":
                        assert not state["dom"]
                        state["dom"] = True
                    if op == "CSS.enable":
                        assert state["dom"] and not state["css"]
                        state["css"] = True
                    if op == "Tracing.start":
                        assert state["nav"] == 0 and (case == "old" or state["css"])
                    if op == "Page.navigate":
                        assert state["nav"] == 0 and c["params"] == {"url":DOC}
                        state["nav"] += 1
                    if op == "IO.close":
                        state["sealed"] = True
                    if op in ("DOM.getDocument","DOM.querySelector","CSS.getPlatformFontsForNode"):
                        assert state["css"] and state["sealed"] and state["nav"] == 1
                    if op == "CSS.getPlatformFontsForNode":
                        assert c["params"] == {"nodeId":2}
                    # Counterfactual: content collection on a populated document.
                    # Also inject the same uncorrelated request on unrelated commands.
                    if ((case in ("old","normal") and op == "CSS.enable" and state["nav"]) or
                        (case == "late" and op == "DOM.getDocument") or
                        (case == "blank_request" and op == "CSS.enable")):
                        state["late"] = True
                        p = {"requestId":"sixth","frameId":"top","resourceType":"Document",
                             "request":{"url":DOC,"method":"GET","headers":{}}}
                        out.write(encode(prior["event"]("Fetch.requestPaused",p,"page-session")))
                        out.flush()
                self.data.extend(raw+b"\0")
            part = self.data[:count]
            del self.data[:count]
            return bytes(part)

    class Writer:
        def write(self, raw):
            packets = raw.split(b"\0")
            assert not packets.pop()
            for part in packets:
                pkt = json.loads(part)
                op = pending.pop(pkt["id"], None) if "id" in pkt else None
                p = pkt.get("params",{})
                if pkt.get("method") == "Network.requestWillBeSent" and p["requestId"] == "4":
                    held["4"] = pkt
                    continue
                if op == "CSS.enable" and case == "bad_ack":
                    del pkt["result"]
                    pkt["error"] = {"code":-32000}
                if op == "DOM.querySelector" and case == "missing_node":
                    pkt["result"]["nodeId"] = 0
                if op == "CSS.getPlatformFontsForNode":
                    if case == "glyph_error":
                        del pkt["result"]
                        pkt["error"] = {"code":-32000}
                    if case in ("fallback","empty","zero","boolean"):
                        pkt["result"]["fonts"] = [] if case == "empty" else [
                            {"isCustomFont":case != "fallback","glyphCount":{"zero":0,"boolean":True}.get(case,1)}]
                if (case == "wrong_blank" and op == "Page.getFrameTree" and state.get("profile")):
                    pkt["result"]["frameTree"]["frame"]["loaderId"] = "other"
                if op == "Emulation.setTouchEmulationEnabled":
                    state["profile"] = True
                out.write(encode(pkt))
                if pkt.get("method") == "Fetch.requestPaused" and p.get("networkId") in held:
                    out.write(encode(held.pop(p["networkId"])))
            return len(raw)

        def flush(self):
            out.flush()

    try:
        with patch.object(sys,"stdin",types.SimpleNamespace(buffer=Reader())), patch.object(sys,"stdout",types.SimpleNamespace(buffer=Writer())):
            prior["scripted_peer"](role,"ok")
    except BrokenPipeError:
        return


def drive(wire,row,role,case):
    original = prior["drive"]
    with patch.dict(original.__globals__, {"__file__":__file__}):
        original(wire,row,role,case)


class Controls(unittest.TestCase):
    def run_measure(self, case, expected, wire=Measure):
        row = closed.service.receipt()
        summaries = []
        original = Sidecar.close
        def close(source, *args):
            summaries.append(source.rpc("SUMMARY"))
            return original(source,*args)
        with patch.object(Sidecar,"close",close):
            if expected:
                with self.assertRaisesRegex(Stop, "^"+expected+"$"):
                    drive(wire,row,"MEASURE",case)
            else:
                drive(wire,row,"MEASURE",case)
        if summaries:
            self.assertTrue(row["source_removed"])
        return row, summaries

    def test_real_collector_to_audit(self):
        self.assertIs(super(PairedMeasure,object.__new__(Measure)).collect.__func__,FontCollection.collect)
        result = {}
        roles = []
        def exercise(row):
            role = ("PROBE","MEASURE")[len(roles)]
            roles.append(role)
            row.update(inside_boundary=True,binary="modeled")
            drive(closed.service.Wire,row,role,"normal")
            row.update(unit_collected=True,root_removed=True,unit_exit="CLEAN")
        with patch.object(closed.service,"exercise",exercise), self.assertRaisesRegex(Stop,"TRACE_BIND"):
            closed.collector.collect(result)
        self.assertEqual(roles,["PROBE","MEASURE"])
        self.assertEqual(result["phase"],"OFFLINE_AUDIT")
        row = result["measurement"]
        self.assertEqual(row["shutdown"]["fontStep"],"CUSTOM_GLYPHS_VERIFIED")
        self.assertTrue(row["rendered"] and row["custom_font"] and row["shutdown"]["eof"])
        self.assertTrue(result["probe"]["shutdown"]["eof"])
        self.assertEqual([row[k] for k in ("pauses","reads","acks","terminals","marked")],[5,5,5,5,1])
        self.assertEqual(row["shutdown"]["pauseBinding"]["earlyPauses"],1)
        self.assertNotIn("fixture",result)

    def test_old_and_adverse_late_pause(self):
        for case,wire in (("old",PairedMeasure),("late",Measure)):
            row, summaries = self.run_measure(case,"PAUSE_BIND",wire)
            self.assertTrue(row["trace_closed"])
            if case == "late":
                self.assertEqual(row["shutdown"]["fontStep"],"DOM_DOCUMENT")
            b = row["shutdown"]["pauseBinding"]
            self.assertEqual([b[k] for k in ("first","kind","frame","paired","fulfillAck","failSent","failAck")],
                ["ID_ABSENT","DOCUMENT","BOUND",5,5,1,"UNOBSERVED"])
            self.assertEqual((row["pauses"],row["cdp_denied"],summaries[0]["reads"]),(6,1,5))

    def test_setup_before_source(self):
        for case,code,phase in (("wrong_blank","FRAME","BLANK_FRAME"),("bad_ack","CDP_COMMAND","CSS_ENABLE"),
                                ("blank_request","PAUSE_BIND","CSS_ENABLE")):
            with self.subTest(case=case):
                row, summaries = self.run_measure(case,code)
                self.assertEqual(summaries,[])
                self.assertFalse(row["trace_closed"])
                self.assertEqual(row["shutdown"]["fontStep"],phase)
                if case == "blank_request":
                    self.assertEqual(row["shutdown"]["pauseBinding"]["failSent"],1)

    def test_actual_glyph_evidence_required(self):
        for case in ("empty","fallback","zero","boolean","missing_node","glyph_error"):
            with self.subTest(case=case):
                row, summaries = self.run_measure(case, "CDP_COMMAND" if case=="glyph_error" else "FONT")
                self.assertFalse(row["custom_font"])
                self.assertEqual(row["shutdown"]["fontStep"], "DOM_SELECTOR" if case=="missing_node" else "PLATFORM_GLYPHS")
                self.assertEqual(summaries[0]["reads"],5)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--peer"]:
        peer(*sys.argv[2:])
    else:
        r = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Controls))
        print(json.dumps(dict(groups=r.testsRun,passed=r.wasSuccessful(),
            failed=[t.id().split(".")[-1] for t,_ in r.errors+r.failures],peer="SYNTHETIC_CDP",source="PRIVATE_HTTP_UNIX")))
        sys.exit(int(not r.wasSuccessful()))
