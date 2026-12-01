"""Slot 90 entry. The original producer owns admission, the broker, audit and teardown."""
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
from sequence import RepeatedPage, RepeatedFixture, fixture_receipt
from transport import LiveBroker

def main():
    service = producer.service
    service.HERE = HERE
    service.DIR = "tools/repeated-history/"
    service.BRANCH = "diag/repeated-history-ja-once-20261201"
    service.PARENT = "ac594a1569b1a88fedac9c15fe56f4b2b938027e"
    service.SUBJECT = "measurement: verify repeated exact history observations (20261201)"
    service.WF = ".github/workflows/repeated-history-ja-once-20261201.yml"
    RepeatedPage.broker_class = LiveBroker
    producer.LocalMeasure = RepeatedPage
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
