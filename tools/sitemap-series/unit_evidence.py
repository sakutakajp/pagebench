"""Finite staging retirement evidence. The service manager is read only."""
import hashlib
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / 'unit-outcome'))
import unit_observer
from unit_observer import Observation, UNIT, RESULT

_source = Path(__file__).resolve().parents[1] / 'unit-outcome/unit_observer.py'
if (Path(unit_observer.__file__).resolve() != _source or
        hashlib.sha256(_source.read_bytes()).hexdigest() != 'aea461aea5ff6a1f1db583f749e911615bdfb752a6f46eae1826a539b2e2ca25'):
    raise ValueError('PROCESS_BARRIER')

EXITS = ('CLEAN','FAILURE','EXEC','CHROOT','GROUP','USER','NETWORK','NAMESPACE','SECCOMP','OTHER')
READS = ('LOADED','NOT_FOUND','MALFORMED','QUERY_FAILED','OTHER_LOAD_STATE','QUERY_TIMEOUT','QUERY_UNAVAILABLE')
STOP_SUB = ('stop','stop-sigterm','stop-sigkill','stop-post','final-sigterm','final-sigkill')
CODE = ('EXITED','KILLED','DUMPED','NOT_REPORTED')
FIELDS = {
    'primary': EXITS, 'sampling': ('STOPPED','NOT_FOUND','TIME_BOUND','COUNT_BOUND','START_FAILED','NOT_STARTED'),
    'lastRead': READS, 'stopState': STOP_SUB, 'mainCode': CODE,
    'serviceResult': tuple(RESULT), 'firstFailureResult': tuple(RESULT),
}


def public(value):
    """Reproject both at source and at the child stdout boundary."""
    if not isinstance(value, dict):
        value = {}
    result = {k:v if (v:=value.get(k)) in choices else 'UNOBSERVED' for k,choices in FIELDS.items()}
    for key, low in (('clientStatus',-64),('mainStatus',0)):
        v = value.get(key)
        result[key] = v if type(v) is int and low <= v <= 255 else None
    for key in ('waitTimedOut','serviceFailure','seenNotFound','timeoutResult'):
        v = value.get(key)
        result[key] = v if type(v) is bool else None
    return result


class UnitWatch(Observation):
    def __init__(self):
        super().__init__()
        self.manager = None
        self.stop_state = None
        self.timeout_result = False

    def record(self,sample):
        super().record(sample)
        if sample.get('result') == 'timeout':
            self.timeout_result = True
        if self.stop_state is None and sample.get('sub') in STOP_SUB:
            self.stop_state = sample['sub']

    def snapshot(self,row,timeout):
        rc = self.manager.returncode if self.manager is not None else None
        expired = (timeout is not None and self.manager is not None and
                   timeout.cmd is self.manager.args and timeout.timeout == 65)
        rep = self.finish({'managerWaitStatus': rc}, expired)
        main = rep['firstMainExit'] or {}
        fail = rep['firstServiceFailure']
        return public(dict(primary=row.get('unit_exit'),clientStatus=rc,waitTimedOut=expired,
                    sampling=rep['sampling'],lastRead=rep['lastRead'],seenNotFound=rep['seenNotFound'],
                    stopState=self.stop_state,timeoutResult=self.timeout_result,
                    serviceResult=(main or rep['lastLoaded'] or {}).get('result'),
                    mainCode=main.get('mainCode'),mainStatus=main.get('mainStatus'),
                    serviceFailure=fail is not None,firstFailureResult=(fail or {}).get('result')))


def verified_wait(value):
    return (value['primary']=='CLEAN' and value['clientStatus']==0
            and value['waitTimedOut'] is False and value['serviceFailure'] is False
            and value['timeoutResult'] is False and value['mainCode'] not in ('KILLED','DUMPED')
            and value['mainStatus'] in (None,0) and value['serviceResult'] not in RESULT-{'success'})
