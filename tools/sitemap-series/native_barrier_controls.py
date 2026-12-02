"""Offline synthetic receipts; never start a browser, broker, manager or stage job."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import native_barrier as diag
import native_closed
import runner

p = native_closed.producer
collector = p.closed.collector


def good():
    return dict.fromkeys(diag.FLAGS, True) | dict(
        unit_exit='CLEAN', renderer_sandbox=True, reads=0, binary=p.BINARY, chrome=p.PRODUCT,
        shutdown={'eof': True}, paths={'fixed': 0}, trace_closed=True, custom_font=True,
        source_closed=True, source_removed=True, trace_bytes=1, acks=5, finished=5, terminals=5,
        pauses=5, marked=1, headerProjection={'pairs': 5, 'marked': 1}, prefetchViews={})


def invoke(entry):
    with tempfile.TemporaryDirectory() as d, contextlib.ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, RUNNER_TEMP=d))
        stack.enter_context(patch.object(sys, 'argv', ['runner.py', '--closed']))
        stack.enter_context(patch.object(p.service, 'admission', return_value=None))
        stack.enter_context(patch.object(p, 'identity', return_value={'run': '123'}))
        out = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        code = entry()
        assert list(Path(d).rglob('closed.json')) == []
        return code, json.loads(out.getvalue())


class Barrier(unittest.TestCase):
    def compare(self):
        old = invoke(p.main)
        with patch.object(diag, 'installed_systemd', return_value='OTHER'):
            code, new = invoke(lambda: p.main(native_failure=diag.diagnose))
        info = new.pop('nativeBarrier', None)
        self.assertEqual((code, new), old)
        return new, info

    def test_collector(self):
        for role in ('probe', 'measurement'):
            fields = {k: False for k in diag.FLAGS} | {'unit_exit': 'FAILURE'}
            if role == 'probe':
                fields.update(renderer_sandbox=False, reads=1)
            for key, value in fields.items():
                with self.subTest(role=role, key=key):
                    counter = []
                    def exercise(row):
                        name = 'probe' if role == 'probe' or len(counter) % 2 == 0 else 'measurement'
                        counter.append(name)
                        row.update(good())
                        if name == role:
                            row[key] = value

                    with patch.object(p.service, 'exercise', side_effect=exercise):
                        with patch.object(p.service, 'receipt', side_effect=dict):
                            _, info = self.compare()
                    self.assertEqual(counter, ['probe'] * 2 if role == 'probe' else ['probe','measurement'] * 2)
                    self.assertEqual(set(info['receipts']), {role})
                    record = info['receipts'][role]
                    label = {'unit_exit':'normalExit','renderer_sandbox':'sandbox','reads':'zeroReads'}.get(key,key)
                    self.assertEqual([k for k,v in record['checks'].items() if v is False], [label])
                    self.assertEqual(info['checkpoint'], 'COLLECT')

    def test_final_validator(self):
        for role in ('probe', 'measurement'):
            fields = {k: 1 for k in diag.FLAGS} | {
                'unit_exit':'FAILURE','chrome':'private-token','binary':'private-token',
                'shutdown':{'eof':False}, 'paths':{'private-token':1}}
            for key, value in fields.items():
                with self.subTest(role=role, key=key):
                    def collect(result):
                        result.update(probe=good(), measurement=good(), fixture={})
                        result['measurement']['reads'] = 5
                        result[role][key] = value
                    with patch.object(collector, 'collect', side_effect=collect):
                        base, info = self.compare()
                    self.assertEqual(base, {'phase':'CLOSED_NATIVE','status':'PROCESS_BARRIER'})
                    self.assertEqual(info['checkpoint'], 'VALIDATE')
                    label = {'unit_exit':'normalExit','chrome':'productMatch','binary':'binaryMatch',
                             'shutdown':'eof','paths':'zeroPathCounts'}.get(key,key)
                    self.assertEqual([k for k,v in info['receipts'][role]['checks'].items() if v is False], [label])
                    self.assertNotIn('private-token', json.dumps(info))

    def test_sparse_and_unrecognized(self):
        def collected(row):
            row.update(unit_collected=False, unit_exit='private-token')
        with patch.object(p.service,'exercise', side_effect=collected), patch.object(p.service,'receipt',side_effect=dict):
            _, info = self.compare()
        r = info['receipts']['probe']
        self.assertIsNone(r['checks']['root_removed'])
        self.assertEqual(r['unitExit'], 'UNKNOWN')
        self.assertNotIn('private-token', json.dumps(info))

    def test_other_faults_and_observer_failure(self):
        for fault in ('UNIT_CLEANUP','BINARY_PIN','REPORT_BOUNDARY'):
            with patch.object(collector, 'collect', side_effect=p.Stop(fault)):
                base, info = self.compare()
                self.assertEqual(base['status'], fault)
                self.assertIsNone(info)
        with patch.object(collector,'collect',side_effect=p.Stop('PROCESS_BARRIER')):
            def broken(*args):
                raise RuntimeError('private-token')
            self.assertEqual(invoke(lambda: p.main(native_failure=broken)), (1, {
                'phase':'CLOSED_NATIVE','status':'PROCESS_BARRIER','nativeBarrier':{'observation':'UNAVAILABLE'}}))

    def test_valid_barrier_reaches_next_gate(self):
        def collect(result):
            result.update(probe=good(), measurement=good(), fixture={})
            result['measurement']['reads'] = 5
        with patch.object(collector, 'collect', side_effect=collect), patch.object(collector,'valid_report',return_value=True):
            base, info = self.compare()
        self.assertEqual((base['phase'],base['status'],info), ('CLOSED_QUEUE','FIRST_PREFETCH_PROOF',None))

    def test_real_closed_entry_with_synthetic_service(self):
        def exercise(row):
            row.update(good(),unit_exit='FAILURE')
        with patch.object(p.service,'exercise',side_effect=exercise), patch.object(diag,'installed_systemd',return_value='OTHER'):
            code, evidence = invoke(runner.main)
        self.assertEqual((code,evidence['status']), (1,'PROCESS_BARRIER'))
        self.assertEqual(evidence['nativeBarrier']['receipts']['probe']['unitExit'],'FAILURE')

    def test_service_client_outcomes(self):
        # Exercise the original service wait, cleanup, and collector checks. Model
        # the manager and the wire, including a completed protocol before wait.
        svc = p.service
        for rc, verified, label, exit_class in (
                (1, False, 'PROCESS_BARRIER', 'FAILURE'), (203, False, 'PROCESS_BARRIER', 'EXEC'),
                (-9, False, 'PROCESS_BARRIER', 'OTHER'), (1, True, 'UNIT_CLEANUP', None)):
            with self.subTest(rc=rc, verified=verified), contextlib.ExitStack() as stack:
                for name, value in dict(host=None, absent=True, compile_native=None, boundary_record=(),
                                        build=svc.EXPECTED_ELF, catalog={}, manager_proof=None,
                                        sentinels=contextlib.nullcontext()).items():
                    stack.enter_context(patch.object(svc, name, return_value=value))
                child = Mock(stdin=io.BytesIO(), stdout=io.BytesIO())
                child.wait.return_value = rc
                stack.enter_context(patch.object(subprocess, 'Popen', return_value=child))
                def wire(child, row, known):
                    row.update(page_bound=True, clean_protocol=True, renderer_sandbox=True, reads=0,
                               terminal_verified=verified)
                    w = Mock()
                    w.frame.return_value = b'PB1 ISOLATED'
                    w.ended.return_value = True
                    return w
                stack.enter_context(patch.object(collector, 'Probe', side_effect=wire))
                stack.enter_context(patch.object(diag, 'installed_systemd', return_value='OTHER'))
                code, out = invoke(lambda: p.main(native_failure=diag.diagnose))
                self.assertEqual((code, out['status']), (1, label))
                child.wait.assert_called_once_with(timeout=65)
                if exit_class is None:
                    self.assertNotIn('nativeBarrier', out)
                else:
                    r = out['nativeBarrier']['receipts']['probe']
                    self.assertEqual(r['unitExit'], exit_class)
                    self.assertEqual([k for k,v in r['checks'].items() if not v], ['normalExit'])

    def test_version(self):
        for stdout, code, expected in (
                (b'installed 255.4-1ubuntu8.15',0,'255.4-1ubuntu8.15'),
                (b'config-files 255.4-1ubuntu8.15',0,'UNAVAILABLE'),
                (b'installed private-token',0,'OTHER'),(b'installed 255.4-1ubuntu8.15',1,'UNAVAILABLE')):
            with patch.object(subprocess,'run',return_value=subprocess.CompletedProcess([],code,stdout)) as query:
                self.assertEqual(diag.installed_systemd(),expected)
                self.assertEqual(query.call_args.args[0],('/usr/bin/dpkg-query','-W','-f=${db:Status-Status} ${Version}','systemd'))
        for exc in (OSError(),subprocess.TimeoutExpired('fixed',2)):
            with patch.object(subprocess,'run',side_effect=exc):
                self.assertEqual(diag.installed_systemd(),'UNAVAILABLE')


if __name__ == '__main__':
    unittest.main()
