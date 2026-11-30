"""Process pipe control; no browser launch. Five responses come from real private Unix HTTP."""
from pathlib import Path
import io,json,os,shutil,subprocess,sys,unittest
from contextlib import ExitStack,nullcontext
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"owned-page"),str(HERE.parent/"private-root-canary")]
from catalog import catalog,origin
import dispatcher as d
from runtime import Stop
import run
import protocol

ASSETS=[("/fixture","Document","text/html"),("/fixture.css","Stylesheet","text/css"),
        ("/fixture.js","Script","text/javascript"),("/font-a.ttf","Font","font/woff2"),
        ("/closed-prefetch.txt","Fetch","text/plain")]
KNOWN=catalog(HERE/"manifest-controls.pak")
URLS=sorted(KNOWN)
def peer(case):
    def write(obj):
        sys.stdout.buffer.write(json.dumps(obj).encode()+b"\0");sys.stdout.buffer.flush()
    def evt(name,p,s=None):write({"method":name,"params":p,**({"sessionId":s} if s else {})})
    def created(t):
        targets[t["targetId"]]=t;evt("Target.targetCreated",{"targetInfo":t})
    def attach(t,who,wait):
        sessions[t["targetId"]]=who
        evt("Target.attachedToTarget",{"targetInfo":t,"sessionId":who,**({"waitingForDebugger":wait} if wait is not None else {})})
    def issue(i):
        path,typ,_=ASSETS[i]
        if case=="bad_path" and i==0:path="/private?secret"
        req={"method":"GET","url":d.BASE+path,"headers":{"Sec-Purpose":"prefetch"} if i==4 else {}}
        if i==4 and case=="no_marker":req["headers"]={}
        if case=="credential" and i==1:req["headers"]["Authorization"]="secret"
        ss=ws[0]["targetId"]+"-s" if i==0 and case=="worker_fetch" else sid
        evt("Network.requestWillBeSent",{"frameId":frame,"loaderId":loader,"requestId":"net"+str(i),"request":req,
            "documentURL":d.DOC,"type":typ},sid)
        evt("Fetch.requestPaused",{"frameId":"other" if i==1 and case=="bad_frame" else frame,
            "networkId":"net"+str(i),"requestId":"pause"+str(i),"request":req,"resourceType":typ},ss)
    targets={"root":{"type":"browser","targetId":"root","url":""}}
    sessions={};ws=[];resumed=set();ctx=page=sid=frame=loader=None;number=0;issued=False;actual={}
    for _ in range(400):
        data=bytearray()
        while True:
            c=sys.stdin.buffer.read(1)
            if not c:return
            if c==b"\0":break
            data.extend(c)
        m=json.loads(data);op=m["method"];p=m["params"];s=m.get("sessionId");r={}
        if op=="Browser.getVersion":r={"product":"Chrome/158.0.8127.36"}
        elif op=="Target.getTargetInfo":r={"targetInfo":targets["root"]}
        elif op=="Target.getBrowserContexts":r={"browserContextIds":[],"defaultBrowserContextId":"default"}
        elif op=="Target.setAutoAttach" and s is None:
            if case!="empty":
                for i in range(9 if case=="overflow" else 2):
                    t={"targetId":"w"+str(i),"type":"service_worker","url":URLS[i%2],
                       "attached":True,"browserContextId":"default","canAccessOpener":False}
                    if i==1 and case=="missing_relationship":del t["canAccessOpener"]
                    if i==1 and case=="unknown":t["url"]="chrome-extension://unknown/private"
                    if i==1 and case=="other_entry":t["url"]+="/private"
                    if i==1 and case=="mutate_to_page":t.update(targetId="w0",type="page")
                    if i==1 and case=="site":t["url"]="https://private.invalid/"
                    if i==1 and case=="foreign_context":t["browserContextId"]="other"
                    if i==1 and case=="dedicated":t["type"]="worker"
                    if i==1 and case=="shared":t["type"]="shared_worker"
                    if i==1 and case=="mutate_type":t.update(targetId="w0",type="shared_worker")
                    if case=="mutate_url" and i==1:t["targetId"]="w0"
                    if case=="mutate_context" and i==1:t.update(targetId="w0",browserContextId="other")
                    if case=="parent" and i==1:t["parentFrameId"]="frame"
                    ws.append(t)
                    attach(t,"w0-s" if case=="alias" else t["targetId"]+"-s",
                           None if case=="missing_wait" else case not in ("two_active","mixed") or case=="mixed" and i==0)
        elif op=="Target.setAutoAttach":assert s==sid
        elif op=="Target.setDiscoverTargets":
            assert p=={"discover":True,"filter":[{}]};created(targets["root"])
            for t in ws:created(t)
            if case=="retained":evt("Target.detachedFromTarget",{"targetId":"w0","sessionId":"w0-s"})
        elif op=="Target.getTargets":
            r={"targetInfos":[t for t in targets.values() if p["filter"]==[{}] or t["type"]=="page"]}
        elif op=="Target.createBrowserContext":
            number+=1;ctx="ctx"+str(number);r={"browserContextId":ctx}
        elif op=="Target.createTarget":
            assert p=={"url":"about:blank","browserContextId":ctx}
            page="page"+ctx;sid="s"+ctx;frame="f"+ctx;loader="l"+ctx
            if number==3 and case=="late":
                attach({**ws[0],"targetId":"late"},"late-s",True)
            if number==3 and case=="fixture_association":
                evt("Target.targetInfoChanged",{"targetInfo":{**ws[0],"browserContextId":ctx}})
            t={"type":"page","targetId":page,"url":"about:blank","browserContextId":ctx}
            created({**t,"type":"tab","targetId":"t"+ctx});created(t);attach(t,sid,True);r={"targetId":page}
        elif op=="Target.disposeBrowserContext":
            assert p=={"browserContextId":ctx}
            evt("Target.detachedFromTarget",{"targetId":page,"sessionId":sid});del sessions[page]
            for k in (page,"t"+ctx):del targets[k];evt("Target.targetDestroyed",{"targetId":k})
            ctx=page=sid=None
        elif op in ("Network.enable","Fetch.enable","DOM.enable","CSS.enable"):assert s==sid
        elif op=="Page.getFrameTree":
            assert s==sid;r={"frameTree":{"frame":{"id":frame,"loaderId":loader,"url":d.DOC if number==3 and issued else "about:blank"}}}
        elif op=="Runtime.runIfWaitingForDebugger":
            assert s==sid and s not in resumed;resumed.add(s)
        elif op=="Page.navigate":
            assert s==sid and sid in resumed and p["url"]==["chrome://sandbox/",protocol.FIXTURE,d.DOC][number-1]
            r={"frameId":frame,"loaderId":loader}
            if number==2:
                req={"method":"GET","url":protocol.DENIED}
                evt("Network.requestWillBeSent",{"request":req,"frameId":frame,"loaderId":loader,"type":"Image","requestId":"image"},s)
                evt("Fetch.requestPaused",{"request":req,"frameId":frame,"resourceType":"Image","requestId":"abort","networkId":"image"},s)
            if number==3:
                if case=="nav_loader":r["loaderId"]="foreign"
                issued=True
                for i in range(5):issue(i)
        elif op=="Fetch.failRequest":
            if p["requestId"]=="abort":
                assert p=={"requestId":"abort","errorReason":"BlockedByClient"} and s==sid
                evt("Network.loadingFailed",{"type":"Image","requestId":"image","errorText":"net::ERR_BLOCKED_BY_CLIENT"},s)
            else:assert p["errorReason"]=="BlockedByClient"
        elif op=="Fetch.fulfillRequest":
            assert s==sid and number==3
            import base64,hashlib
            i=int(p["requestId"].removeprefix("pause"));path,typ,mime=ASSETS[i]
            body=base64.b64decode(p["body"],validate=True);hs={h["name"].lower():h["value"] for h in p["responseHeaders"]}
            assert p["responseCode"]==200 and hs["content-type"]==mime and int(hs["content-length"])==len(body)
            if i==3:assert body[:4]==b'wOF2' and hashlib.sha256(body).hexdigest()=='a75044e4dab293c1ac7f8eba9f20df03f183f41b9319054f43b955959981632a'
            assert i not in actual;actual[i]=True
            evt("Network.responseReceived",{"frameId":frame,"loaderId":loader,"requestId":"net"+str(i),
                "response":{"url":d.BASE+path,"status":200,"mimeType":mime}},s)
            evt("Network.loadingFinished",{"requestId":"net"+str(i)},s)
            if case=="wrong_ack" and i==0:write({"id":m["id"],"sessionId":"foreign","result":{}});continue
        elif op=="Runtime.evaluate":
            assert s==sid and p["expression"]==[protocol.SANDBOX,protocol.RENDER,d.OBSERVE][number-1]
            r={"result":{"value":number!=3 or len(actual)==5}}
        elif op=="DOM.getDocument":r={"root":{"nodeId":1}}
        elif op=="DOM.querySelector":r={"nodeId":2}
        elif op=="CSS.getPlatformFontsForNode":r={"fonts":[{"isCustomFont":True,"glyphCount":10}]}
        elif op=="Browser.close":
            assert ctx is None and len(resumed)==3 and len(actual)==5 and all(x not in resumed for x in sessions.values())
            for k,v in sessions.items():evt("Target.detachedFromTarget",{"targetId":k,"sessionId":v})
            for k in targets:evt("Target.targetDestroyed",{"targetId":k})
        else:raise AssertionError("unexpected controller command")
        write({"id":m["id"],"result":r,**({"sessionId":s} if s else {})})
        if op=="Browser.close":return

