"""Local observer pipeline. Only synthetic service and journal records, never a GitHub grant."""
import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hosted
import ink_exit
import queue_final

service = hosted.native_closed.producer.service
unit = ink_exit.UNIT
invocation = 'a' * 32
child_program = """
import sys
print('PB1 ISOLATED', flush=True)
if sys.stdin.buffer.read(1) != b'G': sys.exit(2)
sys.stdin.buffer.read()
sys.exit(int(sys.argv[1]))
"""


class Boundaries:
    """Fixtures are at the OS/Chrome boundary. Production checks consume raw replies."""
    def __init__(self, case):
        self.case = case
        self.proc = self.root = None
        self.terminal = False
        self.reads = []

    def __getattr__(self, name):
        return getattr(subprocess, name)

    def Popen(self, args, **kwargs):
        prefix = '--property=RootDirectory='
        self.root, = [v[len(prefix):] for v in args if v.startswith(prefix)]
        original = service.unit_args(Path(self.root))
        expected = ['/usr/bin/sudo', '-n', 'SYSTEMD_LOG_TARGET=journal', '--',
                    *original[3:5], *original[6:]]
        assert args == expected and kwargs['stderr'] == subprocess.DEVNULL and kwargs['close_fds']
        assert self.proc is None
        self.proc = subprocess.Popen([sys.executable, '-I', '-c', child_program,
                                      str(int(self.case == 'WAIT_ONE'))], **kwargs)
        # The synthetic child has no privilege. Only its production argv metadata is supplied.
        self.proc.args = args
        return self.proc

    def check_output(self, args, **kwargs):
        assert args == ['/usr/bin/ps', '-e', '-o', 'pid=,ppid=,comm=']
        return f'{self.proc.pid} 1 systemd-run\n'.encode()

    def proc_path(self, *parts):
        assert parts == ('/proc', str(self.proc.pid), 'cmdline')
        class Cmdline:
            def read_bytes(_):
                args = self.proc.args
                return b'\0'.join(os.fsencode(a) for a in args[args.index('/usr/bin/systemd-run'):]) + b'\0'
        return Cmdline()

    def property_reply(self, fields):
        return ''.join(f'{k}={v}\n' for k,v in fields.items()).encode()

    def run(self, args, **kwargs):
        assert kwargs['stdin'] == subprocess.DEVNULL and kwargs['stderr'] == subprocess.DEVNULL
        if args[0] == '/usr/bin/systemctl':
            assert args == ['/usr/bin/systemctl','--system','--no-pager','show','--all',
                            '--property='+','.join(ink_exit.FIELDS), unit]
            self.reads.append('final' if self.terminal else 'initial')
            fields = dict(Id=unit, RootDirectory=self.root, InvocationID=invocation, ActiveState='active',
                          SubState='running', LoadState='loaded', Result='success', ExecMainCode='0',
                          ExecMainStatus='0', Job='')
            if self.terminal:
                fields.update(ActiveState='inactive', SubState='dead', ExecMainCode='1')
                if self.case == 'OTHER_INVOCATION': fields['InvocationID'] = 'b'*32
                if self.case == 'EARLY_COLLECTION': fields['LoadState'] = 'not-found'
            elif self.case == 'WRONG_ROOT':
                fields['RootDirectory'] += '/other'
            raw = self.property_reply(fields)
        else:
            assert args[0] == '/usr/bin/journalctl' and '--system' in args and '--boot=0' in args
            if '_PID=1' in args:
                assert 'UNIT='+unit in args and 'INVOCATION_ID='+invocation in args
                rows = [dict(_PID='1',_COMM='systemd',UNIT=unit,INVOCATION_ID=invocation,MESSAGE_ID=queue_final.SUCCESS)]
                if self.case == 'MISSING_MANAGER_RECORD': rows = []
            else:
                assert '_PID='+str(self.proc.pid) in args and '_UID=0' in args and '_EXE=/usr/bin/systemd-run' in args
                start = 'Running as unit: '+unit+'; invocation ID: '
                msgs = [start+invocation, 'Finished with result: success']
                if self.case == 'OUT_OF_ORDER': msgs.reverse()
                if self.case == 'OTHER_CLIENT_START': msgs.insert(1, start+'b'*32)
                if self.case == 'CLIENT_ERROR': msgs.append('Failed to query unit state: fixture')
                rows = [dict(_PID=str(self.proc.pid),_EXE='/usr/bin/systemd-run',_UID='0',PRIORITY='6',MESSAGE=m) for m in msgs]
            raw = b'\n'.join(json.dumps(r).encode() for r in rows)
        return subprocess.CompletedProcess(args,0,stdout=raw)

    def wire(self, proc, row, known):
        fixture = self
        class ClosedWire:
            def frame(self, delim, limit):
                return proc.stdout.readline(limit).removesuffix(delim)
            def exercise(self):
                self.result = {'label':'CURRENT_INK'}
                row.update(chrome='Chrome/158.0.8127.107', page_bound=True, renderer_sandbox=True,
                           clean_protocol=True, terminal_verified=True)
                row['shutdown'] = dict.fromkeys(('disposeAck','contextsEmpty','inventoryEmpty','rootSelf','ack','eof'),True)
                if fixture.case == 'NO_EOF':row['shutdown']['eof']=False
                fixture.terminal=True
                watch=row['_inkExit']
                watch.start()
                if watch.thread:
                    watch.thread.join(2)
                    assert not watch.thread.is_alive()
            def drain(self): pass
            def ended(self): return row['shutdown']['eof']
        return ClosedWire()

    def verify_fixture_cleanup(self):
        assert self.proc.returncode is not None and not Path(self.root).parent.exists()

    def exercise(self,watch_class=ink_exit.Watch,judge=ink_exit.accepted_exit,install=None):
        log = io.StringIO()
        with contextlib.ExitStack() as stack, contextlib.redirect_stdout(log):
            def replace(obj,name,value):
                stack.enter_context(patch.object(obj,name,value))
            for name,func in dict(host=lambda:None,absent=lambda:True,compile_native=lambda *a,**k:None,
                boundary_record=lambda root:{},build=lambda *a:service.EXPECTED_ELF,catalog=lambda root:{},
                sentinels=contextlib.nullcontext,manager_proof=lambda root:None,subprocess=self).items():
                replace(service,name,func)
            stack.enter_context(patch.object(service,'Wire',service.Wire))
            replace(ink_exit,'subprocess',self)
            replace(ink_exit,'Path',self.proc_path)
            replace(queue_final,'subprocess',self)
            if install:install(stack)
            try:
                hosted.observe_one(service,self.wire,watch_class(),service.EXPECTED_ELF,judge)
                status='PASS'
            except (hosted.Stop, ValueError) as exc:
                status=str(exc)
        self.verify_fixture_cleanup()
        lines=log.getvalue().splitlines()
        assert len(lines)==1+(status=='PASS') and lines[0].startswith('INK_EXIT ')
        assert (lines[-1]=='INK_PASS CLOSED_COLLECTED')==(status=='PASS')
        facts=json.loads(lines[0].removeprefix('INK_EXIT '))
        assert invocation not in lines[0] and self.root not in lines[0]
        return status,facts


