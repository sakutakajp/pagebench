"""Closed controls. No system service, sudo, or Chrome invocation."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import protocol
import run
import runtime


def reply_peer(case):
    def write(obj):
        sys.stdout.buffer.write(json.dumps(obj).encode()+b"\0")
        sys.stdout.buffer.flush()
    def event(name,params,session="s"):
        write({"method":name,"sessionId":session,"params":params})
    rendered=False
    while True:
        data=bytearray()
        while True:
            c=sys.stdin.buffer.read(1)
            if c==b"": return
            if c==b"\0": break
            data.extend(c)
        msg=json.loads(data)
        result={}
        method=msg["method"]
        if method=="Browser.getVersion":
            result={"product":"Chrome/158.0.8127.36"}
        elif method=="Target.createTarget":
            event("Target.targetCreated",{"targetInfo":{"type":"page"}})
            result={"targetId":"t"}
        elif method=="Target.attachToTarget":
            result={"sessionId":"s"}
        elif method=="Page.navigate" and msg["params"]["url"]==protocol.FIXTURE:
            rendered=True
            req={"url":protocol.DENIED if case!="foreign" else "https://example.invalid/private?dummy",
                 "method":"GET"}
            event("Network.requestWillBeSent",{"request":req,"requestId":"n","type":"Image","frameId":"f","loaderId":"l"})
            if case!="missing_pause":
                event("Fetch.requestPaused",{"request":req,"requestId":"h","networkId":"n",
                                             "resourceType":"Image","frameId":"other" if case=="frame" else "f"})
            result={"frameId":"f","loaderId":"l"}
        elif method=="Fetch.failRequest":
            if msg["params"]!={"requestId":"h","errorReason":"BlockedByClient"}: return
            if case!="missing_terminal":
                event("Network.loadingFailed",{"requestId":"n","type":"Image","errorText":"net::ERR_BLOCKED_BY_CLIENT"})
        elif method=="Runtime.evaluate":
            if case=="no_sandbox" and not rendered:
                write({"id":msg["id"],"error":{"code":-1},"sessionId":"s"})
                continue
            result={"result":{"type":"boolean","value":True}}
        response={"id":msg["id"],"result":result}
        if "sessionId" in msg: response["sessionId"]=msg["sessionId"]
        write(response)
        if method=="Browser.close":
            if case=="truncated": sys.stdout.buffer.write(b"{")
            return


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.helper=Path(cls.tmp.name)/"helper"
        subprocess.run(["/usr/bin/cc","-static","-Wall","-Wextra","-Werror","-O2",
                        HERE/"inside.c","-o",cls.helper],check=True,env=runtime.ENV,capture_output=True)
    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def helper_run(self,mode,**kwargs):
        return subprocess.run([self.helper,mode],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              timeout=4,env={},**kwargs)

    def test_native_fd(self):
        p=self.helper_run("--fd-control",input=b"F")
        self.assertEqual((p.returncode,p.stdout),(0,b"F"))

    def test_native_extra_network_fd(self):
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as fd:
            p=self.helper_run("--fd-control",input=b"F",pass_fds=(fd.fileno(),))
        self.assertEqual((p.returncode,p.stdout),(1,b"PB1 DESCRIPTORS\n"))

    def test_native_wrong_fd(self):
        with tempfile.TemporaryFile() as file:
            p=self.helper_run("--fd-control",stdin=file)
        self.assertEqual((p.returncode,p.stdout),(1,b"PB1 DESCRIPTORS\n"))

    def test_native_wrong_frame(self):
        p=self.helper_run("--fd-control",input=b"Q")
        self.assertEqual((p.returncode,p.stdout),(1,b"PB1 FRAME\n"))

    def test_private_copy_collision(self):
        with tempfile.TemporaryDirectory() as home:
            root=Path(home)
            dst=runtime.put(root,Path("/test/payload"),b"F")
            self.assertEqual((dst.stat().st_mode&0o777,dst.read_bytes()),(0o444,b"F"))
            with self.assertRaises(runtime.Stop): runtime.put(root,Path("/test/payload"),b"Q")
            with self.assertRaises(runtime.Stop): runtime.put(root,Path("/../outside"),b"Q")

    def test_no_package_symlink(self):
        with tempfile.TemporaryDirectory() as home:
            link=Path(home)/"link"
            link.symlink_to("/dev/null")
            with self.assertRaises(OSError):
                runtime.package_file(Path(home),link,"x")

    def test_normal_sandbox_flags_and_service(self):
        args=run.unit_args(Path("/tmp/review/root"))
        self.assertEqual(args[:5],["/usr/bin/sudo","-n","--","/usr/bin/systemd-run","--system"])
        self.assertEqual(args[-2:],["/canary","--chrome"])
        for prop in ("DynamicUser=yes","User=pbchromecanary","NoNewPrivileges=yes","CapabilityBoundingSet=",
                     "AmbientCapabilities=","PrivateNetwork=yes","RestrictAddressFamilies=AF_UNIX","Delegate=no"):
            self.assertIn("--property="+prop,args)
        src=(HERE/"inside.c").read_text()
        for flag in ("--no-sandbox","--disable-setuid-sandbox","--disable-seccomp-filter-sandbox","--remote-debugging-port"):
            self.assertNotIn(flag,src)
        self.assertIn("--remote-debugging-pipe",src)

    def test_live_control_never_accepts_ordinary_uid(self):
        if not 61184 <= os.getuid() <= 65519:
            q=self.helper_run("--chrome",input=b"")
            self.assertEqual((q.returncode,q.stdout),(1,b"PB1 IDENTITY\n"))
        else:
            self.fail("unit check requires ordinary job identity")

    def test_host_sentinels_removed(self):
        with run.sentinels():
            self.assertTrue(Path(run.MARK).is_socket())
        self.assertFalse(Path(run.MARK).exists())

    def test_manager_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            cg=Path(tmp)
            (cg/"cgroup.procs").write_text("5721\n")
            fields={"User":"pbchromecanary","DynamicUser":"yes","NoNewPrivileges":"yes",
                    "PrivateNetwork":"yes","PrivateIPC":"yes","PrivateDevices":"yes",
                    "ProtectSystem":"strict","ProtectProc":"invisible","ProcSubset":"pid",
                    "CapabilityBoundingSet":"","AmbientCapabilities":"","RootDirectory":tmp,
                    "ControlGroup":"/system.slice/"+run.UNIT,"KillMode":"control-group",
                    "RestrictAddressFamilies":"AF_UNIX","MainPID":"5721"}
            def result(fields):
                return subprocess.CompletedProcess([],0,stdout="".join(k+"="+v+"\n" for k,v in fields.items()).encode())
            with patch.object(run,"CG",cg), patch.object(run.subprocess,"run",return_value=result(fields)) as invoked:
                run.manager_proof(cg)
                self.assertEqual(invoked.call_args.args[0][0],"/usr/bin/systemctl")
                for field,value in (("MainPID","3"),("CapabilityBoundingSet","cap_net_admin"),
                                    ("RestrictAddressFamilies","AF_UNIX AF_INET"),("User","root")):
                    invoked.return_value=result({**fields,field:value})
                    with self.assertRaisesRegex(run.Stop,"UNIT_PROPERTIES"):
                        run.manager_proof(cg)

    def test_clean_deny_projection(self):
        w=protocol.Wire(None,run.receipt())
        w.session="s"
        w.send=lambda *args: 1
        for url,label in (("https://untrusted.invalid/private?dummy","redacted"),(None,"missing")):
            with self.assertRaises(run.Stop):
                w.event("Fetch.requestPaused",{"request":{"url":url},"requestId":"test"+label},"s")
        self.assertEqual(w.r["paths"],{"fixed":0,"redacted":1,"missing":1})
        self.assertNotIn("dummy",json.dumps(w.r))
        self.assertEqual(w.r["path_coverage"],"UNKNOWN")

    def test_event_gate(self):
        sha="1"*40
        env={"GITHUB_REPOSITORY":"sakutakajp/pagebench","GITHUB_ACTIONS":"true","GITHUB_REF":"refs/heads/"+run.BRANCH,
             "GITHUB_RUN_ATTEMPT":"1","GITHUB_EVENT_NAME":"push","GITHUB_SHA":sha,
             "PB_HOSTED":"github-hosted","RUNNER_OS":"Linux","RUNNER_ARCH":"X64"}
        e={"created":True,"forced":False,"deleted":False,"before":"0"*40,"ref":env["GITHUB_REF"],"after":sha,
           "head_commit":{"id":sha,"message":run.SUBJECT},"repository":{"full_name":env["GITHUB_REPOSITORY"]}}
        self.assertTrue(run.admitted(env,e,sha))
        for k,v in (("GITHUB_RUN_ATTEMPT","2"),("GITHUB_EVENT_NAME","workflow_dispatch"),("GITHUB_SHA","0"*40),
                    ("GITHUB_TOKEN","dummy"),("PB_HOSTED","self-hosted"),("GITHUB_REF","refs/heads/main")):
            self.assertFalse(run.admitted({**env,k:v},e,sha))
        for k,v in (("forced",True),("created",False),("before","2"*40),("after","3"*40)):
            self.assertFalse(run.admitted(env,{**e,k:v},sha))

    def simulation(self,case):
        r=run.receipt()
        with subprocess.Popen([sys.executable,"-I","-B",__file__,"--peer",case],env={},
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as p:
            try:
                w=protocol.Wire(p,r)
                w.exercise()
                w.drain()
                return r
            finally:
                p.stdin.close()
                p.wait(timeout=5)

    def test_full_fixed_sequence(self):
        r=self.simulation("positive")
        self.assertTrue(r["renderer_sandbox"] and r["rendered"] and r["terminal_verified"])
        self.assertEqual((r["abort_acks"],r["cdp_denied"],r["observed_http"]),(1,1,1))
        self.assertFalse(r["score_adopted"])

    def test_no_traffic_permission_on_foreign(self):
        with self.assertRaisesRegex(run.Stop,"OBSERVATION_GAP"): self.simulation("foreign")

    def test_missing_pause(self):
        with self.assertRaisesRegex(run.Stop,"FIXTURE_CHECK"): self.simulation("missing_pause")

    def test_missing_terminal(self):
        with self.assertRaisesRegex(run.Stop,"FIXTURE_CHECK"): self.simulation("missing_terminal")

    def test_wrong_frame(self):
        with self.assertRaisesRegex(run.Stop,"FIXTURE_CHECK"): self.simulation("frame")

    def test_sandbox_read_failure(self):
        with self.assertRaisesRegex(run.Stop,"CDP_COMMAND"): self.simulation("no_sandbox")

    def test_trailing_partial_frame(self):
        with self.assertRaisesRegex(run.Stop,"UNIT_OR_BROWSER_EXIT"): self.simulation("truncated")


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--peer":
        reply_peer(sys.argv[2])
    else:
        # CI emits fixed counts only, including on a failing assertion.
        import io
        tests=unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
        result=unittest.TextTestRunner(stream=io.StringIO()).run(tests)
        passed=result.wasSuccessful() and result.testsRun==19 and not result.skipped
        print(json.dumps({"closed_controls":result.testsRun,"passed":passed}))
        sys.exit(int(not passed))
