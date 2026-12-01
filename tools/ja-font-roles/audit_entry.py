"""Invoke only the pinned offline Lighthouse scorer; never pass controller or job credentials."""
import json
import shutil
import subprocess
from pathlib import Path
from authority import require
from runtime import Stop
from terminal import AUDIT_LABELS

def auditor(mode, data=None, raw=False):
    node=shutil.which("node")
    require(node is not None, "AUDITOR")
    payload=json.dumps(data,separators=(",",":")).encode() if data is not None else None
    require(payload is None or len(payload)<=40*1024*1024, "TRACE_LIMIT")
    p=subprocess.run([node,str(Path(__file__).with_name("audit.mjs")),mode],input=payload,
                     stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=45,close_fds=True,
                     cwd="/",env={"PATH":"/usr/bin:/bin","LANG":"C"})
    require(0<len(p.stdout)<8192,"AUDITOR")
    answer=json.loads(p.stdout)
    if p.returncode!=0:
        label=answer.get("status")
        raise Stop(label if label in AUDIT_LABELS or label in ("FONT_ROLE","PROCESS_BARRIER","AUDIT_INPUT","TRACE_BIND","LH_TRACE","LH_FRAME","NETWORK_UA","LH_ENGINE","LH_REPORT","LH_METRIC") else "AUDITOR")
    return p.stdout if raw and mode=="--encode" else answer
