"""Process pipe control; no browser launch. Five responses come from real private Unix HTTP."""
from pathlib import Path
import io,json,os,shutil,subprocess,sys,unittest
from contextlib import ExitStack,nullcontext
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
PARENT=HERE.parent/"component-group"
sys.path[:0]=[str(HERE),str(PARENT),str(HERE.parent/"owned-page"),str(HERE.parent/"private-root-canary")]
from catalog import catalog,origin
import dispatcher as d
from rootwire import RootWire
from runtime import Stop
import run
import protocol

ASSETS=[("/fixture","Document","text/html"),("/fixture.css","Stylesheet","text/css"),
        ("/fixture.js","Script","text/javascript"),("/font-a.ttf","Font","font/woff2"),
        ("/closed-prefetch.txt","Fetch","text/plain")]
KNOWN=catalog(PARENT/"manifest-controls.pak")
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
    targets={"root":{"type":"browser","targetId":"root","url":"","title":"","attached":True,"canAccessOpener":False}}
    sessions={};ws=[];resumed=set();ctx=page=sid=frame=loader=None;number=0;issued=False;actual={};probe=False;self_reads=0
    for _ in range(400):
        data=bytearray()
        while True:
            c=sys.stdin.buffer.read(1)
            if not c:return
            if c==b"\0":break
            data.extend(c)
        m=json.loads(data);op=m["method"];p=m["params"];s=m.get("sessionId");r={}
        if op=="Browser.getVersion":r={"product":"Chrome/158.0.8127.36"}
        elif op=="Target.getTargetInfo":
            assert not p and s is None
            self_reads+=1
            t=targets["root"]
            if case=="wrong_self_session":write({"id":m["id"],"sessionId":"foreign","result":{"targetInfo":t}});continue
            if self_reads>1 and case=="self_replaced":t={**t,"targetId":"impostor"}
            if case=="self_default_context":t={**t,"browserContextId":"default"}
            r={"targetInfo":t}
        elif op=="Target.getBrowserContexts":
            listed=[ctx] if ctx else []
            if number and case=="context_survives" and not ctx:listed=["stale"]
            if ctx and case=="context_unlisted":listed=[]
            r={"browserContextIds":listed,"defaultBrowserContextId":"foreign" if number and case=="default_mutation" else "default"}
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
            assert p=={"discover":True,"filter":[{}]}
            t=targets["root"]
            if case!="root_missing":created(t)
            if case=="root_created_twice":created(t)
            if case=="root_foreign":created({**t,"targetId":"impostor"})
            if case=="root_as_page":created({**t,"type":"page"})
            if case=="root_attach":attach(t,"foreign",False)
            if case=="root_nested":evt("Target.targetCreated",{"targetInfo":t},"nested")
            if case=="root_change":evt("Target.targetInfoChanged",{"targetInfo":{**t,"title":"changed"}})
            if case=="root_early_destroy":evt("Target.targetDestroyed",{"targetId":"root"})
            for t in ws:created(t)
            if case=="retained":evt("Target.detachedFromTarget",{"targetId":"w0","sessionId":"w0-s"})
        elif op=="Target.getTargets":
            full=p["filter"]==[{}]
            rows=[t for t in targets.values() if t["type"]!="browser" and (full or t["type"]=="page")]
            if full and case=="root_present":rows.append(targets["root"])
            if full and case=="root_twice":rows.extend([targets["root"]]*2)
            if full and case=="snapshot_impostor":rows.append({**targets["root"],"targetId":"other"})
            if full and case=="snapshot_metadata":rows.append({**targets["root"],"attached":False})
            if full and case=="lost_worker" and ws:rows=[t for t in rows if t["targetId"]!=ws[0]["targetId"]]
            if full and number and page:
                if case=="lost_page":rows=[t for t in rows if t["type"]!="page"]
                if case=="lost_tab":rows=[t for t in rows if t["type"]!="tab"]
                if case=="extra_page":rows.append({**targets[page],"targetId":"extra"})
                if case=="duplicate_page":rows.append(targets[page])
                if case=="page_kind":rows=[{**t,"type":"tab"} if t["type"]=="page" else t for t in rows]
                if case=="snapshot_default":rows=[{**t,"browserContextId":"default"} if t["type"]=="page" else t for t in rows]
                if case=="page_detached":rows=[{**t,"attached":False} if t["type"]=="page" else t for t in rows]
            r={"targetInfos":rows}
        elif op=="Target.createBrowserContext":
            number+=1;ctx="ctx"+str(number);r={"browserContextId":ctx}
        elif op=="Target.createTarget":
            assert p=={"url":"about:blank","browserContextId":ctx,"forTab":False}
            page="page"+ctx;sid="s"+ctx;frame="f"+ctx;loader="l"+ctx
            if number==3 and case=="late":
                attach({**ws[0],"targetId":"late"},"late-s",True)
            if number==3 and case=="fixture_association":
                evt("Target.targetInfoChanged",{"targetInfo":{**ws[0],"browserContextId":ctx}})
            t={"type":"page","targetId":page,"url":"about:blank","browserContextId":ctx}
            t.update(attached=True,canAccessOpener=False)
            if case=="page_opener":t["openerId"]="foreign"
            created({**t,"type":"tab","targetId":"t"+ctx,"attached":False})
            if case=="attach_first":attach(t,sid,True);created(t)
            else:created(t);attach(t,sid,True)
            r={"targetId":page}
        elif op=="Target.disposeBrowserContext":
            assert p=={"browserContextId":ctx}
            evt("Target.detachedFromTarget",{"targetId":page,"sessionId":sid});del sessions[page]
            for k in (page,"t"+ctx):del targets[k];evt("Target.targetDestroyed",{"targetId":k})
            ctx=page=sid=None
        elif op in ("Network.enable","Fetch.enable","DOM.enable","CSS.enable"):assert s==sid
        elif op=="Page.getFrameTree":
            assert s==sid;r={"frameTree":{"frame":{"id":frame,"loaderId":loader,"url":"chrome://sandbox/" if number==1 and probe and case!="probe_url" else d.DOC if number==3 and issued else "about:blank"}}}
            if number==1 and probe:
                if case=="probe_loader":r["frameTree"]["frame"]["loaderId"]="other"
                if case=="probe_subframe":r["frameTree"]["childFrames"]=[{}]
        elif op=="Runtime.runIfWaitingForDebugger":
            assert s==sid and s not in resumed;resumed.add(s)
        elif op=="Page.navigate":
            assert s==sid and sid in resumed and p["url"]==["chrome://sandbox/",protocol.FIXTURE,d.DOC][number-1]
            r={"frameId":frame,"loaderId":loader}
            if number==1:probe=True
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
            if case=="ack_first":write({"id":m["id"],"sessionId":s,"result":{}})
            evt("Network.responseReceived",{"frameId":frame,"loaderId":loader,"requestId":"net"+str(i),
                "response":{"url":d.BASE+path,"status":200,"mimeType":mime}},s)
            evt("Network.loadingFinished",{"requestId":"net"+str(i)},s)
            if case=="ack_first":continue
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

