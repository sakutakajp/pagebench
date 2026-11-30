"""Synthetic browser messages. Use real pipes, the actual collector, and the private fixture broker."""
from pathlib import Path
from runpy import run_path
from unittest.mock import patch
import io
import json
import os
import subprocess
import sys
import types
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import closed
peer = run_path(str(HERE.parent / "single-page-audit" / "peer.py"))["peer"]
from runtime import Stop

prior = run_path(str(HERE.parent / "terminal-projection/controls.py"))
snap, event, encode = (prior[k] for k in ("snapshot","event","encode"))
PAGE, UI, DOC, PROBE = (prior[k] for k in ("PAGE","UI","DOC","PROBE"))
SIX = prior["SIX"]
# Prior native INFO had a known UI identity and an unknown payload delta.
metadata = prior["info"](snap(PROBE)["ui"], title="changed", url="", browserContextId="")
destroy = [event("Target.targetDestroyed", {"targetId":k}) for k in ("selected","ui","meta1","meta2")]
life = [*SIX, metadata, *destroy]
commands = ["Target.disposeBrowserContext","Target.getBrowserContexts","Target.getTargets",
            "Target.getTargetInfo","Browser.close"]
params = [{"browserContextId":"disposable"},{},{"filter":[{}]},{},{}]
results = [{},{"browserContextIds":[],"defaultBrowserContextId":"default"},{"targetInfos":[]},
           {"targetInfo":snap(PROBE)["root"]},{}]
def ack(i):
    return {"id":i+1,"result":results[i]}

def scripted_peer(role, case):
    stream, out = sys.stdin.buffer, sys.stdout.buffer
    def read_command():
        data = bytearray()
        while len(data) < 1048576:
            b = stream.read(1)
            if not b:return b""
            if b == b"\0":return data+b
            data.extend(b)
        raise ValueError()
    class Reader:
        queued = bytearray()
        def read(self, size):
            if not self.queued:
                buf = read_command()
                if not buf:return b""
                if json.loads(buf[:-1])["method"] != commands[0]:
                    self.queued.extend(buf)
                else:
                    for i,method in enumerate(commands):
                        c = json.loads((buf if i == 0 else read_command())[:-1])
                        assert c == {"id":c["id"],"method":method,"params":params[i]}
                        packets = [{"id":c["id"],"result":results[i]}]
                        if i == 0:
                            packets = [*life[:4],*packets,*life[4:]]
                        if i == 2 and case == "late":
                            packets.insert(0,event("Fetch.requestPaused",{"request":{"url":DOC}},PAGE))
                        out.write(b"".join(map(encode,packets)))
                        out.flush()
                        if i == 2 and case == "late":return b""
                    return b""
            part = self.queued[:size]
            del self.queued[:size]
            return bytes(part)
    with patch.object(sys,"stdin",types.SimpleNamespace(buffer=Reader())):
        peer(role,"ok")

def drive(wire, row, role, case):
    proc = subprocess.Popen([sys.executable,"-I","-B",__file__,"--peer",role,case],
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            close_fds=True,env={"PATH":"/usr/bin:/bin"})
    try:
        connection=wire(proc,row,{})
        connection.exercise()
        connection.drain()
        assert connection.ended()
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
        finally:
            proc.stdout.close()
        assert proc.returncode == 0

