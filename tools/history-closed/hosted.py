"""One isolated INK fixture, a single signed Chrome, and a memory-only document."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"review182"),str(Path.cwd()/"tools/sitemap-series")]
from acceptance import CURRENT
from independent.current import CurrentCrop, capture_current
from verdict import ONE
from local182 import admit_child
import native_closed
from ink_exit import Watch, accepted_exit
from retire import Probe
from protocol import Wire,SANDBOX
from runtime import Stop
from signed_runtime import configure
from authority import require
from shutdown import unique,nonfinite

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

def run(watch_class=Watch, judge=accepted_exit):
    admit_child()
    producer=native_closed.producer;configure(producer)
    service=producer.service;service.HERE=Path.cwd()/"tools/sitemap-series"
    cmd=['node','--input-type=module','-e','import {profile} from "./tools/sitemap-series/runtime/independent-speed.mjs";console.log(JSON.stringify(profile.categories))']
    categories=json.loads(subprocess.check_output(cmd,timeout=20))
    role='INK'
    watch=watch_class()
    class Lab(CurrentCrop,Probe):
        current_fixture=False

        testing=False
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
                    body=base64.b64encode(rendered_fixture(role)).decode())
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
            require(url==ONE and not reload and not self.permits,"INK_ONLY")
            self.navigation=url;self.owner.urls.add(url);self.permits.append(url)
            require(self.testing and self.owner.granted and not self.owner.closing and not self.source,"DOCUMENT_SCOPE")
            cmd=Wire.send(self,"Page.navigate",{"url":url},self.session)
            value=None
            while value is None:value=self.pump(cmd,self.session)
            require(value.get("frameId")==self.frame_key and value.get("loaderId") and not value.get("errorText"),"NAV_ACK")
            count=len(self.permits)
            while (len(self.served)!=count or self.fulfill or sum(m=="Page.frameNavigated" for m,p in self.record)!=count
                   or sum(m=="Network.loadingFinished" for m,p in self.record)!=count):self.pump()
            self.until("document.readyState==='complete' && document.querySelectorAll('main label').length===4")
            return self.anchor(url)

        def exercise(self):
            self.bind()
            self.navigate("chrome://sandbox/");self.until(SANDBOX)
            require(self.frame_read("chrome://sandbox/")==(self.frame_key,self.loader),"FRAME")
            self.owner.prove(self.call,"chrome://sandbox/");self.r["renderer_sandbox"]=True
            self.testing=True
            self.inline=set();self.fulfill=set();self.seen_handles=set();self.served=[];self.permits=[];self.record=[]
            self.current_fixture=role in CURRENT
            if self.current_fixture:
                self.call("Emulation.setDeviceMetricsOverride",dict(width=412,height=823,deviceScaleFactor=1.75,mobile=True),self.session)
            self.anchor("chrome://sandbox/")
            self.call("Tracing.start",dict(categories=",".join(categories),transferMode="ReturnAsStream",options="sampling-frequency=10000"),self.session)
            first=self.visit(ONE)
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
                require(len(self.served)==1 and self.permits==self.served
                        and not self.fulfill and not self.inline, "CURRENT_TERMINAL")
                self.result={"label":label}
                self.finish()
                return
        def finish(self):
            self.testing=False;self.current_fixture=False;self.loader=None;self.load=False
            self.navigate("chrome://sandbox/");self.until(SANDBOX)
            require(self.frame_read("chrome://sandbox/")==(self.frame_key,self.loader),"FRAME")
            self.owner.prove(self.call,"chrome://sandbox/");self.r["renderer_sandbox"]=True
            watch.start()
            self.owner.closing=True;self.call("Browser.close");self.r["clean_protocol"]=True

    observe_one(service,Lab,watch,producer.BINARY,judge)

def observe_one(service,wire_class,watch,binary,judge=accepted_exit):
    row=service.receipt()
    row['_inkExit']=watch
    capture=[]
    def factory(*args):
        item=wire_class(*args);capture.append(item);return item
    service.Wire=factory
    try:
        service.exercise(row)
    finally:
        facts=watch.end()
        shutdown=row.get('shutdown') or {}
        facts.update(unitExit=row['unit_exit'],unitCollected=row['unit_collected'],rootRemoved=row['root_removed'],
            closeAck=shutdown.get('ack'),closeEof=shutdown.get('eof'),serviceStderr='DEV_NULL',
            ink=len(capture)==1 and getattr(capture[0],'result',None)=={'label':'CURRENT_INK'})
        print('INK_EXIT',json.dumps(facts,separators=(',',':')),flush=True)
    require(len(capture)==1 and row['binary']==binary and row['chrome']=='Chrome/158.0.8127.107' and
            all(row[k] is True for k in ('inside_boundary','page_bound','renderer_sandbox','clean_protocol','unit_collected','root_removed'))
            and row['unit_exit']=='CLEAN' and all(shutdown.get(k) is True for k in ('disposeAck','contextsEmpty','inventoryEmpty','rootSelf','ack','eof')),'CLEANUP')
    require(judge(facts),'EXIT_UNCONFIRMED')
    print('INK_PASS CLOSED_COLLECTED',flush=True)

if __name__=="__main__":
    try:run()
    except Exception as err:
        s=str(err)
        print("INK_STOP",s if s.isascii() and s.isupper() and s.replace("_","").isalnum() and len(s)<40 else "RUNTIME",flush=True)
        sys.exit(1)
