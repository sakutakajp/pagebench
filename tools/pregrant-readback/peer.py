"""Overlay a bounded event table on Slot 65's fixed closed peer. No network code."""
from pathlib import Path
import os
import subprocess
import sys

prior=Path(__file__).resolve().parent.parent/"page-capability"/"peer.py"
if not sys.argv[2].startswith("q_"):
    os.execv(sys.executable,[sys.executable,"-I","-B",str(prior),*sys.argv[1:]])
sys.path.insert(0,str(prior.parent))
from peer import recv,send

def run(case):
    mode,subject,stage,order=case[2:].split("-")
    out=sys.stdout.buffer
    out.write(b"PB1 ISOLATED\n");out.flush()
    assert sys.stdin.buffer.read(1)==b"G"
    child=subprocess.Popen([sys.executable,"-I","-B",str(prior),"peer","slot64"],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
        close_fds=True,env={"PATH":"/usr/bin:/bin","LANG":"C"})
    def event(method,p,session=None):
        send(out,dict(method=method,params=p,**({"sessionId":session} if session else {})))
    def change(row,s=None):
        event("Target.targetInfoChanged",{"targetInfo":row},s)
    def revise():
        nonlocal injected
        if (injected and mode!="storm") or (mode=="trafficthird" and context_count!=3):return
        injected=True
        row=dict(rows[subject]); k=row["targetId"]
        if mode in ("title","pair","unconfirmed"):
            title="about:blank" if subject in ("page","strip") else "private-presentation"
            row["title"]=title
            if mode!="unconfirmed":
                names=("page","strip") if subject in ("page","strip") else ("ui","extra")
                titles.update({rows[n]["targetId"]:title for n in names})
        if mode in ("context","revert"):row["browserContextId"]="foreign"
        if mode=="url":row["url"]="chrome://private-other/"
        if mode=="type":row["type"]="browser_ui" if subject=="page" else "page"
        if mode=="identity":row["targetId"]="foreign"
        if mode=="attachment":row["attached"]=not row["attached"]
        if mode=="rights":row["canAccessOpener"]=True
        if mode=="striprole":row["embedderData"]={**row["embedderData"],"tabPinned":True}
        if mode=="detach":
            event("Target.detachedFromTarget",{"sessionId":ui_session,"targetId":k});return
        if mode=="reattach":
            event("Target.attachedToTarget",{"sessionId":"fresh","targetInfo":row,"waitingForDebugger":True});return
        if mode=="second":
            event("Target.targetCreated",{"targetInfo":{**row,"type":"page","targetId":"second","url":"about:blank"}});return
        if mode in ("traffic","trafficthird"):
            event("Fetch.requestPaused",{"request":{"method":"GET","url":"http://127.0.0.1:47500/fixture"},
                "frameId":"foreign","requestId":"foreign","networkId":"foreign","resourceType":"Document"},ui_session);return
        for _ in range(9 if mode=="over" else 8 if mode=="limit" else 1):
            change(row,"other-session" if mode=="session" else None)
        if mode=="revert":change(rows[subject])
        if mode=="pair":
            backing=rows["page" if subject=="strip" else "ui"]
            change({**backing,"title":title})
        if mode=="mixed":
            for v in rows.values():
                if v["targetId"]!=k:change(v)
    try:
        rows={}; titles={}; queue=[]; ui_session=page_session=None
        injected=False; direct=context_count=0
        while (cmd:=recv(sys.stdin.buffer)) is not None:
            op=cmd["method"]; params=cmd["params"]; s=cmd.get("sessionId")
            if op=="Target.createTarget":
                rows.clear();titles.clear();queue.clear();injected=False;direct=0;context_count+=1
            send(child.stdin,cmd)
            while True:
                m=recv(child.stdout)
                if m is None:raise ValueError("peer ended")
                if "method" in m:
                    t=m["params"].get("targetInfo",{});typ=t.get("type")
                    if op=="Target.createTarget" and typ in ("tab","browser_ui","page"):
                        role={"page":"page","browser_ui":"ui","tab":"strip" if "embedderData" in t else "extra"}[typ]
                        rows[role]=dict(t)
                        if typ=="page" and m["method"]=="Target.attachedToTarget":page_session=m["params"]["sessionId"]
                        if typ=="browser_ui" or role=="extra":
                            queue.append(m)
                            if m["method"]=="Target.attachedToTarget":
                                ui_session=m["params"]["sessionId"]
                                create_ui,create_extra,attach=queue
                                if order=="attach":create_ui["params"]["targetInfo"]["attached"]=True
                                for pkt in ([attach,create_ui,create_extra] if order=="attach" else [create_ui,attach,create_extra]):
                                    send(out,pkt)
                                queue.clear()
                            continue
                    send(out,m);continue
                assert m["id"]==cmd["id"]
                result=m.get("result",{})
                if all(n in rows for n in ("strip","extra","ui","page")):
                    which=None
                    if op=="Target.getTargetInfo" and params and "targetInfo" in result:
                        direct+=1
                        if direct==3 or mode=="storm" and direct%8==3:which="direct"
                    if op=="Target.getTargetInfo" and (s==ui_session or s==page_session) and s:
                        which="uiself" if s==ui_session else "pageself"
                    if op=="Target.getTargets":which="bulk" if params["filter"]==[{}] else "filtered"
                    if which==stage:revise()
                for row in result.get("targetInfos",[]) + ([result["targetInfo"]] if "targetInfo" in result else []):
                    if row["targetId"] in titles:row["title"]=titles[row["targetId"]]
                    if mode=="badread" and injected and row.get("type")=="browser_ui" and op=="Target.getTargets":
                        row["attached"]=False
                if op=="Target.disposeBrowserContext":rows.clear()
                send(out,m);break
            if op=="Browser.close":break
    finally:
        child.stdin.close();child.wait(timeout=5);child.stdout.close()
        assert child.returncode==0

if __name__=="__main__":run(sys.argv[2])