class Controls(unittest.TestCase):
    def play(self, packets, partial=b"", unsettled=False):
        r = closed.service.receipt()
        rd,wr = os.pipe()
        with os.fdopen(rd,"rb") as stream, io.BytesIO() as output:
            with os.fdopen(wr,"wb") as w:
                w.write(b"".join(map(encode,packets))+partial)
            c = closed.Probe(types.SimpleNamespace(stdin=output,stdout=stream),r,{})
            a=c.owner
            c.direct=snap(PROBE)
            a.root,a.page,a.context,a.session="root","selected","disposable",PAGE
            a.rows={k:t["type"] for k,t in c.direct.items()}
            a.urls={PROBE}
            a.created=set(a.rows)
            a.attached={"selected":PAGE,"ui":UI}
            a.granted=a.closing=r["renderer_sandbox"]=r["page_bound"]=True
            c.default,c.session,c.frame_key,c.navigation="default",PAGE,"top",PROBE
            if unsettled:c.probe_open.add("pending")
            try:
                c.call("Browser.close")
                r["clean_protocol"]=True
                c.drain()
                self.assertTrue(c.ended())
                result="PASS"
            except Stop as exc:
                result=r["shutdown"]["reason"] if str(exc)=="CLOSE_EVENT" else str(exc)
            sent=[json.loads(p) for p in output.getvalue().split(b"\0") if p]
            self.assertEqual(sent,[{"id":i+1,"method":commands[i],"params":params[i]} for i in range(len(sent))])
            if not unsettled:
                self.assertFalse(a.granted)
                for m,s in [("Fetch.fulfillRequest",PAGE),("Runtime.runIfWaitingForDebugger",UI),
                            ("Target.getTargetInfo",None)]:
                    with self.assertRaises(Stop):c.send(m,{},s)
            self.assertEqual(r["reads"],0)
            return result,r,len(sent)

    def test_lifetime_and_readback(self):
        tail=[ack(i) for i in range(1,5)]
        for i in range(len(life)+1):
            result,r,n=self.play(life[:i]+[ack(0)]+life[i:]+tail)
            self.assertEqual((result,n),("PASS",5))
            t=r["shutdown"]
            self.assertTrue(all(t[k] for k in ("disposeAck","contextsEmpty","inventoryEmpty","rootSelf","ack","eof")))
            self.assertEqual((t["detaches"],t["destructions"],t["observations"]),(2,4,1))
        self.assertEqual(self.play([ack(0),*life,ack(1),{"id":3,"result":{"targetInfos":[snap(PROBE)["root"]]}},*tail[-2:]])[0],"PASS")

    def test_readback_faults(self):
        seq=[ack(0),*life]+[ack(i) for i in range(1,5)]
        for idx,bad,reason in [(0,{"id":1,"error":{}},"REPLY"),(-4,{"id":2,"result":{"browserContextIds":["disposable"]}},"CONTEXT_READBACK"),
                              (-4,{"id":2,"result":{"browserContextIds":[],"defaultBrowserContextId":"other"}},"CONTEXT_READBACK"),
                              (-3,{"id":3,"result":{"targetInfos":[snap(PROBE)["ui"]]}},"INVENTORY_READBACK"),
                              (-2,{"id":4,"result":{"targetInfo":{}}},"ROOT_READBACK"),
                              (-1,{"id":5,"result":{},"sessionId":PAGE},"REPLY")]:
            trace=list(seq);trace[idx]=bad
            self.assertEqual(self.play(trace)[0],reason)
        for cut in range(len(seq)):
            self.assertEqual(self.play(seq[:cut])[0],"PIPE_END")
        self.assertEqual(self.play(seq,b"{")[0],"PIPE_END")
        self.assertEqual(self.play(seq+[ack(4)])[0],"REPLY")
        self.assertEqual(self.play([],unsettled=True)[::2],("CLOSE_UNSETTLED",0))

    def test_foreign_activity(self):
        seq=[ack(0),*life]+[ack(i) for i in range(1,5)]
        for i in (0,1,len(life)+1,len(seq)-1,len(seq)):
            for method,sender in [("Target.targetCreated",None),("Target.attachedToTarget",None),
                                  ("Target.targetCrashed",None),("Page.frameStartedNavigating",PAGE),
                                  ("Tracing.tracingComplete",UI),("Runtime.executionContextCreated","unbound")]:
                self.assertNotEqual(self.play(seq[:i]+[event(method,{},sender)]+seq[i:])[0],"PASS")
            for method in ("Fetch.requestPaused","Network.requestWillBeSent"):
                for sender in (PAGE,UI,"unbound"):
                    code,r,_=self.play(seq[:i]+[event(method,{"request":{"url":DOC}},sender)]+seq[i:])
                    self.assertEqual((code,r["paths"]["fixed"]),("NETWORK",1))
        for e in [event("Target.targetDestroyed",{"targetId":"other"}),destroy[0],
                  event("Target.detachedFromTarget",{"sessionId":UI,"targetId":"selected"}),
                  prior["info"](snap(PROBE)["ui"],targetId="unseen")]:
            self.assertNotEqual(self.play([ack(0),e,*life])[0],"PASS")
        self.assertEqual(self.play([ack(0),*life,metadata])[0],"INFO_ID")

    def test_ledger_and_cleanup(self):
        cases = [
            ([ack(0),*life[:-1],ack(1)],"REPLY"),
            ([ack(0),*life,destroy[0]],"DESTROY"),
            ([ack(0),SIX[4],SIX[4]],"DETACH"),
            ([ack(0),metadata,prior["info"](snap(PROBE)["ui"],title=5)],"INFO_FIELDS"),
            ([ack(0)]+[metadata]*33,"BOUND"),
            ([ack(0),*life,ack(1),ack(2),ack(3)],"PIPE_END"),
        ]
        for trace, expected in cases:
            self.assertEqual(self.play(trace)[0],expected)
        for fault in ("unit_collected","root_removed","unit_exit"):
            r = {}; roles=[]
            def exercise(row):
                roles.append("PROBE")
                row.update(unit_collected=True,root_removed=True,unit_exit="CLEAN",inside_boundary=True,
                           page_bound=True,renderer_sandbox=True,clean_protocol=True,reads=0)
                row[fault]=False
            with patch.object(closed.service,"exercise",exercise), self.assertRaisesRegex(Stop,"PROCESS_BARRIER"):
                closed.collector.collect(r)
            self.assertEqual(roles,["PROBE"])
            self.assertNotIn("measurement",r)

    def test_collector(self):
        for cases in [("ok","ok"),("late",),("ok","late")]:
            roles=[];result={}
            def exercise(row):
                role=("PROBE","MEASURE")[len(roles)]
                case=cases[len(roles)]
                roles.append(role)
                row.update(inside_boundary=True,binary="modeled")
                drive(closed.service.Wire,row,role,case)
                row.update(unit_collected=True,root_removed=True,unit_exit="CLEAN")
            with patch.object(closed.service,"exercise",exercise),self.assertRaisesRegex(Stop,"CLOSE_EVENT" if "late" in cases else "TRACE_BIND"):
                closed.collector.collect(result)
            self.assertEqual(len(roles),len(cases))
            if cases==("ok","ok"):
                r=result["measurement"]
                self.assertEqual(result["phase"],"OFFLINE_AUDIT")
                self.assertTrue(result["probe"]["shutdown"]["rootSelf"] and r["shutdown"]["eof"] and r["custom_font"])
                self.assertEqual([r[k] for k in ("reads","finished","acks","terminals","marked")],[5,5,5,5,1])
            self.assertNotIn("fixture",result)

if __name__=="__main__":
    if sys.argv[1:2]==["--peer"]:
        scripted_peer(*sys.argv[2:])
    else:
        report=unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Controls))
        print(json.dumps({"groups":report.testsRun,"passed":report.wasSuccessful(),
                          "failed":[t.id().split(".")[-1] for t,_ in report.errors+report.failures],
                          "peer":"SYNTHETIC_CDP","source":"PRIVATE_HTTP_UNIX"}))
        sys.exit(int(not report.wasSuccessful()))
