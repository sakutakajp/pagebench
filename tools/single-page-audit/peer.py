"""Synthetic CDP peer for the two independent browser roles; never opens a socket."""
import base64
import json
import sys

def peer(role,case):
    out=sys.stdout.buffer
    ctx="disposable"; sid="page-session"; ui="ui-session"; page="selected"
    frame="top"; loader="initial"; current="about:blank"; done=set(); attached=False
    urls=["http://127.0.0.1:47500"+x for x in ("/fixture","/fixture.css","/fixture.js","/font-a.ttf","/closed-prefetch.txt")]
    kinds=["Document","Stylesheet","Script","Font","Fetch"]
    mime=["text/html","text/css","text/javascript","font/woff2","text/plain"]
    def write(obj):
        out.write(json.dumps(obj).encode()+b"\0");out.flush()
    def ev(m,p,s=None):
        write(dict(method=m,params=p,**({"sessionId":s} if s else {})))
    root=dict(targetId="root",type="browser",title="",url="",attached=True,canAccessOpener=False)
    rows={"root":root}
    def add(key,kind,url):
        return dict(targetId=key,type=kind,url=url,title="",browserContextId=ctx,attached=False,canAccessOpener=False)
    def issues():
        for i,url in enumerate(urls):
            req={"url":url,"method":"GET","headers":{"Sec-Purpose":"prefetch"} if i==4 and case!="no_marker" else {}}
            if i==0 and case=="bad_path":req["url"]+="/secret"
            if i==0 and case=="credential":req["headers"]["Authorization"]="dummy"
            s=ui if i==0 and case=="foreign" else sid
            ev("Network.requestWillBeSent",{"type":kinds[i],"requestId":str(i),"frameId":frame,"loaderId":loader,
                 "documentURL":urls[0],"request":req},s)
            ev("Fetch.requestPaused",{"resourceType":kinds[i],"requestId":"p"+str(i),"networkId":str(i),
                 "frameId":frame,"request":req},s)
    wire=sys.stdin.buffer
    profile_ua=None
    for _ in range(700):
        data=bytearray()
        while True:
            b=wire.read(1)
            if not b:return
            if b==b"\0":break
            data.extend(b)
        c=json.loads(data);m=c["method"];p=c["params"];s=c.get("sessionId");r={}
        if s:assert s==sid or (s==ui and m=="Target.getTargetInfo")
        if m=="Browser.getVersion":r={"product":"Chrome/158.0.8127.36","protocolVersion":"1.3","userAgent":"Chrome/158.0.8127.36"}
        elif m=="Target.getTargetInfo":
            key=p.get("targetId",page if s==sid else "ui" if s==ui else "root")
            r={"targetInfo":dict(rows[key])}
            if case=="self" and s==sid:r["targetInfo"]["targetId"]="impostor"
        elif m=="Target.setDiscoverTargets":ev("Target.targetCreated",{"targetInfo":root})
        elif m=="Target.getBrowserContexts":r={"defaultBrowserContextId":"default","browserContextIds":[ctx] if attached else []}
        elif m=="Target.createBrowserContext":r={"browserContextId":ctx};attached=True
        elif m=="Target.createTarget":
            assert p=={"url":"about:blank","browserContextId":ctx,"forTab":False}
            for k,t,url in [("meta1","tab",""),("ui","browser_ui","chrome://synthetic-ui/"),("meta2","tab","chrome://different-mirror/"),(page,"page","about:blank")]:
                row=rows[k]=add(k,t,url)
                if t in ("page","browser_ui"):
                    row["attached"]=True;ev("Target.attachedToTarget",{"sessionId":sid if t=="page" else ui,"targetInfo":row,"waitingForDebugger":case!="running"})
                ev("Target.targetCreated",{"targetInfo":row})
            if case=="second":ev("Target.targetCreated",{"targetInfo":add("other","page","about:blank")})
            if case=="worker":ev("Target.targetCreated",{"targetInfo":add("other","worker","")})
            r={"targetId":"other" if case=="return" else page}
        elif m=="Target.getTargets":
            r={"targetInfos":[rows[x] for x in ("meta1",page)]}
            rows["meta2"]["url"]="chrome://synthetic-updated/"
            rows["ui"]["title"]="presentation"
            ev("Target.targetInfoChanged",{"targetInfo":rows["meta2"]})
        elif m=="Page.getFrameTree":
            r={"frameTree":{"frame":{"id":frame,"loaderId":loader,"url":current}}}
            if case=="subframe":r["frameTree"]["childFrames"]=[{}]
        elif m in ("Page.enable","Page.setLifecycleEventsEnabled","Network.enable","Fetch.enable","Runtime.runIfWaitingForDebugger","DOM.enable","CSS.enable","Target.setAutoAttach","Emulation.setDeviceMetricsOverride","Emulation.setTouchEmulationEnabled"):pass
        elif m=="Network.setUserAgentOverride":profile_ua=p["userAgent"]
        elif m=="Runtime.evaluate":
            e=p["expression"]
            v="visible" if e=="document.visibilityState" else 1 if e=="devicePixelRatio" else [1.75,412,823,profile_ua,True] if e.startswith("[devicePixelRatio") else True
            r={"result":{"value":v}}
        elif m=="Page.navigate":
            current=p["url"];loader="measured";rows[page]["url"]=current
            ev("Page.frameStartedNavigating",{"frameId":frame,"loaderId":loader,"url":current},sid)
            if role=="MEASURE":issues()
            ev("Page.lifecycleEvent",{"name":"load","frameId":frame,"loaderId":loader},sid)
            r={"frameId":frame,"loaderId":"other" if case=="ack_loader" else loader}
        elif m=="Fetch.fulfillRequest":
            i=int(p["requestId"][1:]);body=base64.b64decode(p["body"],validate=True)
            assert i not in done and body and (i!=3 or body.startswith(b"wOF2"))
            done.add(i)
            ev("Network.responseReceived",{"frameId":frame,"loaderId":loader,"requestId":str(i),"type":kinds[i],
                 "response":{"url":urls[i],"status":200,"mimeType":mime[i]}},sid)
            ev("Network.loadingFinished",{"requestId":str(i),"encodedDataLength":len(body)},sid)
        elif m=="Tracing.start":assert s==sid and p["transferMode"]=="ReturnAsStream"
        elif m=="Tracing.end":
            ev("Tracing.tracingComplete",{"stream":"private","dataLossOccurred":case=="loss"},sid)
        elif m=="IO.read":r={"data":'{"traceEvents":[]}',"eof":True}
        elif m=="IO.close":assert p=={"handle":"private"}
        elif m=="DOM.getDocument":r={"root":{"nodeId":1}}
        elif m=="DOM.querySelector":r={"nodeId":2}
        elif m=="CSS.getPlatformFontsForNode":r={"fonts":[{"isCustomFont":case!="font","glyphCount":1}]}
        elif m=="Browser.close":pass
        else:raise RuntimeError()
        write(dict(id=c["id"],result=r,**({"sessionId":s} if s else {})))
        if m=="Browser.close":return

if __name__=="__main__":peer(sys.argv[1],sys.argv[2])
