"""All target/Chrome messages are synthetic. Pipe framing and fixture HTTP are real."""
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
from shutdown import Probe as OldProbe
from runtime import Stop

old = run_path(str(HERE.parent / "terminal-drain" / "controls.py"))
event, encode = old["event"], old["encode"]
PAGE, UI, ACK = old["PAGE"], old["UI"], old["ACK"]
DETACH_UI = event("Target.detachedFromTarget", {"sessionId":UI,"targetId":"ui"})
# Six legal notifications in this model. The native first six payloads are unknown.
SIX = [old["SUBTREE"],old["REMOVE"],old["GONE"],old["UI_GONE"],old["DETACH"],DETACH_UI]
DOC = "http://127.0.0.1:47500/fixture"
PROBE = "chrome://sandbox/"
STRIP = {"tabStripIndex":0,"tabActive":True,"tabPinned":False}


def snapshot(url):
    def row(key, kind, loc, attached):
        return {"targetId":key,"type":kind,"browserContextId":"disposable","url":loc,"title":"",
                "attached":attached,"canAccessOpener":False}
    return {"root":{"targetId":"root","type":"browser","url":"","title":"","attached":True,"canAccessOpener":False},
            "selected":row("selected","page",url,True),
            "ui":row("ui","browser_ui","chrome://synthetic-ui/",True),
            "meta1":row("meta1","tab","",False),
            "meta2":row("meta2","tab","chrome://synthetic-updated/",False)}


def info(t, **changes):
    return event("Target.targetInfoChanged", {"targetInfo":{**t,**changes}})


def inject(role, case):
    original_in, original_out = sys.stdin.buffer, sys.stdout.buffer
    command, last = bytearray(), {}
    class Reader:
        def read(self, size):
            data = original_in.read(size)
            if data == b"\0":
                last["method"] = json.loads(command)["method"]
                command.clear()
            else:
                command.extend(data)
            return data
    class Writer:
        def write(self, data):
            if last.get("method") != "Browser.close":
                return original_out.write(data)
            rows = snapshot(PROBE if role == "PROBE" else DOC)
            seventh = info(rows["meta2"],url="",title="presentation")
            if case == "conflict":
                seventh = info(rows["meta2"],browserContextId="foreign")
            if case == "late":
                seventh = event("Fetch.requestPaused",{"requestId":"late","request":{"url":DOC}},PAGE)
            original_out.write(data + b"".join(encode(p) for p in [*SIX,seventh]))
            return len(data)
        def flush(self):
            original_out.flush()
    with patch.object(sys,"stdin",types.SimpleNamespace(buffer=Reader())), patch.object(sys,"stdout",types.SimpleNamespace(buffer=Writer())):
        old["peer"](role,"ok")