CASES={"empty":"PASS","known_paused":"PASS","two_active":"ACTIVE_PROFILE_ACCESS_UNPROVEN","mixed":"ACTIVE_PROFILE_ACCESS_UNPROVEN",
       "unknown":"ORIGIN_UNPROVEN","other_entry":"ORIGIN_UNPROVEN","site":"ORIGIN_UNPROVEN","foreign_context":"CONTEXT_UNPROVEN",
       "dedicated":"ORIGIN_UNPROVEN","shared":"ORIGIN_UNPROVEN","mutate_type":"TYPE_MUTATION","mutate_to_page":"TYPE_MUTATION","mutate_url":"URL_MUTATION","mutate_context":"CONTEXT_MUTATION","parent":"RELATION",
       "alias":"SESSION_ALIAS","missing_wait":"WAIT_SCHEMA","retained":"DETACHED_ABSENCE_UNPROVEN","overflow":"CAPACITY",
       "late":"LATE_OR_UNSEEN","fixture_association":"CONTEXT_MUTATION","bad_path":"BROKER_NETWORK","nav_loader":"BROKER_FRAME","missing_relationship":"RELATION","bad_frame":"BROKER_REQUEST",
       "credential":"BROKER_POLICY","worker_fetch":"BROKER_REQUEST","no_marker":"BROKER_POLICY","wrong_ack":"BROKER_ACK"}

