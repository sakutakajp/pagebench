"""Exercise the shipped controller with a scripted CDP pipe and the real private source."""
from pathlib import Path
import importlib.util
import json
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from entry import runtime as run
spec=importlib.util.spec_from_file_location("prior_controls",HERE.parent/"page-capability"/"controls.py")
prior=importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
from dispatcher import Sidecar

CASES={}
for order in ("attach","create"):
    for kind in ("ui","extra","strip","page"):
        for mode in ("identical","title"):
            CASES[f"q_{mode}-{kind}-direct-{order}"]="PASS"
for order in ("attach","create"):
    for kind in ("extra","strip"):
        CASES[f"q_title-{kind}-direct-{order}"]="EVENT_READ_DIFFERENCE"
        CASES[f"q_pair-{kind}-direct-{order}"]="PASS"
CASES["q_badread-ui-direct-attach"]="AUTHORITY_CHANGE"
for stage in ("bulk","uiself","filtered","pageself"):
    for mode in ("identical","title"):
        CASES[f"q_{mode}-ui-{stage}-attach"]="PASS"
for mode in ("limit","mixed"):
    CASES[f"q_{mode}-ui-direct-attach"]="PASS"
for mode in ("context","url","type","identity","attachment","rights","revert"):
    for kind in ("ui","page"):
        CASES[f"q_{mode}-{kind}-direct-attach"]="AUTHORITY_CHANGE"
CASES.update({
    "q_striprole-strip-direct-attach":"AUTHORITY_CHANGE","q_session-ui-direct-attach":"LIFECYCLE_CHANGE",
    "q_over-ui-direct-attach":"CHANGE_LIMIT","q_storm-ui-direct-attach":"PASS_LIMIT",
    "q_detach-ui-direct-attach":"LIFECYCLE_CHANGE","q_reattach-ui-direct-attach":"LIFECYCLE_CHANGE",
    "q_second-ui-direct-attach":"LIFECYCLE_CHANGE","q_traffic-ui-direct-attach":"UNEXPECTED_REQUEST",
    "q_unconfirmed-ui-uiself-attach":"EVENT_READ_DIFFERENCE",
    "q_trafficthird-ui-pageself-attach":"UNEXPECTED_REQUEST",
    "q_revert-ui-pageself-attach":"AUTHORITY_CHANGE",
})
# Only the reviewed implementation's security outcomes are reused. A few old
# probes deliver a finite sequence of identical notifications that may now settle.
LEGACY=dict(prior.CASES)
def replay(case):
    calls=[]
    sources=[]
    from protocol import Wire as Pipe
    send=Pipe.send
    def observed_send(w,method,params,session=None):
        if isinstance(w,run.Wire):
            if method in ("Runtime.runIfWaitingForDebugger","Fetch.fulfillRequest"):
                assert w.owner==(w.context,w.target,session) and w.attached[w.target]==(session,"PAGE") and not w.pregrant
            if method=="Page.navigate" and w.role=="BROKER":sources.append(w.source)
        return send(w,method,params,session)
    rpc=Sidecar.rpc
    def count(self,op,*args,**kw):
        if op=="PAUSE":
            assert self in sources
            calls.append(1)
        return rpc(self,op,*args,**kw)
    with patch.object(prior,"HERE",HERE),patch.object(Sidecar,"rpc",count),patch.object(Pipe,"send",observed_send):
        status,r=prior.replay(case)
    assert "private-presentation" not in json.dumps(r)
    return status,r,len(calls)

def check(case):
    status,r,source_pauses=replay(case)
    if case in CASES:assert status==CASES[case],(case,status)
    elif case not in ("epoch_change","wrapped_change","noisy_page"):
        assert (status=="PASS")==(LEGACY[case]=="PASS"),(case,status)
    else:assert status=="PASS",(case,status)
    assert r["unit_collected"] and r["root_removed"]
    if case.startswith("q_"):
        events=r["quarantine_events"]
        if case.endswith("-attach"):
            assert [e[1:3] for e in events[:4]]==[["TAB","CREATE"],["UI","ATTACH"],["UI","CREATE"],["TAB","CREATE"]],case
        if case=="q_identical-ui-direct-attach":assert events[4]==["PROBE","UI","CHANGE","NO_PATH"]
        if status!="PASS":
            assert r["page_capability"]["resumes"]==(2 if case.startswith("q_trafficthird") else 0) and source_pauses==0 and not r["five"]["complete"],case
    if status=="PASS":
        assert r["reconciliation"]["committed"]==r["wrappers"]["retired_contexts"]==r["page_capability"]["resumes"]==3
        assert r["five"]["complete"] and r["five"]["source_closed"] and r["five"]["source_removed"]
        assert source_pauses==r["five"]["reads"]==r["five"]["acks"]==r["five"]["terminals"]==5
        assert r["five"]["platform_font"] and r["five"]["marked"]==r["abort_acks"]==1
    assert not r["live_enabled"] and not r["score_adopted"]
    return {"case":case,"result":status,"acquisition":r["reconciliation"],"source_calls":source_pauses,
            "resumes":r["page_capability"]["resumes"],"cleanup":True}

if __name__=="__main__":
    if len(sys.argv)==2:print(json.dumps(check(sys.argv[1])))
    else:
        failures=[]
        for case in (*CASES,*LEGACY):
            try:check(case)
            except Exception:failures.append(case)
        print(json.dumps(dict(passed=not failures,reconciliation=len(CASES),historical=len(LEGACY),failed=failures)))
        sys.exit(bool(failures))
