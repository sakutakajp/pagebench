"""One-shot closed service. Only the system manager client runs with elevated uid."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "private-root-canary"))
from runtime import ENV, Stop, build
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "owned-page"))
sys.path.insert(1, str(HERE.parent / "component-group"))
sys.path.insert(1, str(HERE.parent / "root-self"))
from boundary import CapabilityWire as Wire
from catalog import catalog

PARENT = "c7fff1a926f1ee28e032d3832104c642216833cc"
BRANCH = "diag/page-capability-closed-once-20261130"
SUBJECT = "diagnostic: verify a single closed page capability (20261130)"
WF = ".github/workflows/page-capability-closed-once-20261130.yml"
DIR = "tools/page-capability/"
UNIT = "pagebench-page-capability-once.service"
EXPECTED_ELF = "08d5a3fba3197010b28113da201bd31a49b4439619dbf558f8040e4015c787bb"
BINARY = "/opt/google/chrome/chrome"
MARK = "/tmp/pb-stock-isolation-canary.sock"
CG = Path("/sys/fs/cgroup/system.slice") / UNIT
FIXED = {"IDENTITY","CAPABILITIES","NAMESPACE","ROOT_VIEW","SOCKET_POLICY","HOST_UNIX",
         "HOST_VIEW","MOUNT_VIEW","PRIVATE_IPC","DESCRIPTORS","PROFILE"}
FIXED |= {"MASK_REFERENCE","MASK_SYS","MASK_INCOMING","MASK_CREDENTIALS","MASK_USER",
          "MASK_HUGEPAGES","MASK_MQUEUE","RUN_SEED","FIX_DEVLOG","FIX_DBUS","FIX_MANAGER",
          "FIX_JOURNAL","FIX_CONTAINER","FIX_DOCKER","FIX_RESOLVER","FIX_SYSNET",
          "WALK_STAT","WALK_SOCKET","WALK_UNREADABLE","WALK_LINK","WALK_LIMIT","WALK_ERROR"}
COMPILE_FAILURES = {"CC_START","CC_TIMEOUT","CC_UNUSED_RESULT","CC_OTHER_WARNING","CC_FAILED"}
STOPS = FIXED | COMPILE_FAILURES | {"VIEW_REJECTED","VIEW_FRAME","ADMISSION","HOST","TOOLS","PACKAGE_DATABASE","PACKAGE_FILE","PACKAGE_DIGEST",
                 "PACKAGE_ASSET","LIBRARY_SOURCE","LIBRARY_SET","LOADER","ROOT_LAYOUT","ROOT_COLLISION",
                 "ROOT_BUILD","FONT_DATABASE","LIBRARY_MISSING","BINARY_PIN","SENTINELS","UNIT_BUSY","UNIT_PROPERTIES","UNIT_OR_BROWSER_EXIT","PIPE_TIMEOUT",
                 "PIPE_LIMIT","CDP_COMMAND","CDP_BINDING","COMMAND_LIMIT","TARGET_COUNT","TARGET_TYPE",
                 "CHROME_SANDBOX","VERSION","FIXTURE_CHECK","TERMINAL","ABORT_ACK","PAUSE_BOUNDARY",
                 "OBSERVATION_GAP","UNEXPECTED_REQUEST","UNEXPECTED_RESPONSE","FINAL_COVERAGE",
                 "UNIT_CLEANUP","ROOT_CLEANUP","UNKNOWN","PASS"}
PROPERTIES = ("DynamicUser=yes","User=pbchromecanary","NoNewPrivileges=yes",
              "CapabilityBoundingSet=","AmbientCapabilities=","PrivateNetwork=yes",
              "PrivateDevices=yes","PrivateIPC=yes","ProtectSystem=strict","ProtectHome=yes",
              "ProtectProc=invisible","ProcSubset=pid","MountAPIVFS=yes","NotifyAccess=none",
              "MountFlags=private","InaccessiblePaths=+/sys -+/dev/hugepages -+/dev/mqueue +/run/systemd/incoming","RestrictAddressFamilies=AF_UNIX","SystemCallArchitectures=native",
              "SystemCallFilter=~io_uring_setup io_uring_enter io_uring_register pidfd_getfd",
              "TemporaryFileSystem=/work:mode=1777,nosuid,nodev /dev/shm:mode=1777,nosuid,nodev /run:mode=0755,nosuid,nodev",
              "ProtectKernelModules=yes","ProtectKernelTunables=yes","ProtectControlGroups=yes",
              "UMask=0077","LimitCORE=0","TasksMax=256","MemoryMax=1536M","RuntimeMaxSec=55",
              "TimeoutStopSec=4","KillMode=control-group","Restart=no","Delegate=no")


STOPS |= {"TARGET_METADATA","TARGET_UNEXPECTED","TARGET_ROOT","TARGET_MUTATION","TARGET_FOREIGN",
          "TARGET_EXTRA","TARGET_NESTED","TARGET_REUSE","TARGET_ORDER","TARGET_ATTACHMENT",
          "TARGET_NOT_PAUSED","TARGET_LIMIT","TARGET_LOST","TARGET_INVENTORY","TARGET_UNPROVEN",
          "TARGET_SELECTION","TARGET_FRAME"}


STOPS |= {"WRAPPER_PROOF", "WORKER_CONTEXT","WORKER_KIND","WORKER_LATE","WORKER_IDENTITY","WORKER_COMMAND",
          "WORKER_NESTED","WORKER_ATTACHMENT","WORKER_WAIT","WORKER_LOST","WORKER_ACTIVITY",
          "WORKER_UNPROVEN","WORKER_CLOSE","WORKER_CLOSE_INCOMPLETE"}

STOPS |= {"MANIFEST_PACK_INVALID","WORKER_INVENTORY","BROKER_SETUP","BROKER_NETWORK","BROKER_FRAME",
          "BROKER_FONT","BROKER_POLICY","BROKER_ACK","BROKER_IO","BROKER_REQUEST","BROKER_INCOMPLETE",
          "BROKER_CLEANUP","BROKER_AFTER_RETIRE"}

def compile_native(source, output, *, include=None, fortified=False):
    flags=["-static","-Wall","-Wextra","-Werror","-O2"]
    if fortified:
        flags.append("-D_FORTIFY_SOURCE=3")
    if include is not None:
        flags.extend(["-I",str(include)])
    try:
        p=subprocess.run(["/usr/bin/cc",*flags,source,"-o",output],env=ENV,
                         stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=20)
    except OSError:
        raise Stop("CC_START") from None
    except subprocess.TimeoutExpired:
        raise Stop("CC_TIMEOUT") from None
    if p.returncode:
        if b"[-Werror=unused-result]" in p.stderr:
            raise Stop("CC_UNUSED_RESULT")
        if b"[-Werror=" in p.stderr:
            raise Stop("CC_OTHER_WARNING")
        raise Stop("CC_FAILED")


def receipt():
    return {"scope":"CLOSED_STOCK_CHROME_ISOLATION","profile":"INITIAL_WEBUI_DISABLED_BACKGROUND_COMPONENTS_DISABLED","phase":"ADMISSION","status":"UNKNOWN",
            "view_findings":{}, "inside_boundary":False,"renderer_sandbox":False,"rendered":False,
            "page_targets":0,"observed_http":0,"cdp_denied":0,"abort_acks":0,
            "paths":{"fixed":0,"redacted":0,"missing":0},"observed_paths":{"fixed":0,"redacted":0},"terminal_verified":False,
            "path_coverage":"UNKNOWN","receiver":"NOT_CONFIGURED","receiver_denials":0,
            "os_attempts":"UNKNOWN","unit_exit":"UNOBSERVED","unit_collected":False,"root_removed":False,"chrome":None,
            "binary":None,"live_enabled":False,"score_adopted":False}


MOUNTS = ("RUN_SEED","SYS","INCOMING","CREDENTIALS","USER","HUGEPAGES","MQUEUE")
ENDPOINTS = ("DEVLOG","DBUS","MANAGER","JOURNAL","CONTAINER","DOCKER","RESOLVER","SYSNET")
TREES = ("RUN_TREE","DEV_TREE","TMP_TREE","VARTMP_TREE","WORK_TREE")
MOUNT_REASONS = ("MISSING","LOOKUP","TYPE","INODE","OWNER_MODE","FLAGS_UNAVAILABLE",
                 "WRITABLE","ID_UNAVAILABLE","TABLE_UNREADABLE","TABLE_INVALID","NO_RECORD",
                 "STACKED","WRONG_ID","OPTIONS","DESCENDANTS","MASK_SOURCE","BACKING")
END_REASONS = ("PRESENT","UNRESOLVED")
TREE_REASONS = ("STAT","SOCKET","UNREADABLE","LINK","LIMIT","READ_ERROR")
DEFERRED = 1 << 24

def record_view_failure(frame, r):
    # Failure frames can never grant the handshake. Never echo bytes from the helper.
    parts=frame.split(b" ")
    names=MOUNTS+ENDPOINTS+TREES
    if len(parts)!=1+len(names) or parts[0]!=b"PBV1":
        raise Stop("VIEW_FRAME")
    result={}
    failed=False
    for name,part in zip(names,parts[1:]):
        if len(part)!=8 or any(c not in b"0123456789abcdef" for c in part):
            raise Stop("VIEW_FRAME")
        bits=int(part,16)
        reasons=MOUNT_REASONS if name in MOUNTS else END_REASONS if name in ENDPOINTS else TREE_REASONS
        if bits==DEFERRED:
            result[name]=["NOT_INSPECTED"]
        elif bits >= 1<<len(reasons):
            raise Stop("VIEW_FRAME")
        elif bits:
            result[name]=[label for i,label in enumerate(reasons) if bits & (1<<i)]
            failed=True
    if not failed: raise Stop("VIEW_FRAME")
    r["view_findings"]=result
    raise Stop("VIEW_REJECTED")

def git(*args):
    return subprocess.check_output(["/usr/bin/git",*args],env=ENV,stderr=subprocess.DEVNULL,
                                   timeout=5).decode().strip()


def admitted(env,e,sha):
    return (env.get("GITHUB_REPOSITORY")=="sakutakajp/pagebench" and env.get("GITHUB_ACTIONS")=="true"
            and env.get("GITHUB_REF")=="refs/heads/"+BRANCH and env.get("GITHUB_RUN_ATTEMPT")=="1"
            and env.get("GITHUB_EVENT_NAME")=="push" and env.get("GITHUB_SHA")==sha and len(sha)==40
            and all(c in "0123456789abcdef" for c in sha) and env.get("PB_HOSTED")=="github-hosted"
            and env.get("RUNNER_OS")=="Linux" and env.get("RUNNER_ARCH")=="X64"
            and e.get("created") is True and e.get("deleted") is False and e.get("forced") is False
            and e.get("before")=="0"*40 and e.get("ref")==env["GITHUB_REF"] and e.get("after")==sha
            and e.get("head_commit",{}).get("id")==sha and e["head_commit"].get("message")==SUBJECT
            and e.get("repository",{}).get("full_name")==env["GITHUB_REPOSITORY"]
            and not any(k in env for k in ("GH_TOKEN","GITHUB_TOKEN")))


def admission():
    event = Path(os.environ["GITHUB_EVENT_PATH"])
    if event.stat().st_size>4_000_000 or not admitted(os.environ,json.loads(event.read_bytes()),git("rev-parse","HEAD")):
        raise Stop("ADMISSION")
    pins=json.loads((HERE/"pins.json").read_bytes())
    names=git("diff","--name-status",PARENT,"HEAD").splitlines()
    if (git("show","-s","--format=%P")!=PARENT or git("show","-s","--format=%s")!=SUBJECT or
        git("status","--porcelain","--untracked-files=all") or
        sorted(names)!=sorted("A\t"+n for n in [*pins,DIR+"pins.json"]) or WF not in pins or
        any((n!=WF and not n.startswith(DIR)) or hashlib.sha256(Path(n).read_bytes()).hexdigest()!=h for n,h in pins.items())):
        raise Stop("ADMISSION")


def host():
    if (Path("/proc/1/comm").read_text().strip()!="systemd" or
        not Path("/run/systemd/system").is_dir() or os.getuid()==0 or
        os.uname().machine!="x86_64" or not Path(BINARY).is_file()):
        raise Stop("HOST")
    if 'VERSION_ID="24.04"' not in Path("/etc/os-release").read_text(): raise Stop("HOST")
    with Path("/etc/passwd").open() as local_accounts:
        if any(row.startswith("pbchromecanary:") for row in local_accounts):
            raise Stop("IDENTITY")
    for name in ("/usr/bin/sudo","/usr/bin/systemd-run","/usr/bin/systemctl"):
        info=Path(name).stat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid or info.st_mode&0o022: raise Stop("TOOLS")


def seed_manager(root):
    # The tmpfs at /run stays private. Only this empty tree is bound at /run/systemd.
    seed = root.parent / "manager-seed"
    seed.mkdir(mode=0o755)
    (seed / "incoming").mkdir(mode=0o755)
    seed.chmod(0o755)
    (seed / "incoming").chmod(0o755)
    return seed.stat()

def boundary_record(root):
    seed = seed_manager(root)
    current = Path("/")
    for part in ("run","systemd","inaccessible","dir"):
        current /= part
        node = current.lstat()
        if not stat.S_ISDIR(node.st_mode) or node.st_uid or node.st_gid or node.st_mode & 0o022:
            raise Stop("MASK_REFERENCE")
    if stat.S_IMODE(node.st_mode) != 0:
        raise Stop("MASK_REFERENCE")
    ns = [os.stat("/proc/self/ns/"+n).st_ino for n in ("net","mnt")]
    return " ".join(map(str, [*ns, node.st_dev, node.st_ino, seed.st_dev, seed.st_ino]))

def unit_args(root):
    return ["/usr/bin/sudo","-n","--","/usr/bin/systemd-run","--system","--quiet","--pipe",
            "--wait","--collect","--service-type=exec","--slice=system.slice","--unit="+UNIT,
            *("--property="+p for p in PROPERTIES),"--property=RootDirectory="+str(root),
            "--property=BindReadOnlyPaths="+str(root.parent / "manager-seed")+":/run/systemd:norbind",
            "/canary","--chrome"]


def manager_proof(root):
    expected={"User":"pbchromecanary","DynamicUser":"yes","NoNewPrivileges":"yes",
              "PrivateNetwork":"yes","PrivateIPC":"yes","PrivateDevices":"yes",
              "ProtectSystem":"strict","ProtectProc":"invisible","ProcSubset":"pid","CapabilityBoundingSet":"","AmbientCapabilities":"",
              "RootDirectory":str(root),"ControlGroup":"/system.slice/"+UNIT,
              "KillMode":"control-group","RestrictAddressFamilies":"AF_UNIX"}
    query=["/usr/bin/systemctl","show","--all",UNIT,"--property="+",".join([*expected,"MainPID"])]
    proc=subprocess.run(query,env=ENV,capture_output=True,timeout=4)
    if proc.returncode or len(proc.stdout)>8192: raise Stop("UNIT_PROPERTIES")
    props=dict(line.split("=",1) for line in proc.stdout.decode("ascii").splitlines())
    pid=props.pop("MainPID","")
    if props!=expected or not pid.isdecimal() or int(pid)<=1 or pid not in (CG/"cgroup.procs").read_text().split():
        raise Stop("UNIT_PROPERTIES")


def absent():
    p=subprocess.run(["/usr/bin/systemctl","show",UNIT,"--property=LoadState","--value"],
                     env=ENV,capture_output=True,timeout=4)
    return p.returncode in (0,4) and p.stdout.strip()==b"not-found" and not CG.exists()


@contextlib.contextmanager
def sentinels():
    with socket.socket(socket.AF_UNIX) as file, socket.socket(socket.AF_UNIX) as abstract:
        file.bind(MARK)
        try:
            abstract.bind("\0pb-stock-isolation-canary")
            for sock in (file,abstract):
                sock.listen(1)
                sock.setblocking(False)
            yield
            for sock in (file,abstract):
                try:
                    conn,_=sock.accept()
                except BlockingIOError:
                    continue
                conn.close()
                raise Stop("HOST_UNIX")
        finally:
            os.unlink(MARK)


def exercise(r):
    host()
    if not absent(): raise Stop("UNIT_BUSY")
    directory=Path(tempfile.mkdtemp(prefix="pb-private-root-",dir="/tmp"))
    root=directory/"tree"
    p=None
    try:
        r["phase"]="ROOT_BUILD"
        helper=directory/"helper"
        compile_native(HERE.parent/"initial-webui"/"inside.c",helper,include=HERE.parent/"checked-view-write")
        try:
            evidence=boundary_record(root)
        except OSError:
            raise Stop("MASK_REFERENCE") from None
        binary=build(root,helper,evidence)
        if binary != EXPECTED_ELF:
            raise Stop("BINARY_PIN")
        r["binary"]=binary
        try:
            known=catalog(root/"opt/google/chrome/resources.pak")
        except (ValueError,OSError,struct.error):
            raise Stop("MANIFEST_PACK_INVALID") from None
        r["phase"]="SYSTEM_SERVICE"
        with sentinels():
            p=subprocess.Popen(unit_args(root),env=ENV,cwd="/",close_fds=True,stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            try:
                w=Wire(p,r,known)
                outcome=w.frame(b"\n",200)
                if outcome.startswith(b"PBV1"):
                    record_view_failure(outcome,r)
                if outcome!=b"PB1 ISOLATED":
                    label=outcome.removeprefix(b"PB1 ").decode("ascii")
                    raise Stop(label if label in FIXED else "UNIT_OR_BROWSER_EXIT")
                manager_proof(root)
                p.stdin.write(b"G")
                p.stdin.flush()
                r["inside_boundary"]=True
                r["phase"]="CHROME"
                w.exercise()
                w.drain()
                if not w.ended(): raise Stop("FINAL_COVERAGE")
                r["path_coverage"]="FIXTURE_SESSION_RECONCILED"
            finally:
                p.stdin.close()
                try:
                    rc=p.wait(timeout=65)
                    r["unit_exit"] = {0:"CLEAN",1:"FAILURE",203:"EXEC",210:"CHROOT",216:"GROUP",
                                      217:"USER",225:"NETWORK",226:"NAMESPACE",
                                      228:"SECCOMP"}.get(rc,"OTHER")
                finally:
                    p.stdout.close()
                for _ in range(20):
                    if absent():
                        r["unit_collected"]=True
                        break
                    time.sleep(.1)
                if not r["unit_collected"] or rc!=0 and r["terminal_verified"]:
                    raise Stop("UNIT_CLEANUP")
    finally:
        # Keep runtime available until manager collection; never delete from under a running service.
        if p is None or r["unit_collected"]:
            try:
                shutil.rmtree(directory)
                r["root_removed"]=not directory.exists()
            except OSError:
                raise Stop("ROOT_CLEANUP")
    if not r["root_removed"] or not r["unit_collected"]: raise Stop("UNIT_CLEANUP")


def main():
    r=receipt()
    try:
        if sys.argv[1:]!=["--closed"]: raise Stop("ADMISSION")
        admission()
        exercise(r)
        r["phase"]="COMPLETE"
        r["status"]="PASS"
    except Stop as e:
        r["status"]=str(e) if str(e) in STOPS else "UNKNOWN"
    except Exception:
        r["status"]="ROOT_BUILD" if r["phase"]=="ROOT_BUILD" else "UNKNOWN"
    print(json.dumps(r,separators=(",",":")),flush=True)
    return int(r["status"]!="PASS")


if __name__=="__main__":
    sys.exit(main())