def check(case):
    p=subprocess.Popen([sys.executable,"-I","-B",__file__,"peer",case],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env={"PATH":"/usr/bin:/bin","LANG":"C"},close_fds=True)
    r=run.receipt();w=d.FiveWire(p,r,KNOWN);status="PASS"
    try:w.exercise();w.drain();assert w.ended()
    except Stop as e:status=r["workers"]["failure"] if str(e)=="WORKER_INVENTORY" else str(e)
    finally:
        p.stdin.close();p.wait(timeout=4);p.stdout.close()
    assert p.returncode==0,(case,p.returncode)
    assert status==CASES[case],(case,status)
    assert not r["score_adopted"] and not r["live_enabled"]
    if status=="PASS":
        assert r["five"]["complete"] and r["five"]["source_closed"] and r["abort_acks"]==1
        assert [r["five"][k] for k in ("reads","finished","marked","acks","terminals")]==[5,5,1,5,5]
    if case in ("bad_path","bad_frame","credential","worker_fetch","no_marker","wrong_ack"):
        assert r["five"]["source_removed"]
    if case=="bad_path":assert r["five"]["denied"]=={"redacted":1,"fixed":0,"missing":0}
    if status=="ACTIVE_PROFILE_ACCESS_UNPROVEN":assert len(r["workers"]["rows"])==2 and not r["page_targets"]
    assert all(x not in json.dumps(r) for x in ("chrome-extension:","ctx1","/private","private.invalid","service_worker.js"))
    return status,r