class ObserverPipeline(unittest.TestCase):
    def test_raw_evidence_through_public_log(self):
        cases=('NORMAL','OTHER_INVOCATION','EARLY_COLLECTION','WRONG_ROOT','OUT_OF_ORDER',
               'OTHER_CLIENT_START','CLIENT_ERROR','MISSING_MANAGER_RECORD','WAIT_ONE','NO_EOF')
        for case in cases:
            with self.subTest(case=case):
                fixture=Boundaries(case)
                status,facts=fixture.exercise()
                self.assertEqual(status=='PASS',case=='NORMAL')
                self.assertEqual(facts['sameInvocation'],case not in ('OTHER_INVOCATION','EARLY_COLLECTION','WRONG_ROOT'))
                self.assertTrue(facts['unitCollected'] and facts['rootRemoved'])
                self.assertEqual(facts['waitStatus'],int(case=='WAIT_ONE'))
                if case=='NORMAL':
                    self.assertEqual(fixture.reads,['initial','final'])
                    self.assertTrue(facts['closeAck'] and facts['closeEof'])
                    self.assertEqual((facts['client'],facts['live'],facts['managerRecord']),
                                     ('CLIENT_CLEAN','INACTIVE_SUCCESS_ZERO','DEACTIVATED_SUCCESS'))
if __name__=='__main__':unittest.main()
