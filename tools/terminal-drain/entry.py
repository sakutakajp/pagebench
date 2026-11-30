"""Closed diagnosis. The second fresh system service starts only after full probe teardown."""
from pathlib import Path
import json
import math
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/"page-capability"),str(HERE), str(HERE.parent/"single-page-audit")]
import run as service
from shutdown import Probe, Measure
from single import auditor
from authority import require
from runtime import Stop

service.HERE=HERE
service.DIR="tools/terminal-drain/"
service.BRANCH="diag/terminal-drain-closed-once-20261130"
service.PARENT="31d48b0f9fefc191a4f764e0afc00a4c4e9dae0d"
service.SUBJECT="diagnostic: verify terminal drain for the isolated fixture (20261130)"
service.WF=".github/workflows/terminal-drain-closed-once-20261130.yml"
service.UNIT="pagebench-single-page-audit-once.service"
service.CG=service.CG.with_name(service.UNIT)
LABELS=set("CLOSE_STATE CLOSE_UNSETTLED CLOSE_EVENT IDENTITY ROOT ACTIVE_TARGET CONTEXT TARGET_RIGHTS TAB_ATTACHED PAGE UI_CLASS TARGET_DRIFT TARGET_EVENTS TARGET_LATE EXTRA_TARGET TARGET_DUPLICATE UNPAUSED ATTACH_DRIFT EARLY_DETACH FOREIGN EARLY_DESTROY INVENTORY DIRECT SESSION_SELF COMMAND_OWNER FULFILL_ACK FOREIGN_EVENT NETWORK_OWNER PROBE_NETWORK PREGRANT LOG_LIMIT NETWORK_BIND PAUSE_BIND NETWORK_POLICY EVALUATION FRAME NAVIGATION MOBILE_PROFILE TRACE_LIMIT TRACE_STREAM RENDER FONT COMPLETION ROLE AUDITOR PROCESS_BARRIER REPORT_BOUNDARY TRACE_BIND PAGE_LOCATION AUDIT_INPUT LH_TRACE LH_FRAME NETWORK_UA LH_ENGINE LH_REPORT LH_METRIC".split())|service.STOPS

def collect(result):
    data={}
    for name,wire in (("probe",Probe),("measurement",Measure)):
        row=result[name]=service.receipt()
        def instance(*args):
            data["wire"]=wire(*args)
            return data["wire"]
        service.Wire=instance
        service.exercise(row)
        require(row["unit_collected"] and row["root_removed"] and row["unit_exit"]=="CLEAN"
                and row["clean_protocol"] and row["inside_boundary"] and row["page_bound"],"PROCESS_BARRIER")
        if name=="probe":
            require(row["renderer_sandbox"] and not row["reads"],"PROCESS_BARRIER")
            data.clear()
        else:
            require(row["binary"]==result["probe"]["binary"] and row["source_closed"] and
                    row["trace_closed"] and row["custom_font"] and row["reads"]==5 and row["marked"]==1,
                    "REPORT_BOUNDARY")
    result["phase"]="OFFLINE_AUDIT"
    report=auditor("--audit",data.pop("wire").artifacts)
    require(valid_report(report),"REPORT_BOUNDARY")
    result["fixture"]=report

def valid_report(r):
    keys={"version","fixtureScore","metrics","transferBytes","profile","rttMs","throughputKbps",
          "cpuSlowdownMultiplier","traceFrameMatched"}
    metric_ids={"first-contentful-paint","largest-contentful-paint","speed-index","total-blocking-time",
                "cumulative-layout-shift"}
    resource_ids={"DOCUMENT","STYLE","SCRIPT","FONT","PREFETCH"}
    def number(x):return type(x) in (int,float) and math.isfinite(x) and 0<=x<=1e6
    return (isinstance(r,dict) and set(r)==keys and r["version"]=="13.6.0" and
            r["profile"]=="CLOSED_BROKER_MOBILE_SIMULATED" and r["traceFrameMatched"] is True and
            [r["rttMs"],r["throughputKbps"],r["cpuSlowdownMultiplier"]]==[300,800,6] and
            number(r["fixtureScore"]) and r["fixtureScore"]<=1 and isinstance(r["metrics"],dict) and
            set(r["metrics"])==metric_ids and all(number(v) for v in r["metrics"].values()) and
            isinstance(r["transferBytes"],dict) and set(r["transferBytes"])==resource_ids and
            all(type(v) is int and 0<=v<=2**20 for v in r["transferBytes"].values()))

def main():
    result={"scope":"CLOSED_ISOLATED_SINGLE_PAGE","status":"UNKNOWN","phase":"ADMISSION",
            "probe":None,"measurement":None,"fixture":None,"scoreAdopted":False,"liveEnabled":False,"osAttempts":"UNKNOWN"}
    try:
        require(sys.argv[1:]==["--closed"],"ADMISSION")
        service.admission()
        result["phase"]="ISOLATED_BROWSER"
        collect(result)
        result.update(phase="COMPLETE",status="PASS")
    except Stop as e:result["status"]=str(e) if str(e) in LABELS else "UNKNOWN"
    except (KeyError,IndexError,ValueError,OSError,TypeError,TimeoutError):pass
    except Exception:pass
    # Expose only the fields with defined single-process semantics. Counters for
    # completed source reads are unknown on early failure after a source starts.
    fields=("inside_boundary","binary","chrome","role","stage","page_bound","renderer_sandbox",
            "rendered","custom_font","trace_closed","trace_bytes","pauses","cdp_denied","paths",
            "shutdown","clean_protocol","source_closed","source_removed","unit_exit","unit_collected","root_removed")
    for name in ("probe","measurement"):
        row=result[name]
        if row is None:continue
        result[name]={k:row[k] for k in fields if k in row}
        if name=="measurement" and row.get("custom_font") and row.get("finished")==5:
            result[name]["network"]={k:row[k] for k in ("reads","finished","acks","terminals","marked","peak",
                                                    "source_rpc_us","fulfill_ack_us","delivered_body_bytes")}
    print(json.dumps(result,separators=(",",":")),flush=True)
    return int(result["status"]!="PASS")

if __name__=="__main__":sys.exit(main())
