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

CASES={"single":"PASS","settled_single":"PASS","double":"PASS","known_shell":"PASS","known_search":"PASS",
    "blank_ui":"UI_IDENTITY_UNPROVEN","other_internal":"UI_IDENTITY_UNPROVEN","empty_title":"UI_IDENTITY_UNPROVEN",
    "query":"UI_IDENTITY_UNPROVEN","generic_scheme":"UI_IDENTITY_UNPROVEN","toolbar_ui_first":"OVERRIDE_TOOLBAR_OBSERVED","toolbar_seen":"OVERRIDE_TOOLBAR_OBSERVED","ui_missing":"UI_BULK_MISSING","ui_self_identity":"UI_SELF_DIFFERENCE",
    "ui_traffic":"OBSERVATION_GAP","broker_path":"BROKER_NETWORK","broker_frame":"BROKER_REQUEST","broker_marker":"BROKER_POLICY",
    "broker_ack":"BROKER_ACK","bulk_bool":"DIRECT_BULK_DIFFERENCE","early_destroy":"WRAPPER_LOST",
    "late_wrapper":"LATE_WRAPPER","ui_pause_lost":"UI_IDENTITY_CHANGED","ui_title_change":"UI_IDENTITY_CHANGED",
    "direct_alias":"DIRECT_ID","unstable":"DIRECT_METADATA_CHANGED","epoch_change":"INVENTORY_LIFECYCLE",
    "same_page":"PASS","title_settles":"PASS","noisy_page":"PAGE_CHANGE_DID_NOT_SETTLE",
    "false_title":"PAGE_AUTHORITY_OR_METADATA_CHANGED","attachment_flip":"PAGE_AUTHORITY_OR_METADATA_CHANGED",
    "authority_flip":"METADATA_VALUES","context_flip":"METADATA_VALUES","url_flip":"PAGE_AUTHORITY_OR_METADATA_CHANGED",
    "ui_plus_page_change":"UI_IDENTITY_UNPROVEN","split_doc":"UI_IDENTITY_UNPROVEN",
    "bulk_loss_plus_change":"NORMAL_BULK_CARDINALITY","wrapped_change":"INVENTORY_LIFECYCLE",
    "post_sample_mutation":"UI_IDENTITY_UNPROVEN","changed_and_lost_page":"TARGET_INVENTORY",
    "unconfirmed_title":"PAGE_EVENT_READBACK_DIFFERENCE","wrong_session_event":"UNBOUND_SESSION_EVENT",
    "extra_strip":"EXTRA_UI_MIRROR","different_title":"EXTRA_UI_MIRROR","bulk_drift":"DIRECT_BULK_DIFFERENCE",
    "wrapper_attached":"ATTACHED_WRAPPER","tab_session":"ATTACHED_WRAPPER","ui_active":"TARGET_NOT_PAUSED","third":"WRAPPER_CAPACITY_OR_REUSE",
    "foreign_context":"METADATA_VALUES","opener":"METADATA_FIELDS","two_pages":"TARGET_EXTRA",
    "active_worker":"WORKER_INVENTORY","late_worker":"WORKER_INVENTORY","return_tab":"CREATE_PAGE_ID",
    "missing_destroy":"RETIREMENT_EVENTS","other_error":"RETIREMENT_LOOKUP","still_registered":"RETIREMENT_LOOKUP",
    "extra_in_bulk":"NORMAL_BULK_CARDINALITY","missing_normal":"NORMAL_BULK_CARDINALITY",
    "duplicate_row":"BULK_DUPLICATE","strip_wrong_type":"NORMAL_PAGE_MIRROR","strip_absent":"NORMAL_PAGE_MIRROR"}


CASES.update({
    "slot63":"PASS", "late_ui":"UI_OUTSIDE_CREATION", "session_reuse":"TARGET_ATTACHMENT", "slot64":"PASS", "delayed_ui":"PASS", "ui_never_paused":"UI_PAUSE_BINDING",
    "other_internal":"PASS", "empty_title":"PASS", "ui_plus_page_change":"PASS", "query":"PASS",
    "split_doc":"PASS","toolbar_seen":"PASS", "blank_ui":"UI_LOCATION_CONFLICT",
    "generic_scheme":"UI_LOCATION_CONFLICT","toolbar_ui_first":"UI_IDENTITY_CHANGED",
    "post_sample_mutation":"UI_IDENTITY_CHANGED","page_self_foreign":"PAGE_SELF_DIFFERENCE",
    "page_self_reply_session":"CDP_COMMAND","blank_loader_missing":"BLANK_FRAME_LOADER",
    "blank_loader_changed":"BLANK_FRAME_LOADER","foreign_broker_pause":"BROKER_REQUEST",
})

