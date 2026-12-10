"""Marker-free classification. URL strings and identifiers never leave the controller."""
from math import isfinite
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
    stamp=target[0]["ts"]
    need(all(type(e.get("ts")) in (int,float) and isfinite(e["ts"]) for e in starts),"TRACE_TIME")
    empty=[e for e in starts if e["args"].get("data",{}).get("documentLoaderURL") == ""]
    documents=1 if last["loader"]==l else 2
    need(len(empty)<=documents,"EMPTY_COUNT")
    for e in empty:
        d=e["args"]["data"]; ident=d.get("navigationId")
        need(isinstance(ident,str) and ident and ident not in (l,initial["loader"],last["loader"]) and
             sum(other["args"].get("data",{}).get("navigationId")==ident for other in starts)==1,"EMPTY_ID")
        need(d.get("isOutermostMainFrame") is True and d.get("isLoadingMainFrame") is True and
             sum(other["ts"]==e["ts"] for other in starts)==1,"EMPTY_FRAME_OR_TIME")
    meaningful=[e for e in starts if e not in empty and e is not target[0]]
    prefix=[e for e in meaningful if e["ts"]<=stamp]
    need(len(prefix)<=1 and all(e["ts"]<stamp and e["args"].get("data",{}).get("documentLoaderURL")=="about:blank" and
         e["args"]["data"].get("navigationId")==initial["loader"] for e in prefix),"TRACE_PREFIX")
    later=[e["args"].get("data",{}) for e in meaningful if e["ts"]>stamp]
    if last["loader"]!=l:
        # Cross-document proof uses the real second request, response, completed delivery,
        # commit, trace navigation and final top-frame readback, even when the URL is reused.
        need(last["url"] in (ONE,TWO),"FOREIGN_DOCUMENT")
        attempts=[i for i,(method,p) in enumerate(log) if method=="Page.frameStartedNavigating"]
        need(len(attempts)==2 and attempts[0]<attempts[1],"NEW_COUNT")
        ids=[]
        for part,anchor in ((log[:attempts[1]],first),(log[attempts[1]:],last)):
            need(document_timeline(part,anchor,anchor)==0,"NEW_HISTORY")
            ids.append(next(p["requestId"] for m,p in part if m=="Network.requestWillBeSent" and p.get("type")=="Document"))
        need(ids[0]!=ids[1],"NEW_IDS")
        need(len(later)==1 and sum(d.get("documentLoaderURL")==last["url"] and d.get("navigationId")==last["loader"] for d in later)==1,"NEW_TRACE")
        return "NEW_SAME_URL" if last["url"]==url else "NEW_OTHER_URL"
    need(not later,"UNBOUND_LATE_URL")
    return stable_history(log,first,last,baseline,final)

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


def committed_pair(log, initial, first, last):
    """Prove two completed top-level documents from their actual network/commit events."""
    if not (initial["frame"] == first["frame"] == last["frame"] and initial["url"] == "about:blank"
            and first["url"] == ONE and last["url"] in (ONE,TWO) and
            all(isinstance(a["loader"],str) and a["loader"] for a in (initial,first,last)) and
            len({a["loader"] for a in (initial,first,last)}) == 3):
        return None
    rows = [(m,p) for m,p in log if m in ("Page.frameNavigated","Network.loadingFinished","Network.loadingFailed",
            "Page.navigatedWithinDocument") or
            (m in ("Network.requestWillBeSent","Network.responseReceived") and p.get("type")=="Document")]
    if len(rows) != 8:
        return None
    ids = set()
    for offset, anchor in ((0,first), (4,last)):
        group = rows[offset:offset+4]
        if [m for m,p in group[:2]] != ["Network.requestWillBeSent","Network.responseReceived"] or {
                m for m,p in group[2:]} != {"Page.frameNavigated","Network.loadingFinished"}:
            return None
        request, reply = group[0][1], group[1][1]
        commit = dict(group)["Page.frameNavigated"].get("frame",{})
        rid = request.get("requestId")
        if not (isinstance(rid,str) and rid and rid not in ids and "redirectResponse" not in request and
                request.get("request",{}).get("method")=="GET" and
                request["request"].get("url")==reply.get("response",{}).get("url")==commit.get("url")==anchor["url"] and
                reply["response"].get("status")==200 and reply["response"].get("mimeType")=="text/html" and
                reply.get("requestId")==rid==dict(group)["Network.loadingFinished"].get("requestId") and
                request.get("frameId")==reply.get("frameId")==commit.get("id")==anchor["frame"] and
                "parentId" not in commit and
                request.get("loaderId")==reply.get("loaderId")==commit.get("loaderId")==anchor["loader"]):
            return None
        ids.add(rid)
    return "TWO_COMMITS_SAME_URL" if first["url"]==last["url"] else "TWO_COMMITS_OTHER_URL"
