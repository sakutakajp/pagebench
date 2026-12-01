"""Offline fixed-property/transition tests. No call to the host service manager."""
from pathlib import Path
import json
import os
import signal
import subprocess
import sys
import threading
from unittest.mock import patch
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import launch
import closed_unit as gate
import unit_observer as observer
from runtime import Stop


def body(active="inactive", sub="dead", result="success", code="1", status="0"):
    return ("LoadState=loaded\nActiveState=" + active + "\nSubState=" + sub +
            "\nResult=" + result + "\nExecMainCode=" + code + "\nExecMainStatus=" + status + "\n").encode()


def controls():
    gone = {"read": "NOT_FOUND"}
    success = observer.project(0, body())
    assert success == dict(read="LOADED", active="inactive", sub="dead", result="success",
                           mainCode="EXITED", mainStatus=0)
    running = observer.project(0, body("active", "running", code="0"))
    assert running["mainStatus"] is None and not observer.observed_failure(running)
    failure = observer.project(0, body("failed", "failed", "exit-code", "1", "1"))
    for code, result, status, want in [("1","exit-code","203","EXITED"),("2","signal","15","KILLED"),
                                       ("3","core-dump","11","DUMPED"),("0","timeout","0","NOT_REPORTED")]:
        v = observer.project(0, body("failed","failed",result,code,status))
        assert v["mainCode"] == want and observer.observed_failure(v)
        assert v["mainStatus"] == (None if code == "0" else int(status))
    for rc in (0, 4):
        assert observer.project(rc, body().replace(b"=loaded",b"=not-found")) == gone
    for raw in (body()+b"Result=private\n", b"LoadState=loaded\n",
                body()+b"Other=private\n", b"X"*1025, b"\xff"):
        assert observer.project(0, raw) == {"read":"MALFORMED"}
    assert observer.project(1, body()) == {"read":"QUERY_FAILED"}
    unexpected = observer.project(0,body("private","private","private","private","private"))
    assert "private" not in json.dumps(unexpected) and unexpected["mainStatus"] is None
    assert observer.project(0,body(status="1000"))["mainStatus"] is None
    # Only the seven fixed argv strings in QUERY (no host-provided value), no sudo,
    # no journal, stdin or inherited environment.
    with patch.object(observer.subprocess,"run",return_value=SimpleNamespace(returncode=0,stdout=body())) as read:
        assert observer.read_unit() == success
        args, kw = read.call_args
        assert args == (("/usr/bin/systemctl","--system","--no-pager","show","--all",
                         "--property=LoadState,ActiveState,SubState,Result,ExecMainCode,ExecMainStatus",
                         launch.producer.service.UNIT),)
        assert kw["stderr"] is subprocess.DEVNULL and kw["stdin"] is subprocess.DEVNULL
        assert kw["env"] == {"PATH":"/usr/bin:/bin","LC_ALL":"C"}
    for error, verdict in [(OSError("private"),"QUERY_UNAVAILABLE"),
                           (subprocess.TimeoutExpired("private", .5),"QUERY_TIMEOUT")]:
        with patch.object(observer.subprocess,"run",side_effect=error):
            assert observer.read_unit() == {"read":verdict}
    # Real CPython child waits and real sampling thread, modeled manager only.
    checks = []
    for rc, samples, want in [(0,[running,success],"PASS"),
                              (1,[running,failure],"BURST_PROOF"),
                              (1,[gone],"BURST_PROOF"),
                              (1,[success],"BURST_PROOF"),
                              (-15,[gone],"BURST_PROOF"),
                              (0,[failure],"PROCESS_BARRIER")]:
        row = {}
        seen = threading.Event()
        def query():
            sample = samples.pop(0) if len(samples)>1 else samples[0]
            seen.set()
            return sample
        def prior(service, binary, r, *args):
            obs = r["_unitObserver"]
            obs.start()
            assert seen.wait(2)
            code = "import os,signal;os.kill(os.getpid(),signal.SIGTERM)" if rc<0 else f"raise SystemExit({rc})"
            p = subprocess.Popen([sys.executable,"-I","-c",code])
            r["managerWaitStatus"] = p.wait(timeout=3)
            assert r["managerWaitStatus"] == rc
            if rc: raise Stop("BURST_PROOF")
            return {"original":True}
        with patch.object(gate,"native_gate",prior),patch.object(observer,"read_unit",query):
            try:
                assert gate.closed_gate(launch.producer.service,"test",row,"OTHER_FETCH",gate.ObservedPercent)=={"original":True}
                label="PASS"
            except Stop as err:
                label=str(err)
        assert label==want and "_unitObserver" not in row
        report=row["unitObservation"]
        assert report["clientWait"]==("CLIENT_SIGNAL" if rc<0 else "EXIT_NONZERO" if rc else "EXIT_ZERO")
        assert report["firstServiceFailure"] == (failure if failure in samples else None)
        if gone in samples:
            assert report["seenNotFound"] and report["firstMainExit"] is None
        checks.append([rc,label,report["lastRead"]])
    for matching in (True, False):
        row={}
        cmd=["private-manager"]
        def expired(*args):
            row["_unitObserver"].client_args=cmd
            raise subprocess.TimeoutExpired(cmd if matching else cmd.copy(),65)
        with patch.object(gate,"native_gate",expired):
            try:gate.closed_gate(launch.producer.service,"test",row,"OTHER_FETCH",gate.ObservedPercent)
            except subprocess.TimeoutExpired:pass
            else:raise AssertionError("timeout was consumed")
        assert row["unitObservation"]["clientWait"]==("PYTHON_WAIT_TIMEOUT" if matching else "UNOBSERVED")
        assert "private-manager" not in json.dumps(row)
    return checks


if __name__ == "__main__":
    print(json.dumps(dict(passed=True,mode="OFFLINE_REAL_CHILD_MODELED_MANAGER",waitCases=controls())))
