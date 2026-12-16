"""Five fresh, collected private-root Chrome services. The HTTP source is memory only."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"review182"),str(Path.cwd()/"tools/sitemap-series")]
from acceptance import EXPECTED_GATE, accepted, CURRENT, current_accepted
from independent.current import CurrentCrop, capture_current
from verdict import ONE,TWO,EXPECTED,observation,committed_pair
from local182 import admit_child,create,event
import native_closed
from closed_queue_exit import NativeExits
from wait_terminal import WaitTerminal
from navigation_evidence import project_documents
from retire import Probe
from protocol import Wire,SANDBOX
from runtime import Stop
from signed_runtime import configure
from authority import require
from shutdown import unique,nonfinite
from policy import canonical
import hashlib

HTML=b'<!doctype html><html lang="en"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; base-uri \'none\'; form-action \'none\'"><link rel="icon" href="data:,"><main>Fixture</main></html>'
OBS={"Network.requestWillBeSent","Network.responseReceived","Network.loadingFinished","Page.navigatedWithinDocument","Page.frameStartedNavigating","Page.frameNavigated"}
def rendered_fixture(role):
    # No scripts, remote styles, images or form data. The white overlay preserves DOM geometry.
    white='<aside style="position:fixed;inset:0;background:white;pointer-events:none"></aside>' if role=="WHITE" else ""
    error=' data-nuxt-error' if role=="ERROR" else ""
    heading="500 Internal Server Error" if role=="ERROR" else "表示試験"
    return ("""<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
    <link rel="icon" href="data:,"><main"""+error+"""><h1>"""+heading+"""</h1><div class="prose"><div class="p-4 border rounded-xl bg-surfaceContainer">
    <label>正規表現:</label><label>二</label><label>三</label><label>四</label><p>本文</p></div></div></main>"""+white+"</html>").encode()

def run(*, wait_diagnostic=False):
    require(wait_diagnostic and tuple(EXPECTED)==tuple(EXPECTED_GATE), 'CLOSED_ONLY')
    admit_child()
    producer=native_closed.producer;configure(producer)
    service=producer.service;service.HERE=Path.cwd()/"tools/sitemap-series"
    cmd=['node','--input-type=module','-e','import {profile} from "./tools/sitemap-series/runtime/independent-speed.mjs";console.log(JSON.stringify(profile.categories))']
    categories=json.loads(subprocess.check_output(cmd,timeout=20))
    rows={}
    exits=NativeExits()
    class Lab(CurrentCrop,Probe):
        current_fixture=False

        def retire(self):
            if observation is not None:
                observation.attach(self.child, self.r.get('_closedNativeExit'))
            return super().retire()

        def call(self,method,params=None,session=None):
            reply=super().call(method,params,session)
            if method=="Page.captureScreenshot" and self.current_fixture and role=="MOVE":
                self.visit(TWO)
            return reply

        testing=False
        def history(self):
            require(self.testing and self.owner.granted and not self.owner.closing and self.source is None,"HISTORY_OWNER")
            cmd=Wire.send(self,"Page.getNavigationHistory",{},self.session)
            value=None
            while value is None:value=self.pump(cmd,self.session)
            require(len(value["entries"])<=5,"HISTORY_LIMIT")
            return value

        def anchor(self,url):
            f,l=self.frame_read(url)
            self.owner.prove(self.call,url)
            return dict(frame=f,loader=l,url=url)

        def pump(self,expected=None,owner=None):
            if self.testing:
                raw=self.frame(b"\0",1048576)
                pkt=json.loads(raw,object_pairs_hook=unique,parse_constant=nonfinite)
                if "id" in pkt and pkt["id"] in self.fulfill:
                    require(pkt==dict(id=pkt["id"],sessionId=self.session,result={}),"FULFILL_ACK")
                    self.fulfill.remove(pkt["id"]);return None
                self.buf[:0]=raw+b"\0"
            return super().pump(expected,owner)

        def event(self,m,p,s):
            if not self.testing or m.startswith("Target."):return super().event(m,p,s)
            require(s==self.session and self.owner.granted and not self.owner.closing and self.source is None,"OWNER")
            require(len(self.record)<1024,"EVENT_LIMIT")
            if m=="Fetch.requestPaused":
                request=p["request"]; n=len(self.served)
                require(n<len(self.permits) and p["frameId"]==self.frame_key and p["resourceType"]=="Document"
                        and request["method"]=="GET" and request["url"]==self.permits[n] and p.get("networkId")
                        and p["requestId"] not in self.seen_handles,"REQUEST_SCOPE")
                self.seen_handles.add(p["requestId"]);self.served.append(request["url"])
                params=dict(requestId=p["requestId"],responseCode=200,responseHeaders=[
                    dict(name="Content-Type",value="text/html; charset=utf-8"),dict(name="Cache-Control",value="no-store")],
                    body=base64.b64encode(rendered_fixture(role) if self.current_fixture else HTML).decode())
                self.fulfill.add(self.send("Fetch.fulfillRequest",params,self.session));return
            if m=="Network.requestWillBeSent" and p.get("request",{}).get("url")=="data:,":
                require(p["frameId"]==self.frame_key and p["type"] in ("Other","Image")
                        and p["request"]["method"]=="GET" and p["requestId"] not in self.inline,"INLINE")
                self.inline.add(p["requestId"]);return
            if m.startswith("Network.") and p.get("requestId") in self.inline:
                if m=="Network.responseReceived": require(p["response"]["url"]=="data:,","INLINE")
                if m=="Network.loadingFinished":self.inline.remove(p["requestId"])
                require(m not in ("Network.loadingFailed","Network.requestWillBeSent"),"INLINE")
                return
            if m in OBS:self.record.append((m,p))
            if m=="Network.requestWillBeSent":
                require(p["type"]=="Document" and p["frameId"]==self.frame_key and p["request"]["url"] in self.permits
                        and p["request"]["method"]=="GET" and "redirectResponse" not in p,"NETWORK_SCOPE")
            elif m=="Page.frameNavigated":
                f=p["frame"];require(f["id"]==self.frame_key and "parentId" not in f and f["url"] in self.permits,"FRAME_SCOPE")
            elif m=="Tracing.tracingComplete":
                require(not self.stream and p.get("dataLossOccurred") is False and p.get("stream"),"TRACE_EOF")
                self.stream=p["stream"]
            elif m.startswith(("Network.webSocket","Network.webTransport","Network.direct","Page.frameAttached","Inspector.detached","Fetch.")) or m=="Network.loadingFailed":
                raise Stop("NETWORK_SCOPE")

        def visit(self,url,reload=False):
            self.navigation=url;self.owner.urls.add(url);self.permits.append(url)
            require(url in (ONE,TWO) and self.testing and self.owner.granted and not self.owner.closing
                    and not self.source and len(self.permits)<=2,"DOCUMENT_SCOPE")
            if reload:
                require(self.permits==[ONE,ONE] and self.frame_read(ONE)[0]==self.frame_key,"RELOAD_SCOPE")
                cmd=Wire.send(self,"Page.reload",{},self.session)
            else:cmd=Wire.send(self,"Page.navigate",{"url":url},self.session)
            value=None
            while value is None:value=self.pump(cmd,self.session)
            require(value=={} if reload else value.get("frameId")==self.frame_key and value.get("loaderId") and not value.get("errorText"),"NAV_ACK")
            count=len(self.permits)
            while (len(self.served)!=count or self.fulfill or sum(m=="Page.frameNavigated" for m,p in self.record)!=count
                   or sum(m=="Network.loadingFinished" for m,p in self.record)!=count):self.pump()
            if self.current_fixture:self.until("document.readyState==='complete' && document.querySelectorAll('main label').length===4")
            else:self.until("document.readyState==='complete' && document.querySelector('main')?.textContent==='Fixture'")
            return self.anchor(url)

        def exercise(self):
            self.bind();self.testing=True
            self.inline=set();self.fulfill=set();self.seen_handles=set();self.served=[];self.permits=[];self.record=[]
            self.current_fixture=role in CURRENT
            if self.current_fixture:
                self.call("Emulation.setDeviceMetricsOverride",dict(width=412,height=823,deviceScaleFactor=1.75,mobile=True),self.session)
            initial=self.anchor("about:blank");base=self.history()
            self.call("Tracing.start",dict(categories=",".join(categories),transferMode="ReturnAsStream",options="sampling-frequency=10000"),self.session)
            first=self.visit(ONE)
            if role in ("REPLACE","PUSH"):
                expr={"REPLACE":"history.replaceState(null,'',location.href);true","PUSH":"history.pushState(null,'',location.href);true"}[role]
                require(self.evaluate(expr) is True,"ACTION")
                while not any(m=="Page.navigatedWithinDocument" for m,p in self.record):self.pump()
            if role in ("RELOAD","OTHER_URL"):last=self.visit(ONE if role=="RELOAD" else TWO,role=="RELOAD")
            else:last=self.anchor(ONE)
            final=self.history()
            self.call("Tracing.end",session=self.session)
            while not self.stream:self.pump()
            raw=bytearray()
            while True:
                chunk=self.call("IO.read",dict(handle=self.stream,size=131072),self.session)
                raw.extend(base64.b64decode(chunk["data"],validate=True) if chunk.get("base64Encoded") else chunk["data"].encode())
                require(len(raw)<=40*1024*1024,"TRACE_LIMIT")
                if chunk.get("eof"):break
            self.call("IO.close",dict(handle=self.stream),self.session)
            if self.current_fixture:
                self.trace_phase="SEALED";self.r["trace_closed"]=True;self.loader=first["loader"]
                expr="("+ (Path.cwd()/"tools/sitemap-series/independent/document-read.mjs").read_text().split("export ",1)[1]+")(document,window)"
                try:
                    label=capture_current(self,ONE,lambda:self.evaluate(expr))
                except ValueError as err:
                    if str(err) not in CURRENT.values():raise
                    label=str(err)
                require(label==CURRENT[role],"CURRENT_EXPECTATION")
                require(len(self.served)==(2 if role=="MOVE" else 1) and self.permits==self.served
                        and not self.fulfill and not self.inline, "CURRENT_TERMINAL")
                if role=="MOVE":
                    moved=self.anchor(TWO)
                    require(moved["frame"]==first["frame"] and moved["loader"]!=first["loader"],"CURRENT_MOVE")
                self.result={"label":label}
                self.finish()
                return
            events=[e for e in json.loads(raw)["traceEvents"] if e.get("name")=="navigationStart"]
            require(not self.inline and not self.fulfill and self.permits==self.served and self.anchor(last["url"])==last,"TERMINAL")
            self.result=observation(events,self.record,initial,first,last,base,final)
            self.result["committedPair"]=committed_pair(self.record,initial,first,last)
            sample=dict(events=events,log=project_documents(self.record),frame=first["frame"],
                        loader=first["loader"],initialLoader=initial["loader"],url=first["url"])
            encoded=canonical(sample)
            require(len(encoded)<=262144,"HISTORY_LIMIT")
            checker=Path.cwd()/"tools/sitemap-series/independent/closed-navigation.mjs"
            checked=subprocess.run(["node",str(checker)],input=encoded,stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL,timeout=10,close_fds=True)
            code=checked.stdout.decode("ascii") if len(checked.stdout)<=40 else ""
            self.result["singleDocument"]=(checked.returncode==0 and code in
                ("TARGET_ONLY","BOUND_INITIAL_BLANK","BOUND_SINGLE_DOCUMENT_CDP"))
            self.result["secondDocumentRejected"]=(checked.returncode==1 and code=="NAV_EXTRA_DOCUMENT")
            print("HISTORY_PROVISIONAL",role,json.dumps(self.result,separators=(",",":")),flush=True)
            self.finish()

        def finish(self):
            self.testing=False;self.current_fixture=False;self.loader=None;self.load=False
            self.navigate("chrome://sandbox/");self.until(SANDBOX)
            require(self.frame_read("chrome://sandbox/")==(self.frame_key,self.loader),"FRAME")
            self.owner.prove(self.call,"chrome://sandbox/");self.r["renderer_sandbox"]=True
            self.owner.closing=True;self.call("Browser.close");self.r["clean_protocol"]=True

    probe=service.receipt();service.Wire=Probe
    service.exercise(probe)
    require(probe["renderer_sandbox"] and probe["unit_exit"]=="CLEAN" and probe["unit_collected"] and
            probe["root_removed"] and probe["clean_protocol"] and probe["shutdown"]["eof"],"SANDBOX_PROBE")
    print("HISTORY_SANDBOX CLEAN",flush=True)
    current_rows={}
    terminal_results={}
    for role in (tuple(EXPECTED) if wait_diagnostic else (*EXPECTED,*CURRENT)):
        capture=[];row=service.receipt()
        observation=WaitTerminal() if wait_diagnostic else None
        def factory(*args):
            w=Lab(*args);capture.append(w);return w
        service.Wire=factory
        try:exits.exercise(role,service,row)
        finally:
            facts=exits.records.get(role,{})
            if observation is not None:
                outcome,order=observation.finish(row,facts)
                terminal_results[role]=outcome
                print("HISTORY_PID1",role,observation.manager_result,flush=True)
                print("HISTORY_MANAGER_TERMINAL",role,outcome,order,flush=True)
                if observation.relative_us is not None:
                    print("HISTORY_WAIT_US",role,*observation.relative_us,flush=True)
            print("HISTORY_CLIENT",role,facts.get("clientStderr","UNOBSERVABLE_ID"),facts.get("launcherExit"),flush=True)
            print("HISTORY_EXIT",role,json.dumps({k:facts.get(k) for k in
                  ("observation","result","mainCode","mainStatus","waitCode","waitStatus","closeAck","closeEof")}),flush=True)
            print("HISTORY_RETIRE",role,row.get("unit_exit"),row.get("unit_collected"),row.get("root_removed"),flush=True)
        require(len(capture)==1 and row["binary"]==producer.BINARY and row["chrome"]=="Chrome/158.0.8127.107" and
                all(row[k] is True for k in ("inside_boundary","page_bound","renderer_sandbox","clean_protocol","unit_collected","root_removed"))
                and row["unit_exit"]=="CLEAN" and all(row["shutdown"][k] is True for k in ("disposeAck","contextsEmpty","inventoryEmpty","rootSelf","ack","eof")),"CLEANUP")
        result=capture[0].result
        if role in CURRENT:
            current_rows[role]=dict(label=result["label"],collected=True)
            print("CURRENT_CASE",role,result["label"],"COLLECTED",flush=True)
            continue
        result["retirement"]={"unitExit":row["unit_exit"],"unitCollected":row["unit_collected"],"rootRemoved":row["root_removed"]}
        rows[role]=result
        print("HISTORY_CASE",role,json.dumps(result,separators=(",",":")),flush=True)
    if wait_diagnostic:
        require(all(accepted(k,rows[k]) for k in EXPECTED_GATE),"CLASSIFICATION")
        require(all(terminal_results[k]=="NORMAL_TERMINAL" for k in EXPECTED_GATE),"TERMINAL_UNKNOWN")
        print("HISTORY_WAIT_DIAGNOSTIC COMPLETE",flush=True)
        return
    head,run_id=event(os.environ)
    ok=all(accepted(k,rows[k]) for k in EXPECTED_GATE)
    ok=ok and current_accepted(current_rows)
    summary=dict(current=current_rows,head=head,run=run_id,attempt=1,sandboxProbe=True,expected=EXPECTED_GATE,cases=rows,closed=True,retired=5,passed=ok)
    create(Path(os.environ["RUNNER_TEMP"])/"history-closed-summary.json",summary)
    print("HISTORY_SUMMARY",hashlib.sha256(canonical(summary)).hexdigest(),flush=True)
    require(ok,"CLASSIFICATION")
if __name__=="__main__":
    try:run()
    except Exception as err:
        s=str(err)
        print("HISTORY_STOP",s if s.isascii() and s.isupper() and s.replace("_","").isalnum() and len(s)<40 else "RUNTIME",flush=True)
        sys.exit(1)
