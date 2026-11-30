"""Controlled transcript around the immutable root-self pipe peer. Synthetic only."""
import json
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
UI="chrome://webui-browser/"
STRIP={"tabStripIndex":0,"tabActive":True,"tabPinned":False}


def recv(stream):
    data=bytearray()
    while len(data)<=1048576:
        c=stream.read(1)
        if c==b"\0":return json.loads(data)
        if not c:return None
        data.extend(c)
    raise ValueError("frame size")


def send(stream,obj):
    stream.write(json.dumps(obj).encode()+b"\0")
    stream.flush()


def run(case):
    child=subprocess.Popen([sys.executable,"-I","-B",str(HERE.parent/"root-self"/"controls.py"),"peer",
                            {"active_worker":"two_active","broker_path":"bad_path","broker_frame":"bad_frame",
                             "broker_marker":"no_marker","broker_ack":"wrong_ack"}.get(case,"empty")],stdin=subprocess.PIPE,
                           stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env={"PATH":"/usr/bin:/bin","LANG":"C"},close_fds=True)
    inp,out=sys.stdin.buffer,sys.stdout.buffer
    page_sid=None; frame_reads=direct_reads=0; ctx=None; rows={}; gone=set(); reads={}; ui_sessions=set()
    def event(name,p,s=None):
        send(out,{"method":name,"params":p,**({"sessionId":s} if s else {})})
    def create(t):
        rows[t["targetId"]]=t
        event("Target.targetCreated",{"targetInfo":t})
    try:
        while (cmd:=recv(inp)) is not None:
            op,p,s=cmd["method"],cmd["params"],cmd.get("sessionId")
            assert op not in ("Target.attachToTarget","Target.detachFromTarget","Target.autoAttachRelated")
            if s in ui_sessions:
                if op=="Target.getTargetInfo" and p=={} and ctx:
                    t=dict(rows["ui"+ctx])
                    if case=="ui_self_identity":t["targetId"]="wrong"
                    send(out,{"id":cmd["id"],"result":{"targetInfo":t},"sessionId":s});continue
                assert op=="Fetch.failRequest"
            if op=="Target.getTargetInfo" and not p and s and s==page_sid:
                page, = (t for t in rows.values() if t["type"]=="page")
                result=dict(page)
                if case=="page_self_foreign":result["browserContextId"]="foreign"
                send(out,{"id":cmd["id"],"result":{"targetInfo":result},
                          "sessionId":"forged" if case=="page_self_reply_session" else s})
                continue
            if op=="Target.getTargetInfo" and p:
                assert s is None and set(p)=={"targetId"}
                k=p["targetId"]
                if k in gone:
                    if case=="still_registered":
                        send(out,{"id":cmd["id"],"result":{"targetInfo":{}}})
                    else:
                        error={"code":-32602,"message":"No target with given id found"}
                        if case=="other_error":error.update(message="fake private detail")
                        send(out,{"id":cmd["id"],"error":error})
                    continue
                direct_reads+=1
                if case=="slot63" and direct_reads==8:
                    page,=(v for v in rows.values() if v["type"]=="page")
                    event("Target.targetInfoChanged",{"targetInfo":page})
                t=dict(rows[k]);reads[k]=reads.get(k,0)+1
                if case=="unstable" and reads[k]==2 and t["type"]=="tab":t["title"]="different"
                if case=="direct_alias":t["targetId"]="foreign"
                if case=="epoch_change" and reads[k]==2:event("Target.targetInfoChanged",{"targetInfo":rows[k]})
                if t["type"]=="page" and reads[k] in (1,3):
                    once=reads[k]==1
                    shape=dict(t)
                    if case=="title_settles" and once:
                        shape["title"]="about:blank"
                        rows[k]["title"]="about:blank"
                        rows["t"+ctx]["title"]="about:blank"
                    if case=="unconfirmed_title" and once:shape["title"]="about:blank"
                    if case=="attachment_flip" and once:shape["attached"]=False
                    if case=="authority_flip" and once:shape["canAccessOpener"]=True
                    if case=="context_flip" and once:shape["browserContextId"]="elsewhere"
                    if case=="url_flip" and once:shape["url"]="chrome://private-value/"
                    if case=="false_title" and once:shape["title"]="private-value"
                    if case=="noisy_page" or (once and case in {"settled_single","same_page","title_settles","attachment_flip",
                            "authority_flip","url_flip","context_flip","false_title","ui_plus_page_change",
                            "bulk_loss_plus_change","wrapped_change","post_sample_mutation",
                            "unconfirmed_title","wrong_session_event","changed_and_lost_page"}):
                        event("Target.targetInfoChanged",{"targetInfo":shape},"unowned" if case=="wrong_session_event" else None)
                        if case.endswith("_flip"):event("Target.targetInfoChanged",{"targetInfo":t})
                if case=="post_sample_mutation" and reads[k]==3 and t["type"]=="browser_ui":t["url"]=UI+"?private"
                if case=="wrapped_change" and reads[k]==1 and t["type"]=="tab":
                    event("Target.targetInfoChanged",{"targetInfo":t})
                send(out,{"id":cmd["id"],"result":{"targetInfo":t}});continue
            if op=="Target.createTarget":
                ctx=p["browserContextId"];frame_reads=direct_reads=0
                assert p=={"url":"about:blank","forTab":False,"browserContextId":ctx}
            if op=="Page.navigate":
                if case=="late_ui":
                    create({**rows["ui"+ctx],"targetId":"late-ui"})
                if case=="late_wrapper":
                    create({**rows["extra"+ctx],"targetId":"late"})
                if case=="ui_pause_lost":
                    event("Target.targetInfoChanged",{"targetInfo":{**rows["ui"+ctx],"attached":False}})
                if case=="ui_title_change":
                    event("Target.targetInfoChanged",{"targetInfo":{**rows["ui"+ctx],"title":"changed"}})
                if case=="early_destroy":event("Target.targetDestroyed",{"targetId":"extra"+ctx})
                for row in rows.values():
                    if row["type"]=="page" or row.get("embedderData")==STRIP:row["url"]=p["url"]
            send(child.stdin,cmd)
            while True:
                m=recv(child.stdout)
                if m is None:raise ValueError("early peer end")
                method=m.get("method")
                if method=="Fetch.requestPaused" and op=="Page.navigate" and case=="foreign_broker_pause" and len(gone)>=6:
                    m["sessionId"]="private-session"+ctx
                if method=="Target.targetCreated" and m["params"]["targetInfo"]["type"]=="tab":
                    t=m["params"]["targetInfo"];t.update(title="",embedderData=dict(STRIP))
                    if case=="strip_absent":del t["embedderData"]
                    if case=="strip_wrong_type":t["embedderData"]["tabStripIndex"]=False
                    if case not in ("single","settled_single"):
                        url={"slot63":"chrome://private-value/","slot64":"chrome://private-value/","delayed_ui":"chrome://private-value/","toolbar_seen":"chrome://webui-toolbar.top-chrome/","blank_ui":"","other_internal":"chrome://private-value/","known_shell":"chrome://webui-browser/",
                             "known_search":"chrome://tab-search.top-chrome/","ui_plus_page_change":"chrome://private-value/","split_doc":"chrome://tab-search.top-chrome/split_new_tab_page.html",
                             "query":"chrome://webui-toolbar.top-chrome/?private",
                             "generic_scheme":"https://private.invalid/"}.get(case,UI)
                        u={**t,"targetId":"ui"+ctx,"type":"browser_ui","url":url,"title":"" if case in ("empty_title","slot64") else "Synthetic UI"}
                        u.pop("embedderData",None)
                        x={**u,"targetId":"extra"+ctx,"type":"tab"}
                        if case=="extra_strip":x["embedderData"]=dict(STRIP)
                        if case=="different_title":x["title"]="other"
                        if case=="wrapper_attached":x["attached"]=True
                        if case=="foreign_context":x["browserContextId"]="default"
                        if case=="opener":x["openerId"]="other"
                        if case=="toolbar_ui_first":
                            create({**u,"url":"chrome://webui-toolbar.top-chrome/"})
                        if case=="slot64":
                            # A strip wrapper, then unexpected internal UI before
                            # page/return; later transcript is an explicit hypothesis.
                            create(t);create(u);create(x)
                        else:
                            create(x)
                        if case=="tab_session":
                            event("Target.attachedToTarget",{"targetInfo":{**x,"attached":True},
                                  "sessionId":"forbidden","waitingForDebugger":True})
                        if case!="slot64":create(u)
                        u["attached"]=True;sid="private-session"+ctx;ui_sessions.add(sid)
                        pending_ui={"targetInfo":u,"sessionId":sid,"waitingForDebugger":case!="ui_active"}
                        if case not in ("delayed_ui","ui_never_paused"):
                            event("Target.attachedToTarget",pending_ui)
                        if case=="third":create({**x,"targetId":"third"})
                        if case=="two_pages":create({**u,"targetId":"foreign-page","type":"page","url":"about:blank"})
                        if case=="late_worker":create({**u,"targetId":"foreign-worker","type":"worker"})
                    rows[t["targetId"]]=dict(t)
                    if case=="slot64":continue
                if method in ("Target.targetCreated","Target.attachedToTarget") and m["params"].get("targetInfo",{}).get("type")=="page":
                    t=m["params"]["targetInfo"];t["title"]="";rows[t["targetId"]]=dict(t)
                    if method=="Target.attachedToTarget":
                        page_sid=m["params"]["sessionId"]
                        if case=="session_reuse":m["params"]["sessionId"]="private-session"+ctx
                if method=="Target.targetDestroyed":
                    k=m["params"]["targetId"];rows.pop(k,None);gone.add(k)
                if m.get("id")==cmd["id"]:
                    result=m["result"]
                    if op=="Target.createTarget" and case=="delayed_ui":
                        event("Target.attachedToTarget",pending_ui)
                    if op=="Page.getFrameTree" and case in ("blank_loader_missing","blank_loader_changed"):
                        frame_reads+=1
                        f=result["frameTree"]["frame"]
                        if case=="blank_loader_missing":f.pop("loaderId",None)
                        elif frame_reads==2:f["loaderId"]="switched"

                    if op=="Target.createTarget" and case=="ui_traffic":
                        event("Network.requestWillBeSent",{"request":{"url":"https://private.invalid/","method":"GET"},
                              "type":"Image","requestId":"opaque"},"private-session"+ctx)
                    if op=="Target.createTarget" and case=="return_tab":result["targetId"]="t"+ctx
                    if op=="Target.getTargets" and ctx:
                        full=p=={"filter":[{}]}
                        bulk=[dict(rows.get(t["targetId"],t)) for t in result["targetInfos"]]
                        if full and "ui"+ctx in rows and case!="ui_missing":bulk.append(dict(rows["ui"+ctx]))
                        if full and case=="extra_in_bulk":bulk.append(dict(rows["extra"+ctx]))
                        if full and case in ("missing_normal","bulk_loss_plus_change"):bulk=[t for t in bulk if t["type"]!="tab"]
                        if full and case=="changed_and_lost_page":bulk=[t for t in bulk if t["type"]!="page"]
                        if full and case=="duplicate_row" and bulk:bulk.append(bulk[-1])
                        if full and case=="bulk_bool":
                            for t in bulk:
                                if t["type"]=="tab":t.update(embedderData={**STRIP,"tabActive":1})
                        if full and case=="bulk_drift" and bulk:bulk[0]["title"]="foreign"
                        result["targetInfos"]=bulk
                    if op=="Target.disposeBrowserContext":
                        if "ui"+ctx in rows:
                            event("Target.detachedFromTarget",{"targetId":"ui"+ctx,"sessionId":"private-session"+ctx})
                            for k in ("ui"+ctx,"extra"+ctx):
                                if case=="missing_destroy" and k.startswith("extra"):
                                    del rows[k];gone.add(k);continue
                                event("Target.targetDestroyed",{"targetId":k});del rows[k];gone.add(k)
                        ctx=None
                    send(out,m);break
                send(out,m)
            if op=="Browser.close":return
    finally:
        child.stdin.close();child.wait(timeout=4);child.stdout.close()
        assert child.returncode==0


if __name__=="__main__":
    if sys.argv[1]=="service":
        sys.stdout.buffer.write(b"PB1 ISOLATED\n");sys.stdout.buffer.flush()
        assert sys.stdin.buffer.read(1)==b"G"
    run(sys.argv[2])
