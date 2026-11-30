"""Bind the measurement correlation and one-shot identity to the existing closed entry."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "context-retirement"), str(HERE.parent / "terminal-drain")]
import entry as collector
from retire import Probe
from pairing import Measure

collector.Probe, collector.Measure = Probe, Measure
service = collector.service
service.HERE = HERE
service.DIR = "tools/paired-pause/"
service.BRANCH = "diag/paired-pause-closed-once-20261130"
service.PARENT = "b3235dda7b3e1a221ed02c97303ee80d076a4bf2"
service.SUBJECT = "diagnostic: pair exact closed pause and issue events (20261130)"
service.WF = ".github/workflows/paired-pause-closed-once-20261130.yml"

if __name__ == "__main__":
    sys.exit(collector.main())
