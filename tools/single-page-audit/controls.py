"""Test the real pipe controller and origin. Only the isolated browser/service is simulated."""
import io,json,subprocess,sys,unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import entry
from single import Probe,Measure,Stop,auditor,Sidecar

def replay(cls,case):
    proc=subprocess.Popen([sys.executable,"-I","-B",HERE/"peer.py",cls.role,case],
                          env={"PATH":"/usr/bin:/bin"},close_fds=True,stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    row=entry.service.receipt()
    try:
        obj=cls(proc,row,{})
        try:
            obj.exercise()
            obj.drain()
            assert obj.ended()
            return "PASS",obj
        except Stop as e:return str(e),obj
    finally:
        proc.stdin.close()
        try:proc.wait(timeout=3)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
        proc.stdout.close()

class Controls(unittest.TestCase):
    def test_exact_page(self):
        status,obj=replay(Probe,"ok")
        self.assertEqual(status,"PASS")
        self.assertTrue(obj.r["renderer_sandbox"])
        self.assertEqual(obj.r["reads"],0)

    def test_identity_failures(self):
        for case,reason in {"second":"EXTRA_TARGET","worker":"ACTIVE_TARGET","return":"PAGE","self":"PAGE",
                            "subframe":"FRAME","running":"UNPAUSED","ack_loader":"NAVIGATION"}.items():
            with self.subTest(case=case):
                status,obj=replay(Probe,case)
                self.assertEqual(status,reason)
                self.assertEqual(obj.r["reads"],0)

    def test_five_and_no_invented_score(self):
        status,obj=replay(Measure,"ok")
        self.assertEqual(status,"PASS")
        for field in ("reads","finished","acks","terminals","pauses"):self.assertEqual(obj.r[field],5)
        self.assertEqual(obj.r["marked"],1)
        self.assertTrue(obj.r["source_closed"] and obj.r["trace_closed"])
        with self.assertRaisesRegex(Stop,"TRACE_BIND"):auditor("--audit",obj.artifacts)

    def test_no_partial_measurement(self):
        for case,reason in {"foreign":"NETWORK_OWNER","credential":"BROKER_POLICY","bad_path":"NETWORK_BIND",
                            "no_marker":"BROKER_POLICY","loss":"TRACE_STREAM","font":"FONT"}.items():
            with self.subTest(case=case):
                status,obj=replay(Measure,case)
                self.assertEqual(status,reason)
                self.assertTrue(obj.r["source_removed"])
                self.assertFalse(obj.ended())
                self.assertIsNone(obj.r["fixture_report"])
                if case in ("foreign","bad_path","credential","no_marker"):
                    self.assertEqual(sum(obj.r["paths"].values()),1)

    def test_unowned_session_has_no_broker_or_command(self):
        pauses=[]
        def tracked(sidecar,op,*args,**kwargs):
            if op=="PAUSE":pauses.append(1)
            return original(sidecar,op,*args,**kwargs)
        original=Sidecar.rpc
        with patch.object(Sidecar,"rpc",tracked):
            status,obj=replay(Measure,"foreign")
        self.assertEqual(status,"NETWORK_OWNER")
        self.assertEqual(pauses,[])
        for method,args,session in [("Runtime.runIfWaitingForDebugger",{},"ui-session"),
                                   ("Fetch.continueRequest",{},"page-session"),
                                   ("Target.getTargetInfo",{},"unknown"),
                                   ("Target.attachToTarget",{},None),
                                   ("Page.navigate",{"url":"https://unapproved.invalid/"},"page-session")]:
            with self.assertRaises(Stop):obj.send(method,args,session)

    def test_private_report_projection(self):
        result=dict(version="13.6.0",fixtureScore=.5,profile="CLOSED_BROKER_MOBILE_SIMULATED",
                    rttMs=300,throughputKbps=800,cpuSlowdownMultiplier=6,traceFrameMatched=True,
                    transferBytes=dict.fromkeys(["DOCUMENT","FONT","STYLE","SCRIPT","PREFETCH"],0),
                    metrics=dict.fromkeys(["first-contentful-paint","largest-contentful-paint","total-blocking-time",
                                           "cumulative-layout-shift","speed-index"],1))
        self.assertTrue(entry.valid_report(result))
        for change in [dict(raw="private"),dict(fixtureScore=True),dict(metrics={}),dict(traceFrameMatched=False),
                       dict(transferBytes={"DOCUMENT":None}),dict(cpuSlowdownMultiplier=1)]:
            self.assertFalse(entry.valid_report({**result,**change}))

    def test_process_barrier(self):
        for field in ("unit_collected","root_removed","unit_exit","renderer_sandbox","inside_boundary"):
            def incomplete(row):
                row.update(clean_protocol=True,page_bound=True,inside_boundary=True,root_removed=True,reads=0,
                           unit_exit="CLEAN",unit_collected=True,renderer_sandbox=True)
                row[field]=False
            result={}
            with patch.object(entry.service,"exercise",incomplete),self.assertRaises(Stop):
                entry.collect(result)
            self.assertNotIn("measurement",result)
            self.assertNotIn("fixture",result)

if __name__=="__main__":
    ok=unittest.TextTestRunner(stream=io.StringIO(),verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(Controls))
    print(json.dumps({"groups":ok.testsRun,"passed":ok.wasSuccessful(),"failed":[t.id().split(".")[-1].split(" ")[0] for t,_ in ok.failures+ok.errors],"peer":"SYNTHETIC_CDP","source":"PRIVATE_HTTP_UNIX"}))
    sys.exit(int(not ok.wasSuccessful()))
