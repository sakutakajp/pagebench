"""Exercise the observer through the INK logger using only fixed local fixtures."""
import json
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import manager_event as event
from event_trial import EventWatch,event_accepted
from test_ink_pipeline import Boundaries,invocation,unit

FOLLOWER = """
import os,time,sys
if sys.argv[1]=='READER_DIED':sys.exit(1)
line=sys.stdin.buffer.readline(5000)
if line:
    os.write(1,line[:8]);time.sleep(.003);os.write(1,line[8:])
time.sleep(10)
"""


class Journal:
    TimeoutExpired=subprocess.TimeoutExpired

    def __init__(self,fixture):
        self.fixture=fixture
        self.case=fixture.case
        self.reader=None
        self.entry=None
        self.replayed=False

    def validate(self,args,mode,kw):
        assert args[0]=='/usr/bin/journalctl'
        assert args[1:6]==['--system','--boot=0','--no-pager','--quiet','--output=json']
        assert args[6]=='--output-fields='+event.FIELDS
        assert 'MESSAGE' not in event.FIELDS.split(',')
        assert args[7:7+len(mode)]==mode
        assert set(args[7+len(mode):])=={'_PID=1','_UID=0','_COMM=systemd','_TRANSPORT=journal','UNIT='+unit,
                     'INVOCATION_ID='+invocation,'MESSAGE_ID='+event.SUCCESS,'MESSAGE_ID='+event.FAILURE}
        assert kw['stdin']==subprocess.DEVNULL and kw['stderr']==subprocess.DEVNULL and kw['close_fds']

    def Popen(self,args,**kw):
        self.validate(args,['--follow','--no-tail'],kw)
        assert self.fixture.proc is not None and not self.fixture.terminal
        if self.case=='SUBSCRIBE_DENIED':raise PermissionError()
        self.reader=subprocess.Popen([sys.executable,'-I','-c',FOLLOWER,self.case],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,close_fds=True)
        return self.reader

    def publish(self):
        if self.reader is None:return
        entry=dict(event.IDENTITY, MESSAGE_ID=event.SUCCESS,INVOCATION_ID=invocation,
            _BOOT_ID=Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-',''),
            __MONOTONIC_TIMESTAMP=str(time.monotonic_ns()//1000),__CURSOR='s=fixture;i=1')
        mutate={'WRONG_ID':('INVOCATION_ID','b'*32),'WRONG_UNIT':('UNIT','other.service'),
                'WRONG_PID':('_PID','2'),'WRONG_UID':('_UID','1000'),'WRONG_TRANSPORT':('_TRANSPORT','stdout'),
                'WRONG_BOOT':('_BOOT_ID','c'*32),'STALE':('__MONOTONIC_TIMESTAMP','1'),
                'CONFLICT':('UNIT_RESULT','timeout'),'FAIL_EVENT':('MESSAGE_ID',event.FAILURE)}
        if self.case in mutate:
            k,v=mutate[self.case];entry[k]=v
        self.entry=entry
        if self.case not in ('READER_DIED','NO_EVENT'):
            raw=self.encode(entry) if self.case!='MALFORMED' else b'{}!\n'
            self.reader.stdin.write(raw);self.reader.stdin.flush()
        self.reader.stdin.close()

    @staticmethod
    def encode(entry):
        return json.dumps(entry,separators=(',',':')).encode()+b'\n'

    def run(self,args,**kw):
        self.validate(args,['--lines=2'],kw)
        assert self.entry is not None and self.fixture.proc.returncode is not None
        assert not Path(self.fixture.root).parent.exists()
        self.replayed=True
        if self.case=='REPLAY_DENIED':return subprocess.CompletedProcess(args,1,b'')
        raw=self.encode(self.entry)
        if self.case=='REPLAY_CHANGED':raw=self.encode({**self.entry,'__CURSOR':'s=fixture;i=2'})
        if self.case=='DUPLICATE':raw+=raw
        if self.case=='REPLAY_EMPTY':raw=b''
        return subprocess.CompletedProcess(args,0,raw)


class EventBoundaries(Boundaries):
    def __init__(self,case):
        super().__init__(case)
        self.journal=Journal(self)

    def property_reply(self,fields):
        if self.terminal:
            if self.case=='LIVE_MAIN_NONZERO':
                fields.update(ActiveState='deactivating',SubState='stop',ExecMainCode='1',ExecMainStatus='7')
            elif self.case not in ('NORMAL','OTHER_INVOCATION'):
                fields.update(LoadState='not-found')
        return super().property_reply(fields)

    def wire(self,proc,row,known):
        wire=super().wire(proc,row,known)
        original=wire.exercise
        def exercise():
            self.journal.publish()
            original()
            if self.case=='NO_ACK':row['shutdown']['ack']=False
        wire.exercise=exercise
        return wire

    def run(self,args,**kwargs):
        result=super().run(args,**kwargs)
        if self.case=='CLIENT_INCOMPLETE' and args[0]=='/usr/bin/journalctl' and '_PID=1' not in args:
            result.stdout=result.stdout.splitlines()[0]
        if self.case=='CLIENT_MAIN_NONZERO' and args[0]=='/usr/bin/journalctl' and '_PID=1' not in args:
            first=json.loads(result.stdout.splitlines()[0])
            first['MESSAGE']='Main processes terminated with: code=exited/status=7'
            result.stdout+=b'\n'+json.dumps(first).encode()
        return result

    def trial(self):
        def install(stack):
            stack.enter_context(patch.object(event,'subprocess',self.journal))
        try:
            return self.exercise(EventWatch,event_accepted,install)
        finally:
            if self.journal.reader:
                assert self.journal.reader.poll() is not None and self.journal.reader.stdout.closed


CASES=('NORMAL','EARLY_COLLECTION','WRONG_ROOT','OTHER_INVOCATION','WRONG_ID','WRONG_UNIT','WRONG_PID',
       'WRONG_UID','WRONG_TRANSPORT','WRONG_BOOT','STALE','CONFLICT','FAIL_EVENT','SUBSCRIBE_DENIED',
       'READER_DIED','NO_EVENT','MALFORMED','REPLAY_CHANGED','REPLAY_DENIED','REPLAY_EMPTY','DUPLICATE',
       'CLIENT_INCOMPLETE','CLIENT_ERROR','OUT_OF_ORDER','OTHER_CLIENT_START','CLIENT_MAIN_NONZERO','LIVE_MAIN_NONZERO',
       'WAIT_ONE','NO_ACK','NO_EOF')


class EventPipeline(unittest.TestCase):
    def test_subscription_to_log(self):
        for case in CASES:
            with self.subTest(case=case):
                fixture=EventBoundaries(case)
                status,facts=fixture.trial()
                self.assertEqual(status=='PASS',case in ('NORMAL','EARLY_COLLECTION'))
                self.assertEqual(facts['waitStatus'],int(case=='WAIT_ONE'))
                if status=='PASS':
                    self.assertTrue(fixture.journal.replayed and facts['sameEventInvocation'])
                    self.assertTrue(facts['unitCollected'] and facts['rootRemoved'])
                    self.assertTrue(facts['closeAck'] and facts['closeEof'])
                if case=='EARLY_COLLECTION':
                    self.assertEqual(facts['live'],'COLLECTED')
                    self.assertFalse(facts['sameInvocation'] or facts['mainZero'])
                if case=='CLIENT_INCOMPLETE':
                    self.assertEqual((facts['managerRecord'],facts['client']),('DEACTIVATED_SUCCESS','CLIENT_UNCONFIRMED'))
                if case=='FAIL_EVENT':self.assertEqual(facts['managerRecord'],'MANAGER_FAILED')
                if case=='LIVE_MAIN_NONZERO':self.assertEqual(facts['live'],'MAIN_CONFLICT')
if __name__=='__main__':unittest.main()