def drive(wire_cls, row, role, case):
    p = subprocess.Popen([sys.executable,"-I","-B",__file__,"--peer",role,case], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env={"PATH":"/usr/bin:/bin"},close_fds=True)
    try:
        wire = wire_cls(p,row,{})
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
    def play(self, packets):
        r = closed.service.receipt()
        rd, wr = os.pipe()
        with os.fdopen(rd,"rb") as stream, io.BytesIO() as output:
            with os.fdopen(wr,"wb") as sender:
                sender.write(b"".join(encode(p) for p in packets))
            c = closed.Probe(types.SimpleNamespace(stdout=stream,stdin=output),r,{})
            c.direct = snapshot(PROBE)
            a = c.owner
            a.root,a.page,a.context,a.session = "root","selected","disposable",PAGE
            c.session,c.frame_key,c.navigation = PAGE,"top",PROBE
            a.rows = {key:t["type"] for key,t in c.direct.items()}
            a.created = set(a.rows)
            a.attached = {"selected":PAGE,"ui":UI}
            a.urls={PROBE}
            a.granted = a.closing = r["renderer_sandbox"] = True
            try:
                c.call("Browser.close")
                r["clean_protocol"] = True
                c.drain()
                self.assertTrue(c.ended())
                result="PASS"
            except Stop:
                result=r["shutdown"]["reason"]
            self.assertFalse(a.granted)
            self.assertEqual(r["reads"],0)
            self.assertEqual(json.loads(output.getvalue()[:-1]),{"id":1,"method":"Browser.close","params":{}})
            for method,session in [("Fetch.fulfillRequest",PAGE),("Runtime.runIfWaitingForDebugger",UI),
                                   ("Target.getTargetInfo",None)]:
                with self.assertRaises(Stop):
                    c.send(method,{},session)
            return result,r

    def test_modes_and_seventh(self):
        rows=snapshot(PROBE)
        for key,extra in [('root',{}),('selected',{'attached':False}),('ui',{'attached':False,'url':''}),
                          ('meta1',{'embedderData':STRIP}),('meta2',{'url':''})]:
            seventh=info(rows[key],title="changed",**extra)
            for seq in ([ACK,*SIX,seventh],[*SIX,seventh,ACK]):
                result,r=self.play(seq)
                self.assertEqual(result,"PASS")
                self.assertEqual(r["shutdown"]["infoObservations"],1)
                self.assertEqual(r["shutdown"]["events"],7)
        counterexamples=[(info(rows['selected'],attached=True),'INFO_REATTACH'),
                         (info(rows['selected'],attached=False,url='about:blank'),'INFO_LOCATION'),
                         (info(rows['ui'],attached=False,browserContextId='drift'),'INFO_AUTHORITY'),
                         (info(rows['meta2'],targetId='unseen'),'INFO_ID'),
                         (info(rows['meta2'],type='page'),'INFO_AUTHORITY')]
        for seventh,label in counterexamples:
            self.assertEqual(self.play([ACK,*SIX,seventh])[0],label)

    def test_presentation_only_and_attachment_transitions(self):
        t=snapshot(PROBE);obs=info(t['selected'],attached=False)
        for seq in ([obs,obs,old['DETACH']], [old['DETACH'],obs,obs], [obs,old['DETACH'],obs]):
            result,r=self.play([ACK,*seq])
            self.assertEqual(result,"PASS")
            self.assertEqual(r["shutdown"]["infoRetirements"],1)
        cases=[([obs],"INCOMPLETE"),([obs,info(t['selected'])],"INFO_REATTACH"),
               ([old['DETACH'],old['DETACH']],"DETACH"),
               ([old['DETACH'],old['DESTROY'],obs],"INFO_ID"),
               ([info(t['meta2'],url=''),info(t['meta2'])],"INFO_LOCATION"),
               ([info(t['selected'],url='')],"INFO_LOCATION"),
               ([info(t['ui'],url='chrome://different/')],"INFO_LOCATION"),
               ([info(t['meta1'],attached=True)],"INFO_ATTACHMENT"),
               ([info(t['root'],attached=False)],"INFO_ATTACHMENT"),
               ([info(t['selected'],subtype='prerender')],"INFO_AUTHORITY"),
               ([info(t['ui'],openerId='other')],"INFO_AUTHORITY"),
               ([info(t['selected'],canAccessOpener=0)],"INFO_AUTHORITY"),
               ([info(t['root'],browserContextId='disposable')],"INFO_AUTHORITY"),
               ([info(t['meta1'],attached=0)],"INFO_ATTACHMENT"),
               ([info(t['meta1'],embedderData={**STRIP,'tabActive':1})],"INFO_FIELDS"),
               ([info(t['meta1'],embedderData={**STRIP,'authority':'other'})],"INFO_FIELDS"),
               ([info(t['selected'],embedderData=STRIP)],"INFO_AUTHORITY"),
               ([info(t['ui'],title=12)],"INFO_FIELDS"),
               ([{**obs,'sessionId':PAGE}],"ACTIVITY")]
        for seq,label in cases:
            self.assertEqual(self.play([ACK,*seq])[0],label)
        normal = info(t['meta2'],embedderData={**STRIP,'tabGroupId':'modeled'})
        self.assertEqual(self.play([ACK,normal,info(t['meta2']),normal])[0],"PASS")
        self.assertEqual(self.play([ACK]+[normal]*33)[0],"BOUND")

    def test_no_operational_messages_or_lost_path_accounting(self):
        for method,sender in [('Target.targetCreated',None),('Target.attachedToTarget',None),
                              ('Page.frameStartedNavigating',PAGE),('Tracing.tracingComplete',PAGE),
                              ('Runtime.executionContextCreated','unknown')]:
            self.assertNotEqual(self.play([ACK,event(method,{},sender)])[0],'PASS')
        for domain in ('Fetch.requestPaused','Network.requestWillBeSent'):
            for sid in (PAGE,UI,'other'):
                msg=event(domain,{'request':{'url':DOC},'requestId':'private'},sid)
                status,r=self.play([ACK,*SIX,msg])
                self.assertEqual(status,'NETWORK')
                self.assertEqual(r['paths']['fixed'],1)
                self.assertNotIn('private', json.dumps(r['shutdown']))

    def test_controlled_prior_rejection_and_complete_collector(self):
        r=closed.service.receipt()
        with self.assertRaisesRegex(Stop,"CLOSE_EVENT"):
            drive(OldProbe,r,"PROBE","benign")
        self.assertEqual((r["shutdown"]["events"],r["shutdown"]["reason"]),(7,"INFO"))
        roles=[]
        result={}
        def exercise(row):
            role=('PROBE','MEASURE')[len(roles)]
            roles.append(role)
            row.update(inside_boundary=True,binary='synthetic')
            drive(closed.service.Wire,row,role,'benign')
            row.update(unit_collected=True,root_removed=True,unit_exit='CLEAN')
        with patch.object(closed.service,'exercise',exercise),self.assertRaisesRegex(Stop,'TRACE_BIND'):
            closed.collector.collect(result)
        self.assertEqual(roles,['PROBE','MEASURE'])
        for role in ('probe','measurement'):
            r=result[role]
            self.assertTrue(r['shutdown']['ack'] and r['shutdown']['eof'])
            self.assertEqual(r['shutdown']['infoObservations'],1)
        self.assertEqual([r[k] for k in ('reads','finished','acks','terminals','marked')],[5,5,5,5,1])
        self.assertTrue(r['source_removed'])
        self.assertNotIn('fixture',result)

    def test_conflict_and_late_activity_stop(self):
        for role,case,reason in [('PROBE','conflict','INFO_AUTHORITY'),('MEASURE','late','NETWORK')]:
            row=closed.service.receipt()
            with self.assertRaisesRegex(Stop,"CLOSE_EVENT"):
                drive(closed.Probe if role=='PROBE' else closed.Measure,row,role,case)
            self.assertEqual(row['shutdown']['reason'],reason)
            self.assertEqual(row['reads'],0 if role=='PROBE' else 5)
            self.assertNotIn('foreign',json.dumps(row['shutdown']))


if __name__=="__main__":
    if sys.argv[1:2]==["--peer"]:
        inject(*sys.argv[2:])
    elif len(sys.argv)==1:
        r=unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Controls))
        print(json.dumps(dict(groups=r.testsRun,passed=r.wasSuccessful(),failed=[t.id().split('.')[-1] for t,_ in r.failures+r.errors],
                              peer="SYNTHETIC_CDP",source="PRIVATE_HTTP_UNIX")))
        sys.exit(int(not r.wasSuccessful()))
    else:
        sys.exit(2)
