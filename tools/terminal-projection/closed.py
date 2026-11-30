"""Bind the terminal projection and one-shot identity to the existing closed entry."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "terminal-drain")]
import entry as collector
from projection import Measure, Probe

collector.Probe, collector.Measure = Probe, Measure
service = collector.service
service.HERE = HERE
service.DIR = "tools/terminal-projection/"
service.BRANCH = "diag/terminal-projection-closed-once-20261130"
service.PARENT = "035fb2a2ad4b84d840bc684926e783e561085100"
service.SUBJECT = "diagnostic: reconcile revoked targets through pipe EOF (20261130)"
service.WF = ".github/workflows/terminal-projection-closed-once-20261130.yml"

if __name__ == "__main__":
    sys.exit(collector.main())
