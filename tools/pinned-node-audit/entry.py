"""Select the new one-use admission identity for the unchanged closed collector."""
from pathlib import Path
from runpy import run_path

here = Path(__file__).resolve().parent
collector = run_path(str(here.parent / "single-page-audit" / "entry.py"))
service = collector["service"]
service.HERE = here
service.DIR = "tools/pinned-node-audit/"
service.BRANCH = "diag/pinned-node-audit-closed-once-20261130"
service.PARENT = "883b5c5fb08a072f54a9cf04648a3f6f8e6e9b21"
service.SUBJECT = "diagnostic: provision pinned Node for the isolated fixture (20261130)"
service.WF = ".github/workflows/pinned-node-audit-closed-once-20261130.yml"

if __name__ == "__main__":
    raise SystemExit(collector["main"]())
