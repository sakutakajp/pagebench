"""Synthetic CDP messages, real collector and real private Unix HTTP fixture."""
from contextlib import contextmanager
from pathlib import Path
from runpy import run_path
from unittest.mock import patch
import io
import json
import os
import sys
import types
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import closed
from dispatcher import DOC, Sidecar
from pairing import KINDS, Measure, RetiredMeasure
from runtime import Stop

prior = run_path(str(HERE.parent/"context-retirement/controls.py"))
event, encode = prior["event"], prior["encode"]
START, PAUSE = "Network.requestWillBeSent","Fetch.requestPaused"
SID, FRAME, LOADER = "owned","top","measured"

def peer(role,case):
    stream = sys.stdout.buffer
    held = {}
    original = sys.stdin.buffer
    class Input:
        queued = bytearray()
        def read(self,size):
            if not self.queued:
                while len(self.queued) < 1048576:
                    part=original.read(1)
                    if not part:return b""
                    self.queued.extend(part)
                    if part == b"\0":break
                c=json.loads(self.queued[:-1])
                if c["method"] == "Fetch.failRequest":
                    assert case == "legacy" and c["sessionId"]=="page-session" and c["params"]=={"requestId":"p4","errorReason":"BlockedByClient"}
                    self.queued.clear()
                    return b""
            part=self.queued[:size]
            del self.queued[:size]
            return bytes(part)
    class Output:
        def write(self,raw):
            frames = raw.split(b"\0")
            assert not frames.pop()
            for data in frames:
                pkt=json.loads(data)
                m,p=pkt.get("method"),pkt.get("params",{})
                n=p.get("networkId") if m==PAUSE else p.get("requestId")
                if m==START and (case=="all" or n=="4" and case in ("fifth","legacy")):
                    held[n]=pkt
                    continue
                stream.write(encode(pkt))
                if m==PAUSE and n in held:
                    stream.write(encode(held.pop(n)))
            return len(raw)
        def flush(self):
            stream.flush()
    try:
        with patch.object(sys,"stdout",types.SimpleNamespace(buffer=Output())), patch.object(sys,"stdin",types.SimpleNamespace(buffer=Input())):
            prior["scripted_peer"](role,"ok")
    except BrokenPipeError:
        return

def drive(wire,row,role,case):
    original=prior["drive"]
    with patch.dict(original.__globals__,{"__file__":__file__}):
        original(wire,row,role,case)

def halfs(n="n", url=DOC, kind="Document"):
    r={"url":url,"method":"GET","headers":{}}
    return ({"request":dict(r),"requestId":n,"frameId":FRAME,"loaderId":LOADER,"documentURL":DOC,"type":kind},
            {"request":dict(r),"requestId":"h"+n,"networkId":n,"frameId":FRAME,"resourceType":kind})

@contextmanager
def opened():
    rd,wr=os.pipe()
    with os.fdopen(rd,"rb") as rd, os.fdopen(wr,"wb",buffering=0) as wr, io.BytesIO() as output:
        w=Measure(types.SimpleNamespace(stdin=output,stdout=rd),closed.service.receipt(),{})
        w.owner.granted=True
        w.session,w.frame_key,w.loader,w.navigation=SID,FRAME,LOADER,DOC
        source=w.source=Sidecar(SID,FRAME)
        try:
            yield w,wr,output
        finally:
            source.close(True)
            assert source.physical