CASES.update(dict(root_present="PASS",attach_first="PASS",ack_first="PASS",self_replaced="ROOT_ID",
    self_default_context="ROOT_METADATA",wrong_self_session="CDP_COMMAND",root_missing="ROOT_DISCOVERY_MISSING",root_created_twice="ROOT_DISCOVERY_REUSE",
    root_foreign="ROOT_ID",root_as_page="ROOT_METADATA",root_attach="ROOT_ATTACHMENT",root_nested="ROOT_EVENT_SCOPE",
    root_change="ROOT_CHANGED",root_early_destroy="ROOT_DESTROY_ORDER",root_twice="ROOT_SNAPSHOT_DUPLICATE",
    page_opener="NONROOT_RELATION",context_survives="CONTEXT_INVENTORY",context_unlisted="CONTEXT_INVENTORY",default_mutation="CONTEXT_INVENTORY",snapshot_impostor="ROOT_ID",snapshot_metadata="ROOT_METADATA",probe_url="TARGET_FRAME",probe_loader="TARGET_FRAME",
    probe_subframe="TARGET_FRAME"))
DIFF=dict(lost_worker="missing",lost_page="missing",lost_tab="missing",extra_page="extra",duplicate_page="duplicates",
          page_kind="kind",snapshot_default="context",page_detached="attachment")
