"""Offline analysis. Each input belongs to one sealed browser session.

The phase markers are emitted ONLY by our offline controls. They can establish
a relationship in the control; they are never inferred or injected on a site.
"""
from math import isfinite

class Hold(ValueError):
    pass

def need(value, label):
    if not value:
        raise Hold(label)

def owned(row):
    return row["frame"], row["loader"], row["url"]

def document_timeline(log, before, after):
    frame, loader, url = owned(before)
    need(all(isinstance(v, str) and v for v in (frame, loader, url)), "ANCHOR")
    need(after["frame"] == frame, "FRAME_CHANGED")
    need(after["url"] == url, "DOCUMENT_URL_CHANGED")
    need(after["loader"] == loader, "DOCUMENT_REPLACED")
    starts, responses, commits, histories, finished, attempts = [], [], [], [], [], []
    for i, (kind, p) in enumerate(log):
        if kind in ("Network.requestWillBeSent", "Network.responseReceived") and p.get("type") == "Document":
            need(p.get("frameId") == frame, "DOCUMENT_FRAME")
            (starts if kind.endswith("WillBeSent") else responses).append((i, p))
        elif kind == "Page.frameStartedNavigating":
            need(p.get("frameId")==frame and p.get("url")==url, "ATTEMPT_SCOPE")
            attempts.append((i,p))
        elif kind == "Network.loadingFinished":
            finished.append((i, p.get("requestId")))
        elif kind == "Page.frameNavigated":
            f = p["frame"]
            need("parentId" not in f and f["id"] == frame, "DOCUMENT_FRAME")
            commits.append((i, f))
        elif kind == "Page.navigatedWithinDocument":
            need(set(p) == {"frameId","url","navigationType"} and p["frameId"] == frame
                 and p["url"] == url and p["navigationType"] == "historyApi", "HISTORY_FIELDS")
            histories.append(i)
    need(len(starts) == len(responses) == len(commits) == 1, "DOCUMENT_MULTIPLICITY")
    (si, start), (ri, resp), (ci, commit) = starts[0], responses[0], commits[0]
    request = start["request"]
    answer = resp["response"]
    need(request.get("url") == answer.get("url") == commit.get("url") == url, "DOCUMENT_URL")
    need(start.get("loaderId") == resp.get("loaderId") == commit.get("loaderId") == loader, "DOCUMENT_LOADER")
    need(len(attempts)==1 and attempts[0][1].get("loaderId")==loader and
         attempts[0][1].get("navigationType")=="differentDocument" and attempts[0][0]<ci, "ATTEMPT_BINDING")
    rid = start.get("requestId")
    ends = [i for i, r in finished if r == rid]
    need(isinstance(rid,str) and rid and resp.get("requestId") == rid and len(ends) == 1
         and "redirectResponse" not in start and request.get("method") == "GET"
         and answer.get("status") == 200 and answer.get("mimeType") == "text/html", "DOCUMENT_RESPONSE")
    need(si < ri < ci and ri < ends[0] and all(i > max(ci, ends[0]) for i in histories), "DOCUMENT_ORDER")
    return len(histories)

