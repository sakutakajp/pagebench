"""Real controller and private five-resource IO, with synthetic browser messages."""
from contextlib import ExitStack, nullcontext
import json
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import run
from runtime import Stop

CASES={"single":"PASS","double":"PASS","known_shell":"PASS","known_search":"PASS",
    "blank_ui":"UI_IDENTITY_UNPROVEN","other_internal":"UI_IDENTITY_UNPROVEN","empty_title":"UI_IDENTITY_UNPROVEN",
    "query":"UI_IDENTITY_UNPROVEN","generic_scheme":"UI_IDENTITY_UNPROVEN","ui_missing":"INITIAL_TOOLBAR_UI_BULK_MISSING","ui_self_identity":"UI_SELF_DIFFERENCE",
    "ui_traffic":"OBSERVATION_GAP","broker_path":"BROKER_NETWORK","broker_frame":"BROKER_REQUEST","broker_marker":"BROKER_POLICY",
    "broker_ack":"BROKER_ACK","bulk_bool":"DIRECT_BULK_DIFFERENCE","early_destroy":"WRAPPER_LOST",
    "late_wrapper":"LATE_WRAPPER","ui_pause_lost":"UI_IDENTITY_CHANGED","ui_title_change":"UI_IDENTITY_CHANGED",
    "direct_alias":"DIRECT_ID","unstable":"UNSTABLE_READ","epoch_change":"UNSTABLE_READ",
    "extra_strip":"EXTRA_UI_MIRROR","different_title":"EXTRA_UI_MIRROR","bulk_drift":"DIRECT_BULK_DIFFERENCE",
    "wrapper_attached":"ATTACHED_WRAPPER","tab_session":"ATTACHED_WRAPPER","ui_active":"TARGET_NOT_PAUSED","third":"WRAPPER_CAPACITY_OR_REUSE",
    "foreign_context":"METADATA_VALUES","opener":"METADATA_FIELDS","two_pages":"TARGET_EXTRA",
    "active_worker":"WORKER_INVENTORY","late_worker":"WORKER_INVENTORY","return_tab":"CREATE_PAGE_ID",
    "missing_destroy":"RETIREMENT_EVENTS","other_error":"RETIREMENT_LOOKUP","still_registered":"RETIREMENT_LOOKUP",
    "extra_in_bulk":"NORMAL_BULK_CARDINALITY","missing_normal":"NORMAL_BULK_CARDINALITY",
    "duplicate_row":"BULK_DUPLICATE","strip_wrong_type":"NORMAL_PAGE_MIRROR","strip_absent":"NORMAL_PAGE_MIRROR"}


def check(case):
    children=[]
    original=subprocess.Popen
    def launch(args,**kwargs):
        p=original(args,**kwargs)
        if "service" in args:children.append(p)
        return p
    def build(root,*_):
        folder=root/"opt/google/chrome";folder.mkdir(parents=True)
        shutil.copyfile(HERE.parent/"component-group"/"manifest-controls.pak",folder/"resources.pak")
        return "08d5a3fba3197010b28113da201bd31a49b4439619dbf558f8040e4015c787bb"
    with ExitStack() as stack:
        for name,value in {"host":lambda:None,"absent":lambda:not children or children[0].poll() is not None,
            "compile_native":lambda *a,**kwargs:None,"boundary_record":lambda root:"synthetic","build":build,
            "manager_proof":lambda root:None,"sentinels":nullcontext,
            "unit_args":lambda root:[sys.executable,"-I","-B",str(HERE/"peer.py"),"service",case]}.items():
            stack.enter_context(patch.object(run,name,value))
        stack.enter_context(patch.object(subprocess,"Popen",launch))
        r=run.receipt()
        try:run.exercise(r);status="PASS"
        except Stop as e:status=r["wrappers"]["fault"] if str(e)=="WRAPPER_PROOF" else str(e)
    assert status==CASES[case],(case,status,r.get("wrappers"))
    assert r["root_removed"] and r["unit_collected"] and len(children)==1 and children[0].returncode==0
    assert not r["live_enabled"] and not r["score_adopted"]
    assert all(s not in json.dumps(r) for s in ("private-value","Synthetic UI","chrome://","ctx1","private-session","private.invalid"))
    if status=="PASS":
        assert r["root_inventory"]["contexts_created"]==r["wrappers"]["retired_contexts"]==3
        assert r["wrappers"]["absence_reads"]==(6 if case=="single" else 12)
        assert r["renderer_sandbox"] and r["rendered"] and r["abort_acks"]==1
        assert r["five"]["complete"] and r["five"]["source_removed"] and r["five"]["source_closed"]
        assert [r["five"][k] for k in ("reads","acks","terminals","marked")]==[5,5,5,1]
    else:
        assert not r["five"]["complete"]
        if case.startswith("broker_"):
            assert r["wrappers"]["retired_contexts"]==2 and r["five"]["source_removed"]
        if case in ("direct_alias","ui_missing","empty_title","generic_scheme","query","blank_ui","ui_self_identity","different_title"):
            assert not r["target_lifecycle"]["probe_bound"] and r["five"]["pauses"]==0
    return {"case":case,"result":status,"wrappers":r["wrappers"],"reads":r["five"].get("reads",0),
            "acks":r["five"].get("acks",0),"terminals":r["five"].get("terminals",0),
            "marker":r["five"].get("marked",0),"image_abort":r["abort_acks"],"cleanup":True}


def command_controls():
    for destination in ("wrapper","paused-ui","worker","unbound"):
        for op in ("Runtime.runIfWaitingForDebugger","Runtime.evaluate","Page.navigate","Fetch.fulfillRequest",
                   "Fetch.continueRequest","Target.attachToTarget","Target.autoAttachRelated"):
            w=run.Wire(None,run.receipt(),{})
            w.tabs.add("wrapper")
            w.seen_ui_sessions.add("paused-ui")
            w.workers["worker"]="worker-target"
            try:w.send(op,{},destination)
            except Stop:pass
            else:raise AssertionError("unguarded command")
            assert w.seq==0 and w.source is None


if __name__=="__main__":
    if len(sys.argv)==2:
        print(json.dumps(check(sys.argv[1])))
    else:
        failed=[]
        for case in CASES:
            try:check(case)
            except Exception:failed.append(case)
        try:command_controls()
        except Exception:failed.append("commands")
        print(json.dumps({"passed":not failed,"wrapper_controls":len(CASES),"prohibited_commands":28,"failed":failed}))
        sys.exit(bool(failed))