def replay(case):
    children=[]
    source_counts=[]
    from dispatcher import Sidecar
    close_sidecar=Sidecar.close
    def count_foreign_reads(sidecar,orderly):
        try:
            if case=="foreign_broker_pause":
                source_counts.append(sidecar.rpc("SUMMARY")["reads"])
        finally:
            return_value=close_sidecar(sidecar,orderly)
        return return_value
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
        stack.enter_context(patch.object(Sidecar,"close",count_foreign_reads))
        r=run.receipt()
        try:run.exercise(r);status="PASS"
        except Stop as e:status=r["wrappers"]["fault"] if str(e)=="WRAPPER_PROOF" else str(e)
    assert r["root_removed"] and r["unit_collected"] and len(children)==1 and children[0].returncode==0
    assert not r["live_enabled"] and not r["score_adopted"]
    assert all(s not in json.dumps(r) for s in ("private-value","Synthetic UI","chrome://","ctx1","private-session","private.invalid"))
    if case=="foreign_broker_pause":assert source_counts==[0],source_counts
    return status,r

def check(case):
    status,r=replay(case)
    assert status==CASES[case],(case,status,r.get("wrappers"))
    if case in ("settled_single","same_page","title_settles","slot63"):
        assert r["wrappers"]["fresh_reads"]==3 and r["wrappers"]["page_updates"]==3
    if case=="changed_and_lost_page":assert r["root_inventory"]["fault"]=="NONROOT_DIFFERENCE"
    if case=="foreign_broker_pause":
        assert ["BROKER","UI","PAUSE","FIXED"] in r["quarantine_events"]
    if case=="ui_traffic":
        assert ["PROBE","UI","ISSUE","REDACTED"] in r["quarantine_events"]
    if status=="PASS":
        for role in ("PROBE","FIXTURE","BROKER"):
            events=[(group,op) for stage,group,op,_ in r["quarantine_events"] if stage==role]
            if case not in ("single","settled_single"):
                for op in ("CREATE","ATTACH","DETACH","DESTROY"):assert events.count(("UI",op))==1
            assert events.count(("TAB","CREATE"))==events.count(("TAB","DESTROY"))
        assert r["root_inventory"]["contexts_created"]==r["wrappers"]["retired_contexts"]==3
        assert r["wrappers"]["absence_reads"]==(6 if case in ("single","settled_single") else 12)
        assert r["page_capability"]["resumes"]==r["page_capability"]["blank_frame_pairs"]==r["page_capability"]["page_self_checks"]==3
        assert r["page_capability"]["quarantined_contexts"]==(0 if case in ("single","settled_single") else 3)
        assert r["renderer_sandbox"] and r["rendered"] and r["abort_acks"]==1
        assert r["five"]["complete"] and r["five"]["source_removed"] and r["five"]["source_closed"]
        assert [r["five"][k] for k in ("reads","acks","terminals","marked")]==[5,5,5,1]
    else:
        assert not r["five"]["complete"]
        if case=="foreign_broker_pause":
            assert r["five"]["refused"]==1 and r["five"]["denied"]["fixed"]==1 and r["five"]["source_removed"]
        if case.startswith("broker_"):
            assert r["wrappers"]["retired_contexts"]==2 and r["five"]["source_removed"]
        if case in ("direct_alias","ui_missing","empty_title","generic_scheme","query","blank_ui","ui_self_identity","different_title"):
            assert not r["target_lifecycle"]["probe_bound"] and r["five"]["pauses"]==0
    return {"case":case,"result":status,"wrappers":r["wrappers"],"reads":r["five"].get("reads",0),
            "acks":r["five"].get("acks",0),"terminals":r["five"].get("terminals",0),
            "marker":r["five"].get("marked",0),"image_abort":r["abort_acks"],"cleanup":True}


def command_controls():
    for destination in (None,"wrapper","paused-ui","worker","unbound"):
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


def provisional_command_controls():
    for op in ("Runtime.runIfWaitingForDebugger","Fetch.continueRequest","Fetch.fulfillRequest",
               "Page.navigate","Runtime.evaluate","Target.createTarget","Network.enable","Fetch.enable"):
        wire=run.Wire(None,run.receipt(),{})
        wire.settling=True
        wire.session="synthetic-page"
        try:wire.send(op,{},wire.session)
        except Stop as e:
            assert str(e)=="WRAPPER_PROOF"
        else:raise AssertionError("command during inventory")
        assert wire.seq==0 and wire.source is None

if __name__=="__main__":
    if len(sys.argv)==2:
        print(json.dumps(check(sys.argv[1])))
    else:
        failed=[]
        for case in CASES:
            try:check(case)
            except Exception:failed.append(case)
        try:command_controls();provisional_command_controls()
        except Exception:failed.append("commands")
        print(json.dumps({"passed":not failed,"wrapper_controls":len(CASES),"prohibited_commands":43,"failed":failed}))
        sys.exit(bool(failed))