def trace_timeline(events, log, initial, before, after, action):
    """Produce a finite laboratory verdict. No speed score or live admission."""
    need(action in ("CONTROL","REPLACE","PUSH","RELOAD","OTHER_URL"),"CASE")
    frame, loader, url = owned(before)
    need(initial["frame"] == frame and initial["loader"] != loader and initial["url"] == "about:blank", "INITIAL")
    starts = [e for e in events if e.get("name") == "navigationStart" and e.get("args",{}).get("frame") == frame]
    need(len(starts)<=128 and all(type(e.get("ts")) in (int,float) and isfinite(e["ts"]) for e in starts), "TRACE_LIMIT")
    targets = [e for e in starts if e["args"].get("data",{}).get("documentLoaderURL") == url
               and e["args"]["data"].get("navigationId") == loader]
    need(len(targets)==1, "TARGET_MISSING_OR_DUPLICATE")
    def marker(name):
        hits = [e for e in events if e.get("name")==name and "blink.user_timing" in e.get("cat","").split(",")]
        need(len(hits)==1, "LAB_MARKER")
        return hits[0]["ts"]
    begin, end = marker("pb-history-begin"), marker("pb-history-end")
    need(targets[0]["ts"] < begin < end, "LAB_ORDER")
    target=targets[0]
    prefix=[e for e in starts if e["ts"]<target["ts"]]
    need(len(prefix)<=1 and all(e["args"].get("data",{}).get("navigationId")==initial["loader"] and
         e["args"]["data"].get("documentLoaderURL")=="about:blank" for e in prefix),"INITIAL_PREFIX")
    later = [e for e in starts if e["ts"] > target["ts"]]
    need(all(e["ts"] != targets[0]["ts"] for e in starts if e is not targets[0]), "AMBIGUOUS_ORDER")
    # Establish an actual second commit separately before crediting a negative.
    if action in ("RELOAD","OTHER_URL"):
        need(len(later)==1, "NEGATIVE_EXTRA_START")
        ids=None
        need(after["frame"]==frame and after["loader"] != loader
             and (after["url"]==url if action=="RELOAD" else after["url"]!=url), "NEGATIVE_ANCHOR")
        for kind, key in [("Network.requestWillBeSent","request"),("Network.responseReceived","response"),("Page.frameNavigated","frame")]:
            rows=[p for m,p in log if m==kind and (p.get("type")=="Document" or key=="frame")]
            need(len(rows)==2,"NEGATIVE_DOCUMENT_COUNT")
            if key in ("request","response"):
                pair=[p.get("requestId") for p in rows]
                need(all(isinstance(x,str) and x for x in pair) and pair[0]!=pair[1],"NEGATIVE_REQUEST_ID")
                if key=="request":
                    need(all(p["request"].get("method")=="GET" and "redirectResponse" not in p for p in rows),"NEGATIVE_REQUEST")
                    ids=pair
                else: need(pair==ids,"NEGATIVE_RESPONSE_ID")
            for p, a in zip(rows,(before,after)):
                record=p[key]
                need(record["url"]==a["url"] and (record.get("id") if key=="frame" else p.get("frameId"))==frame
                     and (record.get("loaderId") if key=="frame" else p.get("loaderId"))==a["loader"],"NEGATIVE_BINDING")
                if key=="response": need(record.get("status")==200 and record.get("mimeType")=="text/html","NEGATIVE_RESPONSE")
        for rid in ids:
            need(sum(m=="Network.loadingFinished" and p.get("requestId")==rid for m,p in log)==1,"NEGATIVE_TERMINAL")
        matches=[e for e in later if e["args"].get("data",{}).get("navigationId")==after["loader"]
                 and e["args"]["data"].get("documentLoaderURL")==after["url"] and begin<e["ts"]<end]
        need(len(matches)==1,"NEGATIVE_TRACE")
        try: document_timeline(log,before,after)
        except Hold as err:
            need(str(err)==("DOCUMENT_REPLACED" if action=="RELOAD" else "DOCUMENT_URL_CHANGED"),"NEGATIVE_REASON")
        else: raise Hold("NEGATIVE_ACCEPTED")
        return {"case":action,"relation":"NEW_DOCUMENT_REJECTED","documentResponses":2,"liveAdmission":False}
    history=document_timeline(log,before,after)
    need(history==int(action!="CONTROL"), "HISTORY_COUNT")
    need(sum(e["args"].get("data",{}).get("documentLoaderURL")==url for e in starts)==1,"DUPLICATE_TARGET")
    seen_ids={loader}
    for e in later:
        data=e.get("args",{}).get("data",{})
        uri=data.get("documentLoaderURL")
        need(uri=="", "LATE_URL_MISSING" if uri is None else "LATE_OTHER_URL")
        nav_id=data.get("navigationId")
        need(isinstance(nav_id,str) and nav_id and nav_id not in seen_ids and nav_id!=initial["loader"],"LATE_ID")
        seen_ids.add(nav_id)
        need(data.get("isOutermostMainFrame") is True and data.get("isLoadingMainFrame") is True,"LATE_FRAME")
    within=[e for e in later if begin<e["ts"]<end]
    commits=[e for e in events if e.get("name")=="RenderFrameHostImpl::DidCommitSameDocumentNavigation"
             and e.get("args",{}).get("render_frame_host",{}).get("frame_type")=="PRIMARY_MAIN_FRAME"]
    need(all(e.get("ph")=="X" and e["args"].get("url")==url for e in commits),"HISTORY_TRACE_URL")
    # Only the lab has action markers. Even a perfect count alone never attests a live trace.
    scope = ("NO_LATE_START" if not later else "ONE_START_IN_ACTION" if
             history==len(later)==len(within)==1 else "UNRESOLVED")
    return {"case":action,"cdpRelation":"SAME_DOCUMENT" if history else "UNCHANGED",
            "markerRelation":scope,"liveAdmission":False,"documentResponses":1,
            "historyEvents":history,"lateStarts":len(later),"insideAction":len(within),
            "outsideAction":len(later)-len(within),"primaryHistoryCommits":len(commits)}

def project(events, log, initial, before, after):
    """Bounded dimensions of original evidence, even when a case is held."""
    selected=before["frame"]
    ids=(initial["loader"],before["loader"],after["loader"])
    urls=("about:blank",before["url"],after["url"])
    selected_starts=[e for e in events if e.get("name")=="navigationStart" and
                     e.get("args",{}).get("frame")==selected]
    if len(selected_starts)>128: return {"shape":"COUNT_LIMIT"}
    bins={}
    for e in selected_starts:
        data=e["args"].get("data") or {}
        uri=data.get("documentLoaderURL"); token=data.get("navigationId")
        where=("MISSING" if uri is None else "EMPTY" if uri=="" else
               "BLANK" if uri==urls[0] else "SELECTED" if uri==urls[1] else
               "FINAL" if uri==urls[2] else "OTHER")
        who=("MISSING" if not token else "INITIAL" if token==ids[0] else
             "SELECTED" if token==ids[1] else "FINAL" if token==ids[2] else "DISTINCT")
        key=where+"_"+who
        bins[key]=bins.get(key,0)+1
    return {"starts":bins,"sameFrame":before["frame"]==after["frame"],"sameLoader":ids[1]==ids[2],
            "docResponses":sum(m=="Network.responseReceived" and p.get("type")=="Document" for m,p in log),
            "frameCommits":sum(m=="Page.frameNavigated" for m,p in log),
            "sameDocument":sum(m=="Page.navigatedWithinDocument" for m,p in log)}