class Cases(unittest.TestCase):
    def wrapper(self,case,status):
        real_popen=subprocess.Popen
        children=[]
        def launch(args,**kwargs):
            child=real_popen(args,**kwargs)
            if "service" in args:children.append(child)
            return child
        def build(root,*_):
            folder=root/"opt/google/chrome";folder.mkdir(parents=True)
            shutil.copyfile(HERE/"manifest-controls.pak",folder/"resources.pak")
            return "08d5a3fba3197010b28113da201bd31a49b4439619dbf558f8040e4015c787bb"
        with ExitStack() as stack:
            for name,value in {"host":lambda:None,"absent":lambda:not children or children[0].poll() is not None,
                    "compile_native":lambda *a,**kwargs:None,"boundary_record":lambda root:"synthetic","build":build,
                    "manager_proof":lambda root:None,"sentinels":nullcontext,
                    "unit_args":lambda root:[sys.executable,"-I","-B",__file__,"service",case]}.items():
                stack.enter_context(patch.object(run,name,value))
            stack.enter_context(patch.object(subprocess,"Popen",launch))
            r=run.receipt()
            try:run.exercise(r);result="PASS"
            except Stop as exc:result=str(exc)
            self.assertEqual(result,status)
            self.assertEqual(len(children),1)
            self.assertEqual(children[0].returncode,0)
            self.assertTrue(r["root_removed"] and r["unit_collected"] and children[0].stdin.closed and children[0].stdout.closed)
    def test_wrapper_cleanup_pass(self):self.wrapper("known_paused","PASS")
    def test_wrapper_cleanup_stop(self):self.wrapper("two_active","WORKER_INVENTORY")
    def test_worker_commands(self):
        w=d.FiveWire(None,run.receipt(),KNOWN);w.workers["held"]="w0"
        for method in ("Runtime.runIfWaitingForDebugger","Fetch.fulfillRequest","Fetch.continueRequest","Target.closeTarget"):
            with self.assertRaisesRegex(Stop,"WORKER_INVENTORY"):w.send(method,{},"held")
        with self.assertRaisesRegex(Stop,"WORKER_INVENTORY"):w.send("Target.closeTarget",{"targetId":"w0"})
        self.assertEqual(w.seq,0)
    def test_native_argv(self):
        base=(HERE.parent/"checked-view-write"/"inside.c").read_bytes()
        final=(HERE/"inside.c").read_bytes()
        extra=b'\n        "--disable-component-extensions-with-background-pages",'
        self.assertEqual(final.count(extra),1)
        self.assertEqual(final.replace(extra,b""),base)
        self.assertIn(b'execve(args[0],args,env);',final)
        self.assertIn(b'"PATH=/nonexistent","LANG=C","HOME=/work/profile","TMPDIR=/work",NULL',final)

    def test_broker_child_environment(self):
        original=subprocess.Popen
        seen=[]
        def launch(args,**kwargs):
            seen.append((set(kwargs["env"]),kwargs["close_fds"],kwargs["cwd"]))
            return original(args,**kwargs)
        with patch.dict(os.environ,{"PB_SYNTHETIC_SENTINEL":"dummy"}),patch.object(subprocess,"Popen",launch):
            sidecar=d.Sidecar("owned","frame")
            self.assertTrue(sidecar.close(True))
        self.assertEqual(seen,[({"PATH","LANG","TMPDIR"},True,"/")])

    def test_page_feature_controls(self):
        # Preserve site semantics. The fixture uses declarative prefetch and
        # intentionally forbids workers with its own CSP. Test no browser-wide
        # worker or prefetch switch is introduced via any launcher override.
        args=(HERE/"inside.c").read_text().split("char *args[]=",1)[1].split("char *env[]=",1)[0]
        self.assertNotIn('"--disable-extensions"',args)
        self.assertNotIn("--disable-features",args)
        self.assertNotIn("--enable-features",args)
        self.assertNotIn("no-sandbox",args)
        from hashlib import sha256
        path=HERE.parent/"closed-resource-broker"/"resources.mjs"
        self.assertEqual(sha256(path.read_bytes()).hexdigest(),"ddc83f1cf01f5ed8d959dfeac161695e277ad23ad3c4698c54bf0f362e7f009f")
        self.assertIn('<link rel="prefetch" href="/closed-prefetch.txt">',path.read_text())
        self.assertIn("worker-src 'none'",path.read_text())

    def test_admission_rejections(self):
        sha="a"*40
        env=dict(GITHUB_REPOSITORY="sakutakajp/pagebench",GITHUB_ACTIONS="true",PB_HOSTED="github-hosted",
                 RUNNER_OS="Linux",RUNNER_ARCH="X64",GITHUB_REF="refs/heads/"+run.BRANCH,
                 GITHUB_RUN_ATTEMPT="1",GITHUB_EVENT_NAME="push",GITHUB_SHA=sha)
        event=dict(created=True,forced=False,deleted=False,before="0"*40,ref=env["GITHUB_REF"],after=sha,
                   head_commit=dict(id=sha,message=run.SUBJECT),repository=dict(full_name=env["GITHUB_REPOSITORY"]))
        self.assertTrue(run.admitted(env,event,sha))
        for name,value in [("GITHUB_REF","refs/heads/main"),("GITHUB_RUN_ATTEMPT","2"),("GITHUB_SHA","b"*40),
                           ("GITHUB_EVENT_NAME","workflow_dispatch"),("GITHUB_TOKEN","dummy"),("GH_TOKEN","dummy"),
                           ("PB_HOSTED","self-hosted")]:
            self.assertFalse(run.admitted({**env,name:value},event,sha))
        for name,value in [("created",False),("forced",True),("deleted",True),("before","1"*40),
                           ("after","c"*40),("head_commit",dict(id=sha,message="different"))]:
            self.assertFalse(run.admitted(env,{**event,name:value},sha))

    def test_catalog(self):
        self.assertEqual(set(KNOWN.values()),{"SPEECH","GEMINI"})
        for u,n in KNOWN.items():
            self.assertEqual(origin(u,{}),n+"_ENTRY_UNATTESTED")
            self.assertEqual(origin(u+"?private",KNOWN),n+"_OTHER_ENTRY")
        self.assertEqual(origin("chrome-extension://untrusted/private",KNOWN),"UNVERIFIED_EXTENSION")
for name in CASES:setattr(Cases,"test_"+name,lambda self,n=name:check(n) and None)
if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="peer":peer(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=="service":
        sys.stdout.buffer.write(b"PB1 ISOLATED\n");sys.stdout.buffer.flush()
        assert sys.stdin.buffer.read(1)==b"G";peer(sys.argv[2])
    else:
        suite=unittest.defaultTestLoader.loadTestsFromTestCase(Cases)
        expected={t._testMethodName for t in suite}
        result=unittest.TextTestRunner(stream=io.StringIO()).run(suite)
        failed=sorted({getattr(test,"_testMethodName","UNKNOWN") for test,_ in result.errors+result.failures})
        success=result.wasSuccessful() and result.testsRun==len(expected) and not result.skipped and not result.expectedFailures
        print(json.dumps({"component_controls":result.testsRun,"passed":success,"failed":[n if n in expected else "UNKNOWN" for n in failed]}))
        raise SystemExit(int(not success))
