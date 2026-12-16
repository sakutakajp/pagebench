"""Replay the closed hosted entry, including NativeWait, without a service manager."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hosted
import os
import closed_queue_exit
import wait_terminal as wt
from test_verdict import scenario

BOOT = 'a' * 32
KEY = 'b' * 32
ROOT = '/tmp/pb-private-root-abcdefgh/tree'


class Replay(unittest.TestCase):
    def replay(self, rc=1, message='timeout', stop=True, update=None, returned=None,
               count=1, replay_change=None, second_wait=False, missing_wait=False,
               change_boot=False, incomplete=False, sample_change=None, query_error=False, wait_timeout=False, full=False, failure_case=None):
        service = hosted.native_closed.producer.service
        row_template = service.receipt()
        producer = hosted.native_closed.producer
        real_args = service.unit_args(Path(ROOT))
        command = SimpleNamespace(args=real_args, returncode=None)
        times = iter(range(100, 1000, 10))
        key = KEY
        expected = []
        seen = []

        def wait(*, timeout):
            self.assertEqual(timeout, 65)
            if wait_timeout:
                raise subprocess.TimeoutExpired(command.args, 65)
            command.returncode = rc
            return rc

        command.wait = wait

        def sample(watch):
            props = dict(Id=wt.UNIT, RootDirectory=ROOT, InvocationID=key, LoadState='loaded',
                         ActiveState='deactivating' if stop else 'active',
                         SubState='stop-sigterm' if stop else 'running',
                         Result='success', ExecMainCode='1', ExecMainStatus='0')
            props.update(sample_change or {})
            watch.read = watch.observe(0, '\n'.join(k+'='+v for k,v in props.items()).encode())

        def retire(wire):
            # Same post-revocation observer as the production protocol; skip Chrome I/O.
            watcher = wire.r['_closedNativeExit']
            watcher.start(command)
            watcher.thread.join()
            return {}

        run_process = subprocess.run

        def navigate(case, role):
            # Replay CDP data through Lab.exercise, including the actual Python
            # classification and the Node checker, before attaching at retirement.
            current=role in hosted.CURRENT
            events, log, initial, first, last, base, final = scenario('CONTROL' if current else role)
            history = iter((base, final))
            visits = iter((first, last))
            case.bind = lambda: None
            case.stream, case.session = 'fixture', 'fixture'
            case.history = lambda: next(history)
            case.anchor = lambda url: initial if url == 'about:blank' else dict(last,loader='other') if url==hosted.TWO and current else last
            case.evaluate = lambda expr: True

            def visit(url, reload=False):
                if current:
                    case.served=case.permits=[1,2] if role=='MOVE' else [1]
                case.record = log
                return next(visits)

            def call(method, *args, **kwargs):
                if method == 'Emulation.setDeviceMetricsOverride':return {}
                if method == 'IO.read':
                    return dict(data=json.dumps(dict(traceEvents=events)), eof=True)
                self.assertIn(method, ('Tracing.start', 'Tracing.end', 'IO.close'))
                return {}

            case.call = call
            case.visit = visit
            case.finish = case.retire
            if current:
                with patch.object(hosted,'capture_current',return_value=hosted.CURRENT[role]):
                    case.exercise()
            else:
                case.exercise()

        def exercise(row):
            nonlocal command, key, rc, message, count
            row.update(renderer_sandbox=True, unit_exit='CLEAN', unit_collected=True, root_removed=True,
                       clean_protocol=True, binary=producer.BINARY, chrome='Chrome/158.0.8127.107',
                       inside_boundary=True, page_bound=True)
            row['shutdown'] = dict.fromkeys(('disposeAck','contextsEmpty','inventoryEmpty','rootSelf','ack','eof'), True)
            if '_closedNativeExit' not in row:
                return  # Sandbox probe, without a real browser.
            if not full and any(seen):
                raise RuntimeError('NEXT_CASE_REACHED')
            if full and len(seen)==5 and failure_case:
                if failure_case=='STOP_TIMEOUT':
                    rc,message=1,'timeout'
                if failure_case=='LAUNCHER_MISMATCH':
                    rc=1
                if failure_case=='UNKNOWN':
                    count=0
            if full:
                command = SimpleNamespace(args=real_args.copy(), returncode=None, wait=wait)
                key = format(len(seen) + 1, '032x')
            seen.append(True)
            case = fake.Wire()
            case.child, case.r = command, row
            if full:
                navigate(case, (list(hosted.EXPECTED)+list(hosted.CURRENT))[len(seen)-1])
            else:
                case.retire()
            if not missing_wait:
                command.wait(timeout=65)
            if second_wait:
                command.wait(timeout=65)
            if returned is not None:
                command.returncode = returned
            row['unit_exit'] = 'CLEAN' if rc == 0 else 'FAILURE'
            row['root_removed'] = not incomplete
            if not full:
                case.result = {}

        def journal(args, **io_args):
            if args == ['node', str(Path.cwd()/'tools/sitemap-series/independent/closed-navigation.mjs')]:
                return run_process(args, **io_args)
            self.assertEqual(args[0], '/usr/bin/journalctl')
            self.assertIn('INVOCATION_ID='+key, args)
            self.assertIn('--lines=2', args)
            self.assertIn('--boot=0', args)
            self.assertNotIn('MESSAGE', next(a for a in args if a.startswith('--output-fields')).split('=')[1].split(','))
            self.assertIs(io_args['stderr'], subprocess.DEVNULL)
            row = dict(wt.SENDER, _BOOT_ID=BOOT, INVOCATION_ID=key, __CURSOR='c1',
                       __MONOTONIC_TIMESTAMP=str(125+70*(len(seen)-1) if full else 125), MESSAGE_ID=wt.SUCCESS)
            if message != 'success':
                row.update(MESSAGE_ID=wt.FAILURE, UNIT_RESULT=message)
            row.update(update or {})
            if expected:
                row.update(replay_change or {})
            expected.append(True)
            return SimpleNamespace(returncode=int(query_error),
                                   stdout=(json.dumps(row).encode()+b'\n') * count)

        fake = SimpleNamespace(UNIT=wt.UNIT, receipt=lambda:dict(row_template), exercise=exercise,
                               unit_args=service.unit_args)
        out = io.StringIO()
        patches = (patch.object(hosted, 'admit_child'),patch.object(hosted,'configure'),
                   patch.object(producer,'service',fake),patch.object(hosted.subprocess,'check_output',return_value=b'[]'),
                   patch.object(hosted.Probe,'__init__',lambda wire: None),patch.object(hosted.Probe,'retire',retire),patch.object(closed_queue_exit.NativeWait,'sample',sample),
                   patch.object(wt,'boot_id',side_effect=iter([BOOT,'c'*32 if change_boot else BOOT]*9)),
                   patch.object(wt,'now_us',side_effect=lambda:next(times)),
                   patch.object(wt.subprocess,'run',side_effect=journal))
        with contextlib.ExitStack() as stack:
            for item in patches:
                stack.enter_context(item)
            stack.enter_context(contextlib.redirect_stdout(out))
            if full:
                with patch.object(hosted, 'create') as create, patch.object(hosted,'event',return_value=('a'*40,11)), patch.dict(os.environ,RUNNER_TEMP='/tmp'):
                    if failure_case:
                        with self.assertRaisesRegex(Exception,'^(CLEANUP|TERMINAL_UNCONFIRMED)$'):
                            hosted.run()
                        create.assert_not_called()
                        self.assertEqual(out.getvalue().count('HISTORY_TERMINAL'),6)
                        self.assertIn('HISTORY_TERMINAL INK ',out.getvalue())
                        self.assertIn(' '+failure_case+' ',out.getvalue().split('HISTORY_TERMINAL INK ')[1].splitlines()[0])
                        return
                    hosted.run()
                    create.assert_called_once()
                    self.assertTrue(create.call_args.args[1]['passed'])
                self.assertEqual(out.getvalue().count('HISTORY_TERMINAL'),9)
                self.assertEqual(out.getvalue().count('NORMAL_TERMINAL NORMAL_TERMINAL IN_WAIT_WINDOW'),9)
                return
            with self.assertRaises(Exception) as caught:
                hosted.run()
        if wait_timeout:
            self.assertIsInstance(caught.exception, subprocess.TimeoutExpired)
        elif rc==0 and not incomplete:
            expected_stop='NEXT_CASE_REACHED' if ' NORMAL_TERMINAL NORMAL_TERMINAL ' in out.getvalue() else 'TERMINAL_UNCONFIRMED'
            self.assertEqual(str(caught.exception),expected_stop)
        else:
            self.assertEqual(str(caught.exception),'CLEANUP')
        self.assertIs(command.wait, wait)
        lines = out.getvalue().splitlines()
        role = 'CONTROL'
        line=next(s for s in lines if s.startswith('HISTORY_TERMINAL '+role+' '))
        line=' '.join(line.split()[3:5])
        timing = [s for s in lines if s.startswith('HISTORY_WAIT_US '+role+' ')]
        if line.endswith('UNKNOWN UNKNOWN'):
            self.assertEqual(timing, [])
        else:
            self.assertEqual(len(timing), 1)
            self.assertTrue(all(x.isdecimal() for x in timing[0].split()[2:]))
        self.assertNotIn(KEY, out.getvalue())
        return line.split()[-2:]

    def test_positive_timeout_and_normal(self):
        self.assertEqual(self.replay(), ['STOP_TIMEOUT','IN_WAIT_WINDOW'])
        self.assertEqual(self.replay(rc=0,message='success'), ['NORMAL_TERMINAL','IN_WAIT_WINDOW'])
        self.assertEqual(self.replay(message='success'), ['LAUNCHER_MISMATCH','IN_WAIT_WINDOW'])

    def test_existing_wait_timeout_propagates(self):
        self.assertEqual(self.replay(wait_timeout=True), ['UNKNOWN','UNKNOWN'])

    def test_stop_on_ink_no_summary(self):
        for reason in ('STOP_TIMEOUT','LAUNCHER_MISMATCH','UNKNOWN'):
            self.replay(rc=0,message='success',full=True,failure_case=reason)

    def test_nine_closed_no_real_chrome(self):
        self.replay(rc=0, message='success', full=True)

    def test_other_failure_remains_stopped(self):
        self.assertEqual(self.replay(message='resources'), ['OTHER_TERMINAL','IN_WAIT_WINDOW'])

    def test_receipt_order(self):
        for stamp,expected in [('115','BEFORE_WAIT'),('120','IN_WAIT_WINDOW'),('130','IN_WAIT_WINDOW'),('135','AFTER_WAIT')]:
            with self.subTest(stamp=stamp):
                self.assertEqual(self.replay(update={'__MONOTONIC_TIMESTAMP':stamp}), ['STOP_TIMEOUT',expected])

    def test_client_and_event_must_agree(self):
        self.assertEqual(self.replay(rc=0,message='success',count=0),['UNKNOWN','UNKNOWN'])
        self.assertEqual(self.replay(rc=0,message='success',sample_change={'ExecMainCode':'0'},stop=False),['NORMAL_TERMINAL','AFTER_WAIT'])
        self.assertEqual(self.replay(rc=1,message='success',sample_change={'ExecMainCode':'0'},stop=False),['UNKNOWN','UNKNOWN'])
        self.assertEqual(self.replay(rc=0,message='success',sample_change={'ExecMainStatus':'5'}),['UNKNOWN','UNKNOWN'])

    def test_unconfirmed(self):
        cases = [dict(stop=False),dict(rc=0),dict(message='bad-result'),dict(query_error=True),
                 dict(count=0),dict(count=2),dict(change_boot=True),dict(incomplete=True),
                 dict(second_wait=True),dict(missing_wait=True),dict(returned=0),
                 dict(sample_change={'ExecMainStatus':'1'}),dict(sample_change={'RootDirectory':'/other'}),
                 dict(update={'_BOOT_ID':'d'*32}),dict(update={'UNIT':'sibling.service'}),
                 dict(update={'INVOCATION_ID':'e'*32}),dict(update={'_PID':'2'}),
                 dict(update={'__MONOTONIC_TIMESTAMP':'99'}),dict(update={'__MONOTONIC_TIMESTAMP':'900'}),
                 dict(update={'__MONOTONIC_TIMESTAMP':'105'}),dict(replay_change={'__CURSOR':'c2'}),
                 dict(replay_change={'UNIT_RESULT':'other'}),
                 dict(message='success',sample_change={'Result':'timeout'})]
        for case in cases:
            with self.subTest(case=case):
                self.assertEqual(self.replay(**case), ['UNKNOWN','UNKNOWN'])


if __name__ == '__main__':
    unittest.main()