class Controls(unittest.TestCase):
    def test_both_orders_and_single_disposition(self):
        for reverse in (False,True):
            for ack_first in (False,True):
                with opened() as (w,wr,out):
                    start,pause=halfs()
                    inputs=[(START,start),(PAUSE,pause)]
                    if reverse:inputs.reverse()
                    w.event(*inputs[0],SID)
                    self.assertEqual(w.source.rpc("SUMMARY")["reads"],0)
                    self.assertEqual(out.getvalue(),b"")
                    w.event(*inputs[1],SID)
                    cmd=json.loads(out.getvalue()[:-1])
                    self.assertEqual((cmd["method"],cmd["params"]["requestId"]),("Fetch.fulfillRequest","hn"))
                    self.assertEqual(w.source.rpc("SUMMARY")["reads"],1)
                    wr.write(encode({"id":cmd["id"],"sessionId":SID,"result":{}}))
                    if ack_first:w.pump()
                    w.event("Network.responseReceived",{"requestId":"n","frameId":FRAME,"loaderId":LOADER,
                            "response":{"url":DOC,"status":200,"mimeType":"text/html"}},SID)
                    w.event("Network.loadingFinished",{"requestId":"n"},SID)
                    if not ack_first:w.pump()
                    proof=w.source.rpc("SUMMARY")
                    self.assertEqual([proof[k] for k in ("reads","finished","acks","terminals","peak")],[1]*5)
                    with self.assertRaises(Stop):w.event(PAUSE,pause,SID)
                    self.assertEqual(w.correlation["first"],"ID_REUSE")
                    self.assertEqual(w.correlation["failSent"],0)
                    self.assertEqual(out.getvalue().count(b"\0"),1)

    def test_zero_reads_on_failed_identity(self):
        for case,label in [("absent","ID_ABSENT"),("bad_id","ID_INVALID"),("wrong_frame","FRAME"),
                           ("foreign_session","OWNER"),("wrong_loader","LOADER"),("route","PAIR_CONFLICT"),
                           ("method","REQUEST_POLICY"),("redirect","REQUEST_POLICY"),("credentials","REQUEST_POLICY"),
                           ("different_network","ISSUE_PENDING_TIMEOUT"),("duplicate","PAIR_CONFLICT"),
                           ("terminal","TERMINAL_UNPAIRED"),("rebinding","BINDING_CHANGED")]:
            with self.subTest(case=case),opened() as (w,wr,out):
                start,pause=halfs()
                def fixture(_):
                    if case=="absent":pause.pop("networkId")
                    if case=="bad_id":pause["networkId"]=[]
                    if case=="wrong_frame":pause["frameId"]="foreign"
                    if case=="credentials":pause["request"]["headers"]={"Cookie":"private-fixture-value"}
                    if case=="redirect":pause["redirectedRequestId"]="previous"
                    w.event(PAUSE,pause,"foreign" if case=="foreign_session" else SID)
                    if case=="terminal":w.event("Network.loadingFinished",{"requestId":"n"},SID)
                    if case=="wrong_loader":start["loaderId"]="wrong"
                    if case=="route":
                        start["request"]["url"]=DOC+".js"
                        start["type"]="Script"
                    if case=="method":start["request"]["method"]="POST"
                    if case=="duplicate":w.event(PAUSE,{**pause,"requestId":"second"},SID)
                    if case=="rebinding":
                        w.loader=start["loaderId"]="changed"
                    if case=="different_network":start["requestId"]="different"
                    w.event(START,start,SID)
                    if case=="different_network":
                        next(iter(w.halves.values())).expires=0
                        w.expire()
                with patch.object(RetiredMeasure,"collect",fixture), self.assertRaises(Stop):
                    w.collect()
                self.assertEqual(w.correlation["first"],label)
                self.assertEqual(w.source.rpc("SUMMARY")["reads"],0)
                self.assertEqual(w.correlation["failSent"],0 if case=="foreign_session" else 2 if case=="duplicate" else 1)
                self.assertEqual(w.correlation["failAck"],"NOT_SENT" if case=="foreign_session" else "UNOBSERVED")
                self.assertNotIn("private-fixture-value",json.dumps(w.correlation))
                self.assertFalse(w.halves)

    def test_deadline_and_limits(self):
        with opened() as (w,wr,out):
            # Real pipe with no data must wake at the pair deadline.
            with patch("pairing.PAIR_SECONDS",0.05):
                w.event(PAUSE,halfs()[1],SID)
            with self.assertRaises(Stop):w.pump()
            self.assertEqual(w.correlation["first"],"ISSUE_PENDING_TIMEOUT")
            self.assertEqual(w.source.rpc("SUMMARY")["reads"],0)
        for start_first in (True,False):
            with opened() as (w,wr,out):
                for i in range(6):
                    pair=halfs(str(i))
                    w.event(START if start_first else PAUSE,pair[0 if start_first else 1],SID)
                self.assertEqual(len(w.halves),6)
                with self.assertRaises(Stop):w.event(PAUSE,halfs("seventh")[1],SID)
                self.assertEqual(w.correlation["first"],"INFLIGHT_LIMIT")
                self.assertEqual(w.source.rpc("SUMMARY")["reads"],0)
        with opened() as (w,wr,out):
            w.r["pauses"]=399
            w.event(PAUSE,halfs("limit")[1],SID)
            with self.assertRaises(Stop):w.event(PAUSE,halfs("over")[1],SID)
            self.assertEqual(w.r["pauses"],401)
            self.assertEqual(w.correlation["first"],"PAUSE_LIMIT")
            self.assertEqual(w.source.rpc("SUMMARY")["reads"],0)

    def test_pending_and_issued_limits_share_capacity(self):
        with opened() as (w,wr,out):
            start,pause=halfs()
            w.event(START,start,SID);w.event(PAUSE,pause,SID)
            for i in range(5):w.event(PAUSE,halfs(str(i))[1],SID)
            with self.assertRaises(Stop):w.event(PAUSE,halfs("seventh")[1],SID)
            self.assertEqual(w.correlation["first"],"INFLIGHT_LIMIT")
            self.assertEqual(w.source.rpc("SUMMARY")["reads"],1)
        for case in ("missing","mismatch","reuse","new_frame"):
            with opened() as (w,wr,out):
                start,p=halfs()
                w.event(START,start,SID)
                if case=="missing":p.pop("networkId")
                if case=="mismatch":p["request"]["url"]=DOC+".css";p["resourceType"]="Stylesheet"
                if case=="reuse":w.event(PAUSE,halfs("different")[1],SID);p["requestId"]="hdifferent"
                if case=="new_frame":p["frameId"]="different"
                with self.assertRaises(Stop):w.event(PAUSE,p,SID)
                self.assertEqual(w.source.rpc("SUMMARY")["reads"],0)
                self.assertEqual(w.correlation["kind"],"STYLE" if case=="mismatch" else "DOCUMENT")

    def test_unconfirmed_fulfillment(self):
        with opened() as (w,wr,out):
            start,p=halfs()
            w.event(PAUSE,p,SID);w.event(START,start,SID)
            n=json.loads(out.getvalue()[:-1])["id"]
            wr.write(encode({"id":n,"sessionId":"foreign","result":{}}))
            with self.assertRaisesRegex(Stop,"FULFILL_ACK"):w.pump()
            proof=w.source.rpc("SUMMARY")
            self.assertEqual([proof[k] for k in ("reads","acks","terminals")],[1,0,0])
            self.assertEqual(w.correlation["fulfillAck"],0)

    def test_actual_collector(self):
        for case in ("normal","fifth","all"):
            result={};roles=[]
            def exercise(row):
                role=("PROBE","MEASURE")[len(roles)]
                roles.append(role)
                row.update(inside_boundary=True,binary="modeled")
                drive(closed.service.Wire,row,role,case)
                row.update(unit_collected=True,root_removed=True,unit_exit="CLEAN")
            with patch.object(closed.service,"exercise",exercise),self.assertRaisesRegex(Stop,"TRACE_BIND"):
                closed.collector.collect(result)
            r=result["measurement"];q=r["shutdown"]["pauseBinding"]
            self.assertEqual(roles,["PROBE","MEASURE"])
            self.assertEqual(result["phase"],"OFFLINE_AUDIT")
            self.assertTrue(r["shutdown"]["rootSelf"] and r["shutdown"]["eof"] and r["custom_font"])
            self.assertEqual([r[k] for k in ("reads","finished","acks","terminals","marked")],[5,5,5,5,1])
            self.assertEqual([q[k] for k in ("paired","fulfilled","fulfillAck","failSent")],[5,5,5,0])
            self.assertEqual(q["earlyPauses"],{"normal":0,"fifth":1,"all":5}[case])
            self.assertNotIn("fixture",result)
        row=closed.service.receipt()
        with self.assertRaisesRegex(Stop,"PAUSE_BIND"):
            drive(RetiredMeasure,row,"MEASURE","legacy")
        self.assertEqual((row["pauses"],row["paths"]["fixed"],row["cdp_denied"]),(5,1,1))

if __name__=="__main__":
    if sys.argv[1:2]==["--peer"]:
        peer(*sys.argv[2:])
    else:
        report=unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Controls))
        print(json.dumps({"groups":report.testsRun,"passed":report.wasSuccessful(),
                          "failed":[t.id().split(".")[-1] for t,_ in report.errors+report.failures],
                          "peer":"SYNTHETIC_CDP","source":"PRIVATE_HTTP_UNIX"}))
        sys.exit(int(not report.wasSuccessful()))
