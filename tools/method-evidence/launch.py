"""Slot 89 entry. The original producer owns admission, the broker, audit and teardown."""
from pathlib import Path
import sys
import json
import os

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "quoted-source")]
import producer
sys.path.append(str(HERE.parent / "foreign-event"))
sys.path.append(str(HERE.parent / "same-document"))
from history_page import HistoryFixture, fixture_receipt
from method_evidence import MethodPage
from transport import LiveBroker

def main():
    service = producer.service
    service.HERE = HERE
    service.DIR = "tools/method-evidence/"
    service.BRANCH = "diag/method-evidence-ja-once-20261130"
    service.PARENT = "e5c944f02df45cd3c5f017580428262030c3c494"
    service.SUBJECT = "measurement: classify the first rejected request method (20261130)"
    service.WF = ".github/workflows/method-evidence-ja-once-20261130.yml"
    MethodPage.broker_class = LiveBroker
    producer.LocalMeasure = MethodPage
    producer.PercentFixture = HistoryFixture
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
