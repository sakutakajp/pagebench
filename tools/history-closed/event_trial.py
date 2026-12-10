"""Isolated INK only. Existing scoring and the original diagnostic keep their gates."""
from pathlib import Path
import sys
import subprocess
sys.path.insert(0,str(Path(__file__).resolve().parent))
import hosted
import ink_exit
from manager_event import Subscription


class EventWatch(ink_exit.Watch):
    subscription=None

    def bind(self,p):
        super().bind(p)
        if self.binding=='BOUND':
            self.subscription=Subscription(self.key)

    def manager_record(self):
        if self.subscription is None:return 'EVENT_UNBOUND'
        try:
            return self.subscription.finish()
        except (OSError,ValueError,TypeError,TimeoutError,subprocess.SubprocessError):
            return 'EVENT_UNCONFIRMED'

    def end(self):
        facts=super().end()
        # Keep the direct snapshot distinct from the evidence retained by PID 1.
        facts['sameEventInvocation']=facts['managerRecord'] in ('DEACTIVATED_SUCCESS','MANAGER_FAILED')
        return facts


def event_accepted(f):
    direct=(f['live']=='COLLECTED' or
            (f['live']=='INACTIVE_SUCCESS_ZERO' and f['sameInvocation'] is True))
    return (direct and f['binding']=='BOUND' and f['sameEventInvocation'] is True and
            f['managerRecord']=='DEACTIVATED_SUCCESS' and f['client']=='CLIENT_CLEAN' and
            f['unitExit']=='CLEAN' and type(f['waitStatus']) is int and f['waitStatus']==0 and
            f['waitTimedOut'] is False and type(f['waitStartMs']) is int and type(f['waitEndMs']) is int and
            0<=f['waitStartMs']<=f['waitEndMs'] and
            all(f[k] is True for k in ('ink','closeAck','closeEof','unitCollected','rootRemoved')))


if __name__=='__main__':
    try:hosted.run(EventWatch,event_accepted)
    except Exception:
        print('INK_EVENT_STOP',flush=True)
        sys.exit(1)
