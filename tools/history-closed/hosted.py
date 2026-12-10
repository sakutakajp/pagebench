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
from verdict import ONE,TWO,EXPECTED,observation
from local182 import admit_child,create,event
import native_closed
from closed_queue_exit import NativeExits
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
def run():
    admit_child()
    producer=native_closed.producer;configure(producer)
    service=producer.service;service.HERE=Path.cwd()/"tools/sitemap-series"
    cmd=['node','--input-type=module','-e','import {profile} from "./tools/sitemap-series/runtime/independent-speed.mjs";console.log(JSON.stringify(profile.categories))']
    categories=json.loads(subprocess.check_output(cmd,timeout=20))
    rows={}
    exits=NativeExits()
    class Lab(Probe):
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
                    body=base64.b64encode(HTML).decode())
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
            self.until("document.readyState==='complete' && document.querySelector('main')?.textContent==='Fixture'")
            return self.anchor(url)

        def exercise(self):
            self.bind();self.testing=True
            self.inline=set();self.fulfill=set();self.seen_handles=set();self.served=[];self.permits=[];self.record=[]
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
            events=[e for e in json.loads(raw)["traceEvents"] if e.get("name")=="navigationStart"]
            require(not self.inline and not self.fulfill and self.permits==self.served and self.anchor(last["url"])==last,"TERMINAL")
            self.result=observation(events,self.record,initial,first,last,base,final)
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
            self.testing=False;self.loader=None;self.load=False
            self.navigate("chrome://sandbox/");self.until(SANDBOX)
            require(self.frame_read("chrome://sandbox/")==(self.frame_key,self.loader),"FRAME")
            self.owner.prove(self.call,"chrome://sandbox/");self.r["renderer_sandbox"]=True
            self.owner.closing=True;self.call("Browser.close");self.r["clean_protocol"]=True

    probe=service.receipt();service.Wire=Probe
    service.exercise(probe)
    require(probe["renderer_sandbox"] and probe["unit_exit"]=="CLEAN" and probe["unit_collected"] and
            probe["root_removed"] and probe["clean_protocol"] and probe["shutdown"]["eof"],"SANDBOX_PROBE")
    print("HISTORY_SANDBOX CLEAN",flush=True)
    for role in EXPECTED:
        capture=[];row=service.receipt()
        def factory(*args):
            w=Lab(*args);capture.append(w);return w
        service.Wire=factory
        try:exits.exercise(role,service,row)
        finally:
            facts=exits.records.get(role,{})
            print("HISTORY_EXIT",role,json.dumps({k:facts.get(k) for k in
                  ("observation","result","mainCode","mainStatus","waitCode","waitStatus","closeAck","closeEof")}),flush=True)
            print("HISTORY_RETIRE",role,row.get("unit_exit"),row.get("unit_collected"),row.get("root_removed"),flush=True)
        require(len(capture)==1 and row["binary"]==producer.BINARY and row["chrome"]=="Chrome/158.0.8127.107" and
                all(row[k] is True for k in ("inside_boundary","page_bound","renderer_sandbox","clean_protocol","unit_collected","root_removed"))
                and row["unit_exit"]=="CLEAN" and all(row["shutdown"][k] is True for k in ("disposeAck","contextsEmpty","inventoryEmpty","rootSelf","ack","eof")),"CLEANUP")
        result=capture[0].result
        result["retirement"]={"unitExit":row["unit_exit"],"unitCollected":row["unit_collected"],"rootRemoved":row["root_removed"]}
        rows[role]=result
        print("HISTORY_CASE",role,json.dumps(result,separators=(",",":")),flush=True)
    head,run_id=event(os.environ)
    ok=all(rows[k]["classification"]==v and
           rows[k]["singleDocument"]==(k in ("CONTROL","REPLACE","PUSH")) and
           rows[k]["secondDocumentRejected"]==(k in ("RELOAD","OTHER_URL")) for k,v in EXPECTED.items())
    summary=dict(head=head,run=run_id,attempt=1,sandboxProbe=True,expected=EXPECTED,cases=rows,closed=True,retired=5,passed=ok)
    create(Path(os.environ["RUNNER_TEMP"])/"history-closed-summary.json",summary)
    print("HISTORY_SUMMARY",hashlib.sha256(canonical(summary)).hexdigest(),flush=True)
    require(ok,"CLASSIFICATION")
if __name__=="__main__":
    try:run()
    except Exception as err:
        s=str(err)
        print("HISTORY_STOP",s if s.isascii() and s.isupper() and s.replace("_","").isalnum() and len(s)<40 else "RUNTIME",flush=True)
        sys.exit(1)