CASES.update(dict.fromkeys(DIFF,"NONROOT_DIFFERENCE"))

def check(case):
    p=subprocess.Popen([sys.executable,"-I","-B",__file__,"peer",case],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env={"PATH":"/usr/bin:/bin","LANG":"C"},close_fds=True)
    r=run.receipt();w=RootWire(p,r,KNOWN);status="PASS"
    try:w.exercise();w.drain();assert w.ended()
    except Stop as e:status=r["workers"]["failure"] if str(e)=="WORKER_INVENTORY" else r["root_inventory"]["fault"] if str(e)=="TARGET_INVENTORY" else str(e)
    finally:
        p.stdin.close();p.wait(timeout=4);p.stdout.close()
    assert p.returncode==0,(case,p.returncode)
    assert status==CASES[case],(case,status)
    assert not r["score_adopted"] and not r["live_enabled"]
    q=r["root_inventory"]
    if case in DIFF:assert q["nonroot"][DIFF[case]]==1
    if status=="PASS":
        assert q["contexts_created"]==q["contexts_retired"]==3
        assert q["bound"] and q["discovered"] and q["destroyed"] and q["self_reads"]==1+q["checks"]
        assert q["snapshot"]==("PRESENT" if case=="root_present" else "ABSENT") and q["probe_frame_verified"]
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
            shutil.copyfile(PARENT/"manifest-controls.pak",folder/"resources.pak")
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
    def test_parent_fails_pinned_root_omission(self):
        child=subprocess.Popen([sys.executable,"-I","-B",__file__,"peer","empty"],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            close_fds=True,env={"PATH":"/usr/bin:/bin","LANG":"C"})
        receipt=run.receipt()
        try:
            with self.assertRaisesRegex(Stop,"^TARGET_INVENTORY$"):
                d.FiveWire(child,receipt,KNOWN).exercise()
            self.assertEqual(receipt["page_targets"],0)
            self.assertEqual(receipt["workers"]["rows"],[])
            self.assertEqual(receipt["target_lifecycle"]["event"],"ALL_INVENTORY")
        finally:
            child.stdin.close(); child.wait(timeout=4); child.stdout.close()
        self.assertEqual(child.returncode,0)
    def test_wrapper_root_fault_teardown(self):self.wrapper("root_change","TARGET_INVENTORY")
    def test_wrapper_nonroot_fault_teardown(self):self.wrapper("lost_page","TARGET_INVENTORY")
    def test_wrapper_cleanup_pass(self):self.wrapper("known_paused","PASS")
    def test_wrapper_cleanup_stop(self):self.wrapper("two_active","WORKER_INVENTORY")
    def test_worker_commands(self):
        w=RootWire(None,run.receipt(),KNOWN);w.workers["held"]="w0"
        for method in ("Runtime.runIfWaitingForDebugger","Fetch.fulfillRequest","Fetch.continueRequest","Target.closeTarget"):
            with self.assertRaisesRegex(Stop,"WORKER_INVENTORY"):w.send(method,{},"held")
        with self.assertRaisesRegex(Stop,"WORKER_INVENTORY"):w.send("Target.closeTarget",{"targetId":"w0"})
        self.assertEqual(w.seq,0)
    def test_native_argv(self):
        base=(HERE.parent/"checked-view-write"/"inside.c").read_bytes()
        final=(PARENT/"inside.c").read_bytes()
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
        args=(PARENT/"inside.c").read_text().split("char *args[]=",1)[1].split("char *env[]=",1)[0]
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
        print(json.dumps({"root_inventory_controls":result.testsRun,"passed":success,"failed":[n if n in expected else "UNKNOWN" for n in failed]}))
        raise SystemExit(int(not success))
