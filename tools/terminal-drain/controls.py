"""Real pipe framing and private HTTP; the CDP peer and the service boundary are synthetic."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import types
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import entry
from runpy import run_path
peer = run_path(str(HERE.parent / "single-page-audit" / "peer.py"))["peer"]
from runtime import Stop


def event(method, params, session=None):
    row = {"method":method, "params":params}
    if session is not None:
        row["sessionId"] = session
    return row


def encode(packet):
    return json.dumps(packet).encode() + b"\0"


PAGE = "page-session"
UI = "ui-session"
FRAME = "top"
ACK = {"id":1, "result":{}}
SUBTREE = event("Page.frameSubtreeWillBeDetached", {"frameId":FRAME}, PAGE)
REMOVE = event("Page.frameDetached", {"frameId":FRAME,"reason":"remove"}, PAGE)
GONE = event("Inspector.detached", {"reason":"Render process gone."}, PAGE)
UI_GONE = event("Inspector.detached", {"reason":"Render process gone."}, UI)
DETACH = event("Target.detachedFromTarget", {"targetId":"selected","sessionId":PAGE})
DESTROY = event("Target.targetDestroyed", {"targetId":"selected"})


def inject_peer(role, case):
    # The original peer consumes one byte per read. Only the browser close reply is intercepted.
    original_in, original_out = sys.stdin.buffer, sys.stdout.buffer
    command = bytearray()
    last = {}

    class Read:
        def read(self, size):
            data = original_in.read(size)
            if data == b"\0":
                last.update(method=json.loads(command)["method"])
                command.clear()
            else:
                command.extend(data)
            return data

    class Write:
        def write(self, data):
            if last.get("method") != "Browser.close":
                return original_out.write(data)
            if case == "terminal":
                original_out.write(encode(SUBTREE) + data + encode(REMOVE) + encode(GONE) + encode(UI_GONE)
                                   + encode(DETACH) + encode(DESTROY))
            elif case == "after":
                original_out.write(data + encode(UI_GONE))
            else:
                original_out.write(data + encode(event("Fetch.requestPaused", {
                    "requestId":"late","request":{"url":"http://127.0.0.1:47500/fixture"}}, PAGE)))
            return len(data)

        def flush(self):
            original_out.flush()

    with patch.object(sys, "stdin", types.SimpleNamespace(buffer=Read())), patch.object(sys, "stdout", types.SimpleNamespace(buffer=Write())):
        peer(role, "ok")


def drive(wire_cls, row, role, case):
    p = subprocess.Popen([sys.executable, "-I", "-B", __file__, "--peer", role, case],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         env={"PATH":"/usr/bin:/bin"}, close_fds=True)
    try:
        wire = wire_cls(p, row, {})
        wire.exercise()
        wire.drain()
        assert wire.ended()
    finally:
        p.stdin.close()
        try:
            p.wait(timeout=4)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            raise
        finally:
            p.stdout.close()
    assert p.returncode == 0


class Controls(unittest.TestCase):
    def play(self, packets, *, partial=b"", unsettled=False, fmt=b""):
        row = entry.service.receipt()
        read, write = os.pipe()
        with os.fdopen(read, "rb") as stream:
            with os.fdopen(write, "wb") as w:
                w.write(b"".join(map(encode, packets)) + fmt + partial)
            out = io.BytesIO()
            probe = entry.Probe(types.SimpleNamespace(stdout=stream,stdin=out), row, {})
            a = probe.owner
            probe.session, probe.frame_key = PAGE, FRAME
            a.page, a.session, a.root, a.context = "selected", PAGE, "root", "disposable"
            a.granted = a.closing = True
            a.rows = {"root":"browser","selected":"page","ui":"browser_ui","tab":"tab"}
            a.created = set(a.rows)
            a.attached = {"selected":PAGE,"ui":UI}
            probe.direct = {"selected":self.info(True)}
            row["renderer_sandbox"] = True
            if unsettled:
                probe.probe_open.add("pending")
            try:
                probe.call("Browser.close")
                row["clean_protocol"] = True
                probe.drain()
                self.assertTrue(probe.ended())
                label = "PASS"
            except Stop as exc:
                label = str(exc)
            self.assertEqual(len(out.getvalue().split(b"\0"))-1, 0 if unsettled else 1)
            self.assertEqual(row["reads"], 0)
            return label, row

    @staticmethod
    def info(attached):
        return {"targetId":"selected","type":"page","browserContextId":"disposable","attached":attached,
                "canAccessOpener":False,"title":"","url":"chrome://sandbox/"}

    def test_terminal_orders(self):
        change = event("Target.targetInfoChanged", {"targetInfo":self.info(False)})
        traces = [[], [GONE], [UI_GONE], [SUBTREE,REMOVE], [SUBTREE,DETACH], [GONE,DETACH,DESTROY],
                  [change,DETACH,DESTROY], [DETACH,change,DESTROY], [event("Target.targetDestroyed",{"targetId":"tab"})]]
        for sequence in traces:
            for i in range(len(sequence)+1):
                code,r = self.play(sequence[:i]+[ACK]+sequence[i:])
                self.assertEqual(code,"PASS")
                self.assertTrue(r["shutdown"]["eof"])
                self.assertEqual(r["shutdown"]["events"],len(sequence))

    def test_untrusted_or_out_of_order_events(self):
        wrong = event("Target.targetInfoChanged", {"targetInfo":{**self.info(False),"browserContextId":"foreign"}})
        info = event("Target.targetInfoChanged", {"targetInfo":self.info(False)})
        network = event("Fetch.requestPaused",{"requestId":"private","request":{"url":"http://127.0.0.1:47500/fixture"}},PAGE)
        cases = [
            ([GONE,GONE],"ORDER"), ([DETACH,GONE],"OWNER"), ([DETACH,DETACH],"DETACH"),
            ([DESTROY],"DESTROY"), ([DETACH,DESTROY,DESTROY],"DESTROY"), ([SUBTREE,SUBTREE],"ORDER"),
            ([REMOVE],"ORDER"), ([SUBTREE,REMOVE,REMOVE],"ORDER"), ([SUBTREE],"INCOMPLETE"),
            ([{**REMOVE,"sessionId":UI}],"FRAME"), ([{**SUBTREE,"params":{"frameId":"foreign"}}],"FRAME"),
            ([SUBTREE,{**REMOVE,"params":{"frameId":FRAME,"reason":"swap"}}],"ORDER"),
            ([{**GONE,"sessionId":"foreign"}],"OWNER"), ([{**GONE,"sessionId":None}],"FORMAT"),
            ([{**GONE,"params":{"reason":"private"}}],"INSPECTOR"), ([{**GONE,"sessionId":"new"}],"OWNER"),
            ([event("Inspector.targetCrashed",{},PAGE)],"ACTIVITY"), ([wrong],"INFO"), ([info,info],"INFO"), ([info],"INCOMPLETE"),
            ([event("Target.attachedToTarget",{})],"ACTIVITY"), ([event("Target.targetCreated",{})],"ACTIVITY"),
            ([event("Page.frameStartedNavigating",{},PAGE)],"ACTIVITY"), ([event("Tracing.tracingComplete",{},PAGE)],"ACTIVITY"),
            ([network],"NETWORK"), ([{**network,"sessionId":UI}],"NETWORK"),
            ([event("Network.requestWillBeSent",{"request":{"url":"private"}},PAGE)],"NETWORK"),
            ([event("Private.unknown",{},PAGE)],"ACTIVITY"), ([{**DETACH,"params":{"sessionId":UI,"targetId":"selected"}}],"DETACH"),
            ([{**GONE,"extra":"private"}],"FORMAT")]
        for seq, reason in cases:
            for trace in (seq+[ACK], [ACK]+seq):
                code,row = self.play(trace)
                self.assertEqual((code,row["shutdown"]["reason"]),("CLOSE_EVENT",reason))
                self.assertNotIn("private", json.dumps(row["shutdown"]))
                if reason=="NETWORK":
                    self.assertEqual(sum(row["paths"].values()),1)
                    self.assertEqual(row["cdp_denied"],0)

    def test_wire_and_unsettled(self):
        for packets,partial,fmt,reason in [([],b"",b"","PIPE_END"),([ACK,ACK],b"",b"","REPLY"),
            ([{"id":True,"result":{}}],b"",b"","REPLY"),([{"id":1,"result":{},"sessionId":PAGE}],b"",b"","REPLY"),
            ([ACK],b"{",b"","PIPE_END"),([ACK],b"",b'{"method":"a","method":"b","params":{}}\0',"FORMAT"),
            ([ACK],b"",b'null\0',"FORMAT"),([ACK],b"",b'{"params":{"x":NaN}}\0',"FORMAT")]:
            code,row = self.play(packets,partial=partial,fmt=fmt)
            self.assertEqual((code,row["shutdown"]["reason"]),("CLOSE_EVENT",reason))
        self.assertEqual(self.play([],unsettled=True)[0],"CLOSE_UNSETTLED")

    def test_ack_then_detach_parent_counterexample(self):
        from single import Probe as PreviousProbe
        row = entry.service.receipt()
        with self.assertRaisesRegex(Stop,"FOREIGN_EVENT"):
            drive(PreviousProbe,row,"PROBE","after")
        self.assertTrue(row["clean_protocol"] and row["renderer_sandbox"])
        row = entry.service.receipt()
        drive(entry.Probe,row,"PROBE","after")
        self.assertTrue(row["shutdown"]["eof"])

    def test_closed_measurement_source_is_inaccessible(self):
        row = entry.service.receipt()
        with self.assertRaisesRegex(Stop,"CLOSE_EVENT"):
            drive(entry.Measure,row,"MEASURE","late")
        self.assertEqual([row[k] for k in ("reads","finished","acks","terminals")],[5]*4)
        self.assertEqual(row["shutdown"]["reason"],"NETWORK")
        self.assertEqual(row["paths"]["fixed"],1)
        self.assertTrue(row["source_removed"] and row["source_closed"])

    def test_probe_then_measure_and_audit(self):
        roles=[]
        result={}
        def exercise(row):
            role=("PROBE","MEASURE")[len(roles)]
            roles.append(role)
            row.update(inside_boundary=True,binary="synthetic")
            drive(entry.service.Wire,row,role,"terminal")
            row.update(unit_collected=True,root_removed=True,unit_exit="CLEAN")
        with patch.object(entry.service,"exercise",exercise),self.assertRaisesRegex(Stop,"TRACE_BIND"):
            entry.collect(result)
        self.assertEqual(roles,["PROBE","MEASURE"])
        self.assertTrue(all(result[k]["shutdown"]["eof"] for k in ("probe","measurement")))
        self.assertEqual([result["measurement"][k] for k in ("reads","finished","acks","terminals","marked")],[5,5,5,5,1])
        self.assertTrue(result["measurement"]["source_removed"])
        self.assertNotIn("fixture",result)

    def test_probe_failure_prevents_new_process(self):
        result={}
        def exercise(row):
            drive(entry.service.Wire,row,"PROBE","late")
        with patch.object(entry.service,"exercise",exercise),self.assertRaisesRegex(Stop,"CLOSE_EVENT"):
            entry.collect(result)
        self.assertEqual(result["probe"]["shutdown"]["reason"],"NETWORK")
        self.assertEqual(result["probe"]["reads"],0)
        self.assertNotIn("measurement",result)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--peer"]:
        inject_peer(*sys.argv[2:])
    elif len(sys.argv) == 1:
        results=unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Controls))
        print(json.dumps({"groups":results.testsRun,"passed":results.wasSuccessful(),
                          "failed":[t.id().split(".")[-1] for t,_ in results.failures+results.errors],
                          "peer":"SYNTHETIC_CDP","source":"PRIVATE_HTTP_UNIX"}))
        sys.exit(int(not results.wasSuccessful()))
    else:
        sys.exit(2)
