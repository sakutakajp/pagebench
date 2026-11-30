"""Production controller over a pair of real pipes with a synthetic protocol peer."""
import json
import tempfile
from contextlib import ExitStack, nullcontext
from unittest.mock import patch
from pathlib import Path
import subprocess
import sys
import unittest

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"owned-page"),str(HERE.parent/"private-root-canary")]
import startup
import owned
import protocol
import run
from runtime import Stop

def matches(entries,kind):
    return next((not row.get("exclude",False) for row in entries if row.get("type",kind)==kind),False)

def peer(case):
    write=sys.stdout.buffer
    read=sys.stdin.buffer
    contexts=0
    current=page=sid=None
    attached={}
    targets={"root":{"targetId":"root","type":"browser","url":""}}
    guarded=set()
    resumed=set()
    def emit(row):
        write.write(json.dumps(row).encode()+b"\0");write.flush()
    def event(name,p,session=None):
        emit({"method":name,"params":p,**({"sessionId":session} if session else {})})
    def created(info):
        targets[info["targetId"]]=info
        event("Target.targetCreated",{"targetInfo":info})
    def attach(info,session,paused=True):
        attached[info["targetId"]]=session
        event("Target.attachedToTarget",{"sessionId":session,"targetInfo":info,"waitingForDebugger":paused})
    worker={"type":"service_worker","targetId":"private-worker","browserContextId":"default",
            "attached":True,"url":"chrome-extension://opaque-private-test/worker.js"}
    if case.startswith("shared_"): worker["type"]="shared_worker"
    if case.startswith("dedicated_"): worker["type"]="worker"
    if case=="foreign_default": worker["browserContextId"]="outside"
    if case=="owner_hint": worker["openerId"]="unowned"
    if case=="no_context": del worker["browserContextId"]
    def startup_event():
        data={"targetInfo":worker,"sessionId":"private-sid"}
        if not case.endswith("_missing"):
            data["waitingForDebugger"]=not (case.endswith("_false") or case.startswith("close_"))
        if case=="malformed_wait": data["waitingForDebugger"]=1
        if case=="create_first": created(worker)
        attached["private-worker"]="private-sid"
        event("Target.attachedToTarget",data,"nested" if case=="nested" else None)
        if case!="create_first": created(worker)
    for _ in range(400):
        data=bytearray()
        while True:
            ch=read.read(1)
            if not ch: return
            if ch==b"\0": break
            data.extend(ch)
        m=json.loads(data);method=m["method"];p=m["params"];ss=m.get("sessionId")
        r={};after=None
        if method=="Browser.getVersion": r={"product":"Chrome/158.0.8127.36"}
        elif method=="Target.getTargetInfo": r={"targetInfo":targets["root"]}
        elif method=="Target.getBrowserContexts":
            assert ss is None and p=={}
            r={"browserContextIds":["foreign"] if case=="existing_context" else []}
            if case!="no_default": r["defaultBrowserContextId"]="default"
        elif method=="Target.setAutoAttach":
            assert p==owned.capture(owned.CHILD if ss else owned.ROOT)
        elif method=="Target.setDiscoverTargets":
            assert p=={"discover":True,"filter":[{}]}
            created(targets["root"])
            if case!="none" and case!="late_fixture": startup_event()
        elif method=="Target.getTargets":
            rules=p["filter"]
            assert rules in (owned.ALL,owned.PAGE_ONLY)
            r={"targetInfos":[t for t in targets.values() if matches(rules,t["type"])]}
            if case=="snapshot_unattached" and "private-worker" in targets and rules==owned.ALL:
                r["targetInfos"]=[{**t,"attached":False} if t.get("targetId")=="private-worker" else t for t in r["targetInfos"]]
        elif method=="Target.closeTarget":
            assert p=={"targetId":"private-worker"} and ss is None and contexts==0
            assert case.endswith("_false") or case.startswith("close_") or case in ("no_default","no_context")
            r={"success":case!="close_negative"}
            def gone():
                if case!="close_no_detach":
                    event("Target.detachedFromTarget",{"targetId":"private-worker","sessionId":"private-sid"})
                    del attached["private-worker"]
                if case!="close_no_destroy":
                    event("Target.targetDestroyed",{"targetId":"private-worker"})
                    if case!="close_stale": del targets["private-worker"]
                if case=="close_restart": created({**worker,"targetId":"another"})
            if case=="close_after_reply": after=gone
            elif case!="close_negative": gone()
        elif method=="Target.createBrowserContext":
            assert p=={"disposeOnDetach":True}
            contexts+=1; current="default" if case=="default_reuse" else "c"+str(contexts); r={"browserContextId":current}
        elif method=="Target.createTarget":
            assert p=={"url":"about:blank","browserContextId":current}
            page="p"+current;sid="s"+current
            if contexts==2:
                if case=="late_fixture": startup_event()
                if case=="late_alias":
                    event("Target.targetInfoChanged",{"targetInfo":{**worker,"browserContextId":current}})
                if case=="late_parent":
                    event("Target.targetInfoChanged",{"targetInfo":{**worker,"parentFrameId":page}})
                if case=="page_reuses_worker": page="private-worker"
                if case=="session_reuses_worker": sid="private-sid"
                if case=="late_unpause":
                    event("Target.attachedToTarget",{"targetInfo":worker,"sessionId":"new","waitingForDebugger":False})
                if case=="worker_fetch":
                    event("Fetch.requestPaused",{"requestId":"abort-h","request":{"method":"GET","url":"https://opaque-private.invalid/private"}}, "private-sid")
                if case=="lost_worker":
                    event("Target.detachedFromTarget",{"sessionId":"private-sid","targetId":"private-worker"})
            info={"type":"page","targetId":page,"browserContextId":current,"url":"about:blank"}
            tab={**info,"type":"tab","targetId":"t"+current}
            created(tab)
            created(info); attach(info,sid)
            r={"targetId":page}
        elif method=="Target.disposeBrowserContext":
            assert p=={"browserContextId":current}
            event("Target.detachedFromTarget",{"targetId":page,"sessionId":sid})
            del attached[page]
            for key in [page,"t"+current]:
                event("Target.targetDestroyed",{"targetId":key});del targets[key]
            current=page=sid=None
        elif method=="Page.getFrameTree":
            assert ss==sid
            r={"frameTree":{"frame":{"id":"f"+current,"url":"about:blank"}}}
        elif method=="Fetch.enable":
            assert ss==sid and len(p["patterns"])==2;guarded.add(sid)
        elif method=="Network.enable": assert ss==sid
        elif method=="Runtime.runIfWaitingForDebugger":
            assert ss==sid and ss in guarded and ss not in resumed;resumed.add(sid)
        elif method=="Page.navigate":
            assert ss==sid and ss in resumed
            assert p["url"]==("chrome://sandbox/" if contexts==1 else protocol.FIXTURE)
            r={"frameId":"f"+current,"loaderId":"l"+current}
            if contexts==2:
                req={"method":"GET","url":protocol.DENIED}
                net={"frameId":"f"+current,"loaderId":"l"+current,"requestId":"n","request":req,"type":"Image"}
                event("Network.requestWillBeSent",net,sid)
                event("Fetch.requestPaused",{"request":req,"frameId":"f"+current,"networkId":"n","requestId":"h","resourceType":"Image"},sid)
        elif method=="Fetch.failRequest" and ss=="private-sid":
            assert case=="worker_fetch" and p=={"requestId":"abort-h","errorReason":"BlockedByClient"}
        elif method=="Fetch.failRequest":
            assert ss==sid and p=={"requestId":"h","errorReason":"BlockedByClient"}
            event("Network.loadingFailed",{"requestId":"n","type":"Image","errorText":"net::ERR_BLOCKED_BY_CLIENT"},sid)
        elif method=="Runtime.evaluate":
            assert ss==sid and p["expression"]==(protocol.SANDBOX if contexts==1 else protocol.RENDER)
            r={"result":{"value":True}}
        elif method=="Browser.close":
            assert contexts==2 and current is None and len(resumed)==2
            assert "private-sid" not in resumed and "private-sid" not in guarded
            for k,s in attached.items(): event("Target.detachedFromTarget",{"targetId":k,"sessionId":s})
            for k in targets: event("Target.targetDestroyed",{"targetId":k})
        else: raise ValueError("COMMAND")
        emit({"id":m["id"],"result":r,**({"sessionId":ss} if ss else {})})
        if after: after()
        if method=="Browser.close": return

