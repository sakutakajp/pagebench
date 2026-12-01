"""Read-only projection for the fixed closed service, after measurement authority ends."""
import subprocess
import threading
import time

UNIT = "pagebench-single-page-audit-once.service"
FIELDS = ("LoadState", "ActiveState", "SubState", "Result", "ExecMainCode", "ExecMainStatus")
QUERY = ("/usr/bin/systemctl", "--system", "--no-pager", "show", "--all",
         "--property=" + ",".join(FIELDS), UNIT)
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}
ACTIVE = set("active inactive activating deactivating failed reloading maintenance refreshing".split())
SUB = set("dead running exited failed start start-pre start-post stop stop-sigterm stop-sigkill "
          "stop-post final-sigterm final-sigkill dead-before-auto-restart failed-before-auto-restart".split())
RESULT = set("success resources protocol timeout exit-code signal core-dump watchdog start-limit-hit "
             "oom-kill skipped-condition".split())


def integer(value, maximum):
    if not value.isascii() or not value.isdecimal() or len(value) > 3:
        return None
    number = int(value)
    return number if str(number) == value and number <= maximum else None


def project(rc, body):
    if len(body) > 1024:
        return {"read": "MALFORMED"}
    fields = {}
    for line in body.splitlines():
        name, sep, value = line.partition(b"=")
        if not sep or not line.isascii():
            return {"read": "MALFORMED"}
        key = name.decode("ascii")
        if key not in FIELDS or key in fields:
            return {"read": "MALFORMED"}
        fields[key] = value.decode("ascii")
    if rc in (0, 4) and fields.get("LoadState") == "not-found":
        return {"read": "NOT_FOUND"}
    if rc != 0:
        return {"read": "QUERY_FAILED"}
    if set(fields) != set(FIELDS):
        return {"read": "MALFORMED"}
    if fields["LoadState"] != "loaded":
        return {"read": "OTHER_LOAD_STATE"}
    active, sub, result = (fields[k] for k in FIELDS[1:4])
    code = {"0": "NOT_REPORTED", "1": "EXITED", "2": "KILLED", "3": "DUMPED"}.get(
        fields["ExecMainCode"], "UNKNOWN")
    number = None
    if code == "EXITED":
        number = integer(fields["ExecMainStatus"], 255)
    elif code in ("KILLED", "DUMPED"):
        number = integer(fields["ExecMainStatus"], 64) or None
    return {"read": "LOADED", "active": active if active in ACTIVE else "OTHER",
            "sub": sub if sub in SUB else "OTHER", "result": result if result in RESULT else "OTHER",
            "mainCode": code, "mainStatus": number}


def read_unit():
    try:
        proc = subprocess.run(QUERY, env=ENV, cwd="/", stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=0.5)
    except subprocess.TimeoutExpired:
        return {"read": "QUERY_TIMEOUT"}
    except OSError:
        return {"read": "QUERY_UNAVAILABLE"}
    return project(proc.returncode, proc.stdout)


def observed_failure(row):
    if row["read"] != "LOADED":
        return False
    return (row["active"] == "failed" or row["result"] in RESULT - {"success"}
            or row["mainCode"] in ("KILLED", "DUMPED")
            or (row["mainCode"] == "EXITED" and row["mainStatus"] not in (None, 0)))


class Observation:
    def __init__(self):
        self.stop = threading.Event()
        self.thread = None
        self.client_args = None
        self.report = dict(started=False, sampling="NOT_STARTED", samples=0, lastLoaded=None, firstMainExit=None,
                           firstServiceFailure=None, seenNotFound=False, lastRead="UNOBSERVED",
                           afterGate="UNOBSERVED", clientWait="UNOBSERVED")

    def record(self, sample):
        r = self.report
        r["samples"] += 1
        r["lastRead"] = sample["read"]
        if sample["read"] == "NOT_FOUND":
            r["seenNotFound"] = True
        elif sample["read"] == "LOADED":
            r["lastLoaded"] = sample
            if r["firstMainExit"] is None and sample["mainCode"] in ("EXITED", "KILLED", "DUMPED"):
                r["firstMainExit"] = sample
            if r["firstServiceFailure"] is None and observed_failure(sample):
                r["firstServiceFailure"] = sample

    def sample_until_done(self):
        deadline = time.monotonic() + 8
        for _ in range(64):
            if self.stop.is_set():
                self.report["sampling"] = "STOPPED"
                return
            if time.monotonic() >= deadline:
                self.report["sampling"] = "TIME_BOUND"
                return
            sample = read_unit()
            self.record(sample)
            if sample["read"] == "NOT_FOUND":
                self.report["sampling"] = "NOT_FOUND"
                return
            if self.stop.wait(.075):
                self.report["sampling"] = "STOPPED"
                return
        self.report["sampling"] = "COUNT_BOUND"

    def start(self):
        self.thread = threading.Thread(target=self.sample_until_done)
        try:
            self.thread.start()
        except RuntimeError:
            self.report["sampling"] = "START_FAILED"
            return
        self.report["started"] = True

    def finish(self, row, manager_timeout):
        if self.thread is not None and self.report["started"]:
            self.stop.set()
            self.thread.join()
            if self.report["seenNotFound"]:
                self.report["afterGate"] = "ALREADY_NOT_FOUND"
            else:
                final = read_unit()
                self.report["afterGate"] = final["read"]
                self.record(final)
        rc = row.get("managerWaitStatus")
        if manager_timeout:
            self.report["clientWait"] = "PYTHON_WAIT_TIMEOUT"
        elif type(rc) is int:
            self.report["clientWait"] = ("EXIT_ZERO" if rc == 0 else
                                         "CLIENT_SIGNAL" if rc < 0 else "EXIT_NONZERO")
        return self.report
