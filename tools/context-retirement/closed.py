"""Bind the context retirement and one-shot identity to the existing closed entry."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "terminal-drain")]
import entry as collector
from retire import Measure, Probe

collector.Probe, collector.Measure = Probe, Measure
service = collector.service
service.HERE = HERE
service.DIR = "tools/context-retirement/"
service.BRANCH = "diag/context-retirement-closed-once-20261130"
service.PARENT = "b975c1cb60f8ab30efd90e947897564afb29e8f6"
service.SUBJECT = "diagnostic: dispose and read back the closed browser context (20261130)"
service.WF = ".github/workflows/context-retirement-closed-once-20261130.yml"

if __name__ == "__main__":
    sys.exit(collector.main())