class Controls(unittest.TestCase):
    def check(self,case,expected,original=False):
        p=subprocess.Popen([sys.executable,"-I","-B",__file__,"peer",case],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        r=run.receipt()
        w=(owned.OwnedWire if original else startup.StartupWire)(p,r)
        try:
            status="PASS"
            try:
                w.exercise();w.drain();self.assertTrue(w.ended())
            except Stop as exc:
                status=str(exc)
        finally:
            p.stdin.close();p.wait(timeout=3);p.stdout.close()
        self.assertEqual(status,expected)
        self.assertEqual(p.returncode,0)
        public=json.dumps(r)
        for value in ("private-worker","private-sid","opaque-private","about:blank","chrome-extension:"):
            self.assertNotIn(value,public)
        if original:
            self.assertEqual([r["target_lifecycle"][k] for k in ("stage","operation","event","kind")],
                             ["STARTUP","DISCOVER","ATTACHED","WORKER"])
            return
        wr=r["startup_worker"]
        if expected=="PASS":
            self.assertTrue(r["renderer_sandbox"] and r["rendered"] and r["terminal_verified"])
            self.assertEqual([r["observed_http"],r["cdp_denied"],r["abort_acks"]],[1,1,1])
            self.assertTrue(all(r["target_lifecycle"][k] for k in ("probe_bound","fixture_bound")))
            self.assertEqual(wr["commands_to_worker"],0)
            if case!="none":
                self.assertTrue(wr["discovery"] and wr["attachment"] and wr["detached"] and wr["destroyed"])
                if wr["disposition"]=="HELD":
                    self.assertEqual((wr["wait"],wr["context"]),("TRUE","DEFAULT"))
                    self.assertFalse(wr["close_ack"])
                else:
                    self.assertEqual(wr["disposition"],"REMOVED")
                    self.assertTrue(wr["close_ack"] and wr["absent"])
        else:
            self.assertFalse(r["score_adopted"] or r["terminal_verified"])
        if case=="worker_fetch":
            self.assertEqual((wr["commands_to_worker"],r["paths"]["redacted"]),(1,1))
        if case.endswith("_missing") or case=="malformed_wait": self.assertEqual(wr["wait"],"MISSING_OR_INVALID")
    def test_worker_cannot_be_used_for_fulfillment(self):
        w=startup.StartupWire(None,run.receipt());w.worker_session="held"
        for method in ("Fetch.fulfillRequest","Fetch.continueRequest","Runtime.runIfWaitingForDebugger"):
            with self.assertRaisesRegex(Stop,"^WORKER_COMMAND$"):
                w.send(method,{},"held")
        self.assertEqual(w.seq,0)

    def exercise_cleanup(self,case,expected):
        # Replace only service/host provisioning with a pipe peer. Production
        # controller, stop handling, actual child exit and directory removal run.
        original_popen=subprocess.Popen
        children=[]
        directories=[]
        with tempfile.TemporaryDirectory() as base, ExitStack() as stack:
            def create_dir(**_):
                d=Path(base)/"service";d.mkdir();directories.append(d);return str(d)
            def create_peer(args,**kwargs):
                child=original_popen(args,**kwargs);children.append(child);return child
            def absent():
                return not children or children[0].poll() is not None
            def binary(root,*_):
                root.mkdir();return "08d5a3fba3197010b28113da201bd31a49b4439619dbf558f8040e4015c787bb"
            for name,value in {"host":lambda:None,"absent":absent,"compile_native":lambda *a:None,
                "boundary_record":lambda r:"synthetic","build":binary,"manager_proof":lambda r:None,
                "unit_args":lambda r:[sys.executable,"-I","-B",__file__,"service",case],
                "sentinels":nullcontext}.items():
                stack.enter_context(patch.object(run,name,value))
            stack.enter_context(patch.object(run.tempfile,"mkdtemp",create_dir))
            stack.enter_context(patch.object(run.subprocess,"Popen",create_peer))
            r=run.receipt()
            status="PASS"
            try: run.exercise(r)
            except Stop as exc: status=str(exc)
            self.assertEqual(status,expected)
            self.assertEqual(len(children),1);self.assertEqual(children[0].poll(),0)
            self.assertTrue(children[0].stdin.closed and children[0].stdout.closed)
            self.assertEqual(len(directories),1);self.assertFalse(directories[0].exists())
            self.assertTrue(r["unit_collected"] and r["root_removed"] and r["unit_exit"]=="CLEAN")
            self.assertEqual(r["path_coverage"],"FIXTURE_SESSION_RECONCILED" if expected=="PASS" else "UNKNOWN")
    def test_held_teardown(self): self.exercise_cleanup("shared_true","PASS")
    def test_removed_teardown(self): self.exercise_cleanup("service_false","PASS")
    def test_failed_teardown(self): self.exercise_cleanup("service_missing","WORKER_WAIT")
    def test_slot59_order(self): self.check("service_true","TARGET_UNEXPECTED",original=True)

CASES={"none":"PASS","create_first":"PASS","no_context":"PASS","no_default":"PASS",
       "malformed_wait":"WORKER_WAIT","foreign_default":"WORKER_CONTEXT",
       "owner_hint":"WORKER_IDENTITY","nested":"WORKER_NESTED","default_reuse":"WORKER_CONTEXT",
       "existing_context":"WORKER_CONTEXT","close_after_reply":"PASS","close_negative":"WORKER_CLOSE",
       "close_no_detach":"WORKER_CLOSE_INCOMPLETE","close_no_destroy":"WORKER_CLOSE_INCOMPLETE",
       "close_stale":"TARGET_INVENTORY","close_restart":"WORKER_IDENTITY",
       "late_fixture":"WORKER_LATE","late_alias":"WORKER_IDENTITY","late_parent":"WORKER_IDENTITY",
       "page_reuses_worker":"WORKER_IDENTITY","session_reuses_worker":"WORKER_IDENTITY",
       "late_unpause":"WORKER_ATTACHMENT","worker_fetch":"UNEXPECTED_REQUEST","lost_worker":"WORKER_LOST",
       "snapshot_unattached":"WORKER_UNPROVEN"}
for kind in ("service","shared","dedicated"):
    for pause in ("true","false","missing"):
        CASES[kind+"_"+pause]="WORKER_KIND" if kind=="dedicated" else "WORKER_WAIT" if pause=="missing" else "PASS"
for name,expected in CASES.items():
    setattr(Controls,"test_"+name,lambda self,n=name,e=expected:self.check(n,e))
if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="service":
        sys.stdout.buffer.write(b"PB1 ISOLATED\n");sys.stdout.buffer.flush()
        if sys.stdin.buffer.read(1)!=b"G": sys.exit(1)
        peer(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=="peer":peer(sys.argv[2])
    else:
        result=unittest.TestResult();unittest.defaultTestLoader.loadTestsFromTestCase(Controls).run(result)
        failures=[case._testMethodName.removeprefix("test_") for case,_ in result.errors+result.failures]
        print(json.dumps({"worker_controls":result.testsRun,"passed":result.wasSuccessful(),"failed":failures}))
        sys.exit(not result.wasSuccessful())
