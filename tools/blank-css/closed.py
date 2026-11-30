"""Bind blank-page font inspection and one-shot identity to the existing closed entry."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "paired-pause"), str(HERE.parent / "context-retirement"), str(HERE.parent / "terminal-drain")]
import entry as collector
from retire import Probe
from font import Measure

collector.Probe, collector.Measure = Probe, Measure
service = collector.service
service.HERE = HERE
service.DIR = "tools/blank-css/"
service.BRANCH = "diag/blank-css-closed-once-20261130"
service.PARENT = "65324e739594ef9daf0627f3cbef39fb9e379c96"
service.SUBJECT = "diagnostic: initialize font inspection on the owned blank page (20261130)"
service.WF = ".github/workflows/blank-css-closed-once-20261130.yml"

if __name__ == "__main__":
    sys.exit(collector.main())
