"""Offline tests from the activated worker. No host unit or browser is queried."""
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path.cwd()/'tools/sitemap-series'))
import native_closed as native
import closed_queue_exit as q
from burst import QueueMeasure

SERVICE = native.producer.service
ROOT = '/tmp/pb-private-root-abcd1234/tree'
INV = 'f'*32


def sample(code='0', status='0', result='success', **changes):
    data = dict(Id=q.UNIT, RootDirectory=ROOT, InvocationID=INV, LoadState='loaded',
                ActiveState='active', SubState='running', Result=result, ExecMainCode=code, ExecMainStatus=status)
    data.update(changes)
    return '\n'.join(k+'='+v for k,v in data.items()).encode()


class Checks(unittest.TestCase):
    def setUp(self):
        self.w = q.QueueExit(SERVICE)
        self.w.root = ROOT

    def test_exits_and_distinct_wait(self):
        for n, wait in ((0,0),(0,1),(1,1),(17,1)):
            w = q.QueueExit(SERVICE)
            w.root = ROOT
            res = 'exit-code' if n else 'success'
            self.assertEqual(w.observe(0,sample('1',str(n),res)), 'LOADED')
            r = w.finish(wait,False)
            self.assertEqual((r['result'],r['mainCode'],r['mainStatus'],r['waitStatus']),(res,'EXITED',n,wait))

    def test_missing_and_inflight_results(self):
        self.assertEqual(self.w.observe(4,b'LoadState=not-found'),'COLLECTED')
        self.assertEqual(self.w.observe(0,sample()),'LOADED')
        r = self.w.finish(1,False)
        self.assertEqual((r['mainStatus'],r['result'],r['lastLoadedResult'],r['waitCode']),(None,'UNOBSERVED','success','WAIT_NONZERO'))
        self.assertEqual(self.w.observe(0,sample(result='timeout')),'LOADED')
        self.assertEqual(self.w.finish(None,True)['failureResult'],'timeout')
        self.assertEqual(self.w.finish(None,True)['waitCode'],'WAIT_TIMEOUT')

    def test_other_unit_root_or_invocation(self):
        self.assertEqual(self.w.observe(0,sample()),'LOADED')
        for d in ({'Id':'other.service'}, {'RootDirectory':ROOT+'2'}, {'InvocationID':'a'*32}, {'InvocationID':'0'*32}):
            self.assertEqual(self.w.observe(0,sample('1','1','exit-code',**d)),'IDENTITY_MISMATCH')
        self.assertIsNone(self.w.finish(1,False)['mainStatus'])
        self.assertNotIn(ROOT,json.dumps(self.w.finish(None,False)))

    def test_exact_process_and_read_only_command(self):
        args=SERVICE.unit_args(Path(ROOT))
        with patch.object(q.subprocess,'run',side_effect=subprocess.TimeoutExpired('fixture',.5)) as read:
            self.w.start(args+['extra'])
            self.assertEqual(self.w.read,'IDENTITY_MISMATCH')
            read.assert_not_called()
            self.w.start(args)
            self.w.thread.join(1)
            self.assertEqual(self.w.finish(None,False)['observation'],'QUERY_TIMEOUT')
            self.assertEqual(read.call_args.args,(q.QUERY,))
            self.assertEqual(read.call_args.kwargs['stderr'],subprocess.DEVNULL)

    def test_unavailable_and_malformed(self):
        with patch.object(q.subprocess,'run',side_effect=OSError):
            self.w.sample()
        self.assertEqual(self.w.read,'UNAVAILABLE')
        for body in (sample()+b'\nId=untrusted',b'untrusted',b'x'*2049):
            self.assertEqual(self.w.observe(0,body),'MALFORMED')

    def test_actual_dispatch_preserves_outcomes(self):
        for wait in (0,1):
            row={}
            def gate(service,binary,row,witness):
                dummy = object.__new__(QueueMeasure)
                dummy.r = row
                dummy.terminal = {}
                dummy.child = SimpleNamespace(args=SERVICE.unit_args(Path(ROOT)))
                dummy.phase('DISPOSE')
                row['_queueExit'].thread.join(1)
                row['managerWaitStatus']=wait
                if wait: raise native.producer.Stop('BURST_PROOF')
                return 'PASS'
            reply=SimpleNamespace(returncode=4,stdout=b'LoadState=not-found')
            with patch.object(native,'module_gate',side_effect=gate), patch.object(q.subprocess,'run',return_value=reply):
                if wait:
                    with self.assertRaisesRegex(native.producer.Stop,'BURST_PROOF'):
                        native.dispatch(SERVICE,'fixture',row,'OTHER_FETCH')
                else:
                    self.assertEqual(native.dispatch(SERVICE,'fixture',row,'OTHER_FETCH'),'PASS')
            self.assertNotIn('_queueExit',row)
            self.assertEqual(row['closedQueueExit']['waitStatus'],wait)
            self.assertEqual(row['closedQueueExit']['observation'],'COLLECTED')
        row={}
        with patch.object(native,'module_gate',return_value=True):
            self.assertTrue(native.dispatch(SERVICE,'fixture',row,'OTHER_FETCH',object()))
        self.assertEqual(row,{})


if __name__ == '__main__':
    unittest.main(verbosity=2)
