"""Select the pinned predecessor's closed service with this branch's controller."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"page-capability"))
import run as runtime
sys.path.insert(0,str(HERE))
from reconcile import ReconciledWire

runtime.HERE=HERE
runtime.DIR="tools/pregrant-readback/"
runtime.BRANCH="diag/pregrant-readback-closed-once-20261130"
runtime.PARENT="983bfe1d28f3299b0e708b045e73bd50b2088a2d"
runtime.SUBJECT="diagnostic: reconcile closed pregrant observations (20261130)"
runtime.WF=".github/workflows/pregrant-readback-closed-once-20261130.yml"
runtime.UNIT="pagebench-pregrant-readback-once.service"
runtime.CG=runtime.CG.with_name(runtime.UNIT)
runtime.Wire=ReconciledWire

if __name__=="__main__":
    sys.exit(runtime.main())
