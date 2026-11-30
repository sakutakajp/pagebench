"""Slot 87 entry. The original producer owns admission, the broker, audit and teardown."""
from pathlib import Path
import sys
import json
import os

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "quoted-source")]
import producer
from event_evidence import ObservedPage
from transport import LiveBroker

def main():
    service = producer.service
    service.HERE = HERE
    service.DIR = "tools/foreign-event/"
    service.BRANCH = "diag/foreign-event-ja-once-20261130"
    service.PARENT = "3e5e87c77e91d97884e65578232df838ff16db02"
    service.SUBJECT = "measurement: classify the first rejected browser event (20261130)"
    service.WF = ".github/workflows/foreign-event-ja-once-20261130.yml"
    ObservedPage.broker_class = LiveBroker
    producer.LocalMeasure = ObservedPage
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
