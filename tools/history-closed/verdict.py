"""Marker-free classification. URL strings and identifiers never leave the controller."""
from timeline import Hold, need, document_timeline, project

ONE="https://timeline.invalid/one"
TWO="https://timeline.invalid/two"
EXPECTED={"CONTROL":"UNCHANGED","REPLACE":"SAME_REPLACE","PUSH":"SAME_PUSH","RELOAD":"NEW_SAME_URL","OTHER_URL":"NEW_OTHER_URL"}

def stable_history(log,first,last,baseline,final):
    url=first["url"]
    history=document_timeline(log,first,last)
    need(history in (0,1),"HISTORY_COUNT")
    entries=final["entries"]
    need(len(entries)<=4 and final["currentIndex"]==len(entries)-1 and bool(entries),"HISTORY_INDEX")
    if entries[0]["url"]=="about:blank":
        need(any(e["id"]==entries[0]["id"] and e["url"]=="about:blank" for e in baseline["entries"]),"HISTORY_PREFIX")
        entries=entries[1:]
    need(entries and all(e["url"]==url and type(e["id"]) is int for e in entries)
         and len({e["id"] for e in entries})==len(entries),"HISTORY_ENTRIES")
    need(len(entries)==1 or (len(entries)==2 and history==1),"HISTORY_LENGTH")
    if len(entries)==2:return "SAME_PUSH"
    return "SAME_REPLACE" if history else "UNCHANGED"

def classify(events, log, initial, first, last, baseline, final):
    f=first["frame"]; l=first["loader"]; url=first["url"]
    need(url==ONE and initial["url"]=="about:blank" and initial["frame"]==f==last["frame"]
         and l!=initial["loader"],"FRAME")
    starts=[e for e in events if e["name"]=="navigationStart" and e.get("args",{}).get("frame")==f]
    need(0<len(starts)<=128,"TRACE_COUNT")
    target=[e for e in starts if e["args"].get("data",{}).get("documentLoaderURL")==url and e["args"]["data"].get("navigationId")==l]
    need(len(target)==1,"TRACE_TARGET")
    stamp=target[0]["ts"]; later=[]
    for e in starts:
        if e is target[0]:continue
        d=e["args"].get("data",{})
        if e["ts"]<=stamp:
            need(e["ts"]<stamp and d.get("documentLoaderURL")=="about:blank" and d.get("navigationId")==initial["loader"]
                 and sum(x["ts"]<stamp for x in starts)==1,"TRACE_PREFIX")
        else: later.append(d)
    if last["loader"]!=l:
        # Cross-document proof uses the real second request, response, completed delivery,
        # commit, trace navigation and final top-frame readback, even when the URL is reused.
        need(last["url"] in (ONE,TWO),"FOREIGN_DOCUMENT")
        for method in ("Network.requestWillBeSent","Network.responseReceived","Page.frameNavigated"):
            rows=[p for m,p in log if m==method and (m=="Page.frameNavigated" or p.get("type")=="Document")]
            need(len(rows)==2,"NEW_COUNT")
            ids=[]
            for p,a in zip(rows,(first,last)):
                if method=="Page.frameNavigated":
                    obj=p["frame"]
                    need("parentId" not in obj and obj["id"]==f and obj["url"]==a["url"] and obj["loaderId"]==a["loader"],"NEW_COMMIT")
                else:
                    obj=p["request" if method.endswith("WillBeSent") else "response"]
                    need(p["frameId"]==f and p["loaderId"]==a["loader"] and obj["url"]==a["url"]
                         and "redirectResponse" not in p,"NEW_BINDING")
                    ids.append(p["requestId"])
                    if method.endswith("WillBeSent"):need(obj["method"]=="GET","NEW_METHOD")
                    else:need(obj["status"]==200 and obj["mimeType"]=="text/html","NEW_RESPONSE")
            if method.endswith("WillBeSent"):
                request_ids=ids
                need(len(set(ids))==2,"NEW_IDS")
            if method.endswith("Received"):need(ids==request_ids,"NEW_IDS")
        need(all(sum(m=="Network.loadingFinished" and p.get("requestId")==i for m,p in log)==1 for i in request_ids),"NEW_FINISH")
        need(sum(d.get("documentLoaderURL")==last["url"] and d.get("navigationId")==last["loader"] for d in later)==1,"NEW_TRACE")
        return "NEW_SAME_URL" if last["url"]==url else "NEW_OTHER_URL"
    result=stable_history(log,first,last,baseline,final)
    # Pinned DevTools regards an explicit empty documentLoaderURL as a non-document
    # mark. Missing fields and meaningful extra document navigations never qualify.
    seen={l,initial["loader"]}
    for d in later:
        nav_id=d.get("navigationId")
        need(isinstance(nav_id,str) and nav_id and nav_id not in seen,"AMBIGUOUS_LATE_ID")
        seen.add(nav_id)
        need(d.get("isOutermostMainFrame") is True and d.get("isLoadingMainFrame") is True,"LATE_FRAME")
        need("documentLoaderURL" in d and d["documentLoaderURL"]=="","UNBOUND_LATE_URL")
    return result

def observation(events,log,initial,first,last,base,end):
    facts=project(events,log,initial,first,last)
    facts["historyEntriesAtSelectedUrl"]=sum(e.get("url")==first["url"] for e in end["entries"])
    if first["loader"]==last["loader"]:
        try: facts["cdpHistory"]=stable_history(log,first,last,base,end)
        except Hold as err: facts["cdpHistory"]="HOLD_"+str(err)
    else: facts["cdpHistory"]="CHANGED_LOADER"
    try: actual=classify(events,log,initial,first,last,base,end)
    except Hold as fault:actual="HOLD_"+str(fault)
    return {"classification":actual,"evidence":facts}
