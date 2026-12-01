"""Observe only the fourth closed fixture. No service or broker commands are changed."""
import subprocess
from burst import native_gate
from runtime import Stop
from sequence import RepeatedFixture, fixture_receipt as inherited_receipt
from unit_observer import Observation, UNIT


class ObservedPercent(RepeatedFixture):
    def __init__(self, child, row, *args):
        super().__init__(child, row, *args)
        row["_unitObserver"].client_args = child.args

    def phase(self, name):
        super().phase(name)
        if name == "DISPOSE":
            # The inherited retire() has already sealed the trace, closed the
            # source, checked all terminals and irrevocably revoked the grant.
            self.r["_unitObserver"].start()


def closed_gate(service, binary, row, *args):
    if not args or args[-1] is not ObservedPercent:
        return native_gate(service, binary, row, *args)
    if service.UNIT != UNIT:
        raise Stop("PROCESS_BARRIER")
    observer = row["_unitObserver"] = Observation()
    manager_timeout = False
    try:
        proof = native_gate(service, binary, row, *args)
    except subprocess.TimeoutExpired as exc:
        manager_timeout = (observer.client_args is not None and exc.cmd is observer.client_args
                           and exc.timeout == 65)
        raise
    finally:
        del row["_unitObserver"]
        row["unitObservation"] = observer.finish(row, manager_timeout)
    # A positive contradiction cannot authorize the next step. Missing service
    # information is never substituted for the original wait/collection checks.
    if row["unitObservation"]["firstServiceFailure"] is not None:
        raise Stop("PROCESS_BARRIER")
    return proof


def fixture_receipt(row, status):
    out = inherited_receipt(row, status)
    if "unitObservation" in row:
        out["unitObservation"] = row["unitObservation"]
    return out
