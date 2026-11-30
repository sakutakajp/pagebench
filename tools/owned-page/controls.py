"""Production controller over a pair of real pipes with a synthetic protocol peer."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"private-root-canary")]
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
        elif method=="Target.setAutoAttach":
            assert p==owned.capture(owned.CHILD if ss else owned.ROOT)
        elif method=="Target.setDiscoverTargets":
            assert p=={"discover":True,"filter":[{}]}
            created(targets["root"])
            if case=="implicit_page": created({"type":"page","targetId":"secret","url":"about:blank"})
            if case=="worker": created({"type":"service_worker","targetId":"secret"})
            if case=="unknown": created({"type":"private-type","targetId":"secret"})
            if case=="foreign_root": created({"type":"browser","targetId":"secret"})
            if case in ("ui","unpaused","missing","unbound_reattach"):
                ui={"type":"browser_ui","targetId":"secret","url":"redacted"}
                created(ui)
                if case!="missing": attach(ui,"UI",case!="unpaused")
                if case=="unbound_reattach": attach(ui,"UI-NEW",False)
        elif method=="Target.getTargets":
            rules=p["filter"]
            assert rules in (owned.ALL,owned.PAGE_ONLY)
            r={"targetInfos":[t for t in targets.values() if matches(rules,t["type"])]}
            if case=="inventory_gap" and rules==owned.ALL: r={"targetInfos":[]}
        elif method=="Target.createBrowserContext":
            assert p=={"disposeOnDetach":True}
            contexts+=1; current="c"+str(contexts); r={"browserContextId":current}
        elif method=="Target.createTarget":
            assert p=={"url":"about:blank","browserContextId":current}
            page="p"+current;sid="s"+current
            info={"type":"page","targetId":page,"browserContextId":current,"url":"about:blank"}
            tab={**info,"type":"tab","targetId":"t"+current}
            if case=="foreign_tab": tab["browserContextId"]="foreign"
            created(tab)
            if case=="attach_first": attach(info,sid); created(info)
            elif case=="reply_first":
                def after(): created(info); attach(info,sid)
            else:
                created(info);attach(info,sid,case!="unpaused_page")
            r={"targetId":page if case!="mismatch" else "foreign"}
            if case=="second_page": created({**info,"targetId":"other"})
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
                if case=="foreign_frame": net["frameId"]="foreign"
                event("Network.requestWillBeSent",net,sid)
                event("Fetch.requestPaused",{"request":req,"frameId":"f"+current,"networkId":"n","requestId":"h","resourceType":"Image"},sid)
            if case=="early_detach": event("Target.detachedFromTarget",{"sessionId":sid,"targetId":page})
        elif method=="Fetch.failRequest":
            assert ss==sid and p=={"requestId":"h","errorReason":"BlockedByClient"}
            if case!="no_terminal":event("Network.loadingFailed",{"requestId":"n","type":"Image","errorText":"net::ERR_BLOCKED_BY_CLIENT"},sid)
        elif method=="Runtime.evaluate":
            assert ss==sid and p["expression"]==(protocol.SANDBOX if contexts==1 else protocol.RENDER)
            r={"result":{"value":case!="no_sandbox" or contexts!=1}}
        elif method=="Browser.close":
            assert contexts==2 and current is None and len(resumed)==2
            for k,s in attached.items(): event("Target.detachedFromTarget",{"targetId":k,"sessionId":s})
            for k in targets: event("Target.targetDestroyed",{"targetId":k})
        else: raise ValueError("COMMAND")
        emit({"id":m["id"],"result":r,**({"sessionId":ss} if ss else {})})
        if after: after()
        if method=="Browser.close": return

class Controls(unittest.TestCase):
    def record(self,case):
        p=subprocess.Popen([sys.executable,"-I","-B",__file__,"peer",case],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        r=run.receipt();w=owned.OwnedWire(p,r);status="PASS"
        try:
            w.exercise();w.drain();self.assertTrue(w.ended())
        except Stop as exc:
            status=str(exc)
        finally:
            p.stdin.close();p.wait(timeout=3);p.stdout.close()
        self.assertNotIn("secret",json.dumps(r));self.assertNotIn("about:blank",json.dumps(r))
        return status,r
    def check(self,case,expected):
        status,r=self.record(case)
        self.assertEqual(status,expected)
        if expected=="PASS":
            self.assertTrue(r["renderer_sandbox"] and r["rendered"] and r["terminal_verified"])
            self.assertEqual([r["page_targets"],r["observed_http"],r["cdp_denied"],r["abort_acks"]],[2,1,1,1])
            self.assertTrue(all(r["target_lifecycle"][k] for k in ("probe_bound","fixture_bound")))
        else:
            self.assertFalse(r["score_adopted"])
    def test_filters(self):
        for kind in ("browser","tab","page","browser_ui","service_worker","unknown"):
            self.assertTrue(matches(owned.ALL,kind))
            self.assertEqual(matches(owned.PAGE_ONLY,kind),kind=="page")
            self.assertEqual(matches(owned.ROOT,kind),kind not in ("tab","browser"))
        self.assertFalse(matches([{"type":"page","exclude":True},{}],"page"))
    def test_original_failure(self):
        r=run.receipt();w=protocol.Wire(None,r)
        with self.assertRaisesRegex(Stop,"^TARGET_TYPE$"):
            w.event("Target.targetCreated",{"targetInfo":{"type":"browser_ui"}},None)
        self.assertEqual(r["page_targets"],0)

CASES={"clean":"PASS","ui":"PASS","attach_first":"PASS","reply_first":"PASS","implicit_page":"TARGET_FOREIGN",
       "unknown":"TARGET_UNEXPECTED","worker":"TARGET_UNEXPECTED","foreign_root":"TARGET_ROOT","missing":"TARGET_UNPROVEN",
       "unpaused":"TARGET_NOT_PAUSED","unpaused_page":"TARGET_NOT_PAUSED","unbound_reattach":"TARGET_ATTACHMENT",
       "inventory_gap":"TARGET_INVENTORY","mismatch":"TARGET_EXTRA","foreign_tab":"TARGET_FOREIGN",
       "second_page":"TARGET_EXTRA","early_detach":"TARGET_LOST","no_sandbox":"CHROME_SANDBOX",
       "no_terminal":"FIXTURE_CHECK","foreign_frame":"FIXTURE_CHECK"}
for name,expected in CASES.items():
    setattr(Controls,"test_"+name,lambda self,n=name,e=expected:self.check(n,e))
if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="peer":peer(sys.argv[2])
    else:
        result=unittest.TestResult();unittest.defaultTestLoader.loadTestsFromTestCase(Controls).run(result)
        failures=[case._testMethodName.removeprefix("test_") for case,_ in result.errors+result.failures]
        print(json.dumps({"controls":result.testsRun,"passed":result.wasSuccessful(),"failed":failures}))
        sys.exit(not result.wasSuccessful())
