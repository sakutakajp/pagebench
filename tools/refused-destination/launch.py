"""Slot 91 entry. The original producer owns admission, the broker, audit and teardown."""
from pathlib import Path
import sys
import json
import os

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "quoted-source")]
import producer
sys.path.append(str(HERE.parent / "foreign-event"))
sys.path.append(str(HERE.parent / "same-document"))
sys.path.append(str(HERE.parent / "method-evidence"))
sys.path.append(str(HERE.parent / "repeated-history"))
from sequence import RepeatedFixture, fixture_receipt
from destination import DestinationPage
from transport import LiveBroker

def main():
    service = producer.service
    service.HERE = HERE
    service.DIR = "tools/refused-destination/"
    service.BRANCH = "diag/refused-destination-ja-once-20261201"
    service.PARENT = "03b3f3a022f55567e551e418bc92557a56fa59b7"
    service.SUBJECT = "measurement: classify the first refused destination (20261201)"
    service.WF = ".github/workflows/refused-destination-ja-once-20261201.yml"
    DestinationPage.broker_class = LiveBroker
    producer.LocalMeasure = DestinationPage
    producer.PercentFixture = RepeatedFixture
    producer.fixture_receipt = fixture_receipt
    # This opt-in can only end the invocation. Even a successful check cannot
    # navigate, initialize Chrome, emit a score, or leave an unconsumed grant.
    if "PB_SEALED_OWNER_CHECK" in os.environ:
        status = "CHECK_FAILED"
        try:
            producer.require(os.environ["PB_SEALED_OWNER_CHECK"]=="1" and
                             sys.argv[1:]==["--staging"],"ARGS")
            service.admission()
            scope=producer.identity()
            directory=Path(os.environ["RUNNER_TEMP"])/("pagebench-staging-"+scope["run"])
            witness=producer.use_once(directory,scope)
            producer.Broker.grant={**scope,"binary":producer.BINARY,"pairWitness":witness}
            status=producer.LocalMeasure.broker_class.check_only()
        except producer.Stop as exc:
            status=str(exc) if str(exc) in ("ARGS","ADMISSION","JIT","CONSUMED","BROKER_CLEANUP") else "CHECK_FAILED"
        print(json.dumps({"sealedOwnerCheck":status}),flush=True)
        return int(status!="ZERO_OPERATIONS")
    return producer.main()

if __name__ == "__main__":
    sys.exit(main())
