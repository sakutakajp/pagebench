"""Offline: real service wrapper and local child process, synthetic manager observations."""
import contextlib
import json
import os
import tempfile
import threading
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import campaign as c
import runner
from unit_evidence import UnitWatch, public, verified_wait
from unit_observer import project


def sample(state='dead',result='success',code=1,status=0):
    properties=f'LoadState=loaded\nActiveState=inactive\nSubState={state}\nResult={result}\nExecMainCode={code}\nExecMainStatus={status}\n'
    return project(0,properties.encode())


class ExitControls(unittest.TestCase):
    def test_real_manager_wait_and_retirement(self):
        with patch.object(sys,'argv',['runner.py','--page',str(c.SELECTION[0])]):
            cold=runner.native_module()
        svc=cold.prior.service
        for status,unit in ((0,'CLEAN'),(1,'FAILURE'),(203,'EXEC'),(-15,'OTHER')):
            with self.subTest(status=status), contextlib.ExitStack() as stack:
                row=svc.receipt()
                watch=UnitWatch()
                class Peer:
                    def __init__(self,p,*unused):
                        watch.manager=p
                    def frame(self,*unused):return b'PB1 ISOLATED'
                    def exercise(self):pass
                    def drain(self):pass
                    def ended(self):return True
                def stub(name,value):stack.enter_context(patch.object(svc,name,value))
                for name in ('host','compile_native','manager_proof'):
                    stub(name,lambda *args,**kw:None)
                stub('absent',lambda:True)
                stub('sentinels',contextlib.nullcontext)
                stub('boundary_record',lambda *args:{})
                stub('catalog',lambda *args:{})
                stub('build',lambda *args:svc.EXPECTED_ELF)
                stop=f'raise SystemExit({status})' if status>=0 else 'os.kill(os.getpid(),signal.SIGTERM)'
                stub('unit_args',lambda root:[sys.executable,'-I','-c',
                        'import os,sys,signal;sys.stdin.buffer.read();'+stop])
                stub('Wire',Peer)
                svc.exercise(row)
                evidence=watch.snapshot(row,None)
                self.assertEqual((evidence['primary'],evidence['clientStatus']),(unit,status))
                self.assertEqual(verified_wait(evidence),status==0)
                self.assertIs(row['unit_collected'],True)
                self.assertIs(row['root_removed'],True)
                self.assertIs(c.retirement_facts(row)['unit'],status==0)

    def test_service_observations_and_collect_race(self):
        for samples,allowed in (
            ([sample()],True),
            ([{'read':'NOT_FOUND'}],True),
            ([sample('stop-sigterm',code=0),sample('failed','timeout',2,15)],False),
            ([sample('failed','exit-code',1,1),{'read':'NOT_FOUND'}],False),
            ([sample('failed','signal',2,15)],False),
            ([sample('failed','core-dump',3,6)],False)):
            with self.subTest(samples=samples):
                watch=UnitWatch();watch.manager=SimpleNamespace(returncode=0,args=[])
                for s in samples:watch.record(s)
                e=watch.snapshot({'unit_exit':'CLEAN'},None)
                self.assertEqual(verified_wait(e),allowed)
                self.assertEqual(e['timeoutResult'],any(s.get('result')=='timeout' for s in samples))
                if e['timeoutResult']:self.assertEqual(e['stopState'],'stop-sigterm')
                if samples[0]['read']=='NOT_FOUND':
                    self.assertEqual((e['lastRead'],e['mainStatus']),('NOT_FOUND',None))
                if not allowed:self.assertTrue(e['serviceFailure'])
                self.assertEqual(e,public(e))

    def test_missing_and_timeout(self):
        watch=UnitWatch();row={'unit_exit':'CLEAN'}
        self.assertFalse(verified_wait(watch.snapshot(row,None)))
        manager=watch.manager=SimpleNamespace(returncode=None,args=['private'])
        for obj in (manager.args,manager.args.copy()):
            evidence=watch.snapshot(row,subprocess.TimeoutExpired(obj,65))
            self.assertIs(evidence['waitTimedOut'],obj is manager.args)
            self.assertFalse(verified_wait(evidence))
        manager.returncode=0
        self.assertFalse(verified_wait(watch.snapshot({},None)))
        e=watch.snapshot(row,None)
        for k in ('clientStatus','primary','waitTimedOut','serviceFailure','timeoutResult'):
            self.assertFalse(verified_wait(public({n:v for n,v in e.items() if n!=k})))
        self.assertNotIn('private',json.dumps(public(dict(primary='private',mainCode='private',mainStatus='private',path='private'))))
        self.assertIsNone(public(dict(clientStatus=False))['clientStatus'])

    def test_only_sample_sealed_owned_retirement(self):
        with patch.object(sys,'argv',['runner.py','--page',str(c.SELECTION[0])]):
            cold=runner.native_module()
        w=object.__new__(cold.ColdPage)
        w.terminal={};w.role='PROBE';w.unit_watch=UnitWatch()
        w.phase('DISPOSE')
        self.assertIsNone(w.unit_watch.thread)
        w.role='MEASURE';w.source=None;w.owner=SimpleNamespace(granted=True)
        w.trace_phase='SEALED';w.r=dict(source_closed=True,source_removed=True)
        with self.assertRaisesRegex(cold.Stop,'PROCESS_BARRIER'):w.phase('DISPOSE')
        self.assertIsNone(w.unit_watch.thread)
        w.owner.granted=False
        called=threading.Event()
        def gone():
            called.set()
            return {'read':'NOT_FOUND'}
        with patch('unit_observer.read_unit',side_effect=gone):
            w.phase('DISPOSE')
            self.assertTrue(called.wait(2))
            e=w.unit_watch.snapshot({},None)
        self.assertTrue(e['seenNotFound'])
        self.assertFalse(w.unit_watch.thread.is_alive())
        self.assertFalse(verified_wait(e))

    def test_no_release_for_abnormal_or_missing_child_wait(self):
        producer=SimpleNamespace(service=SimpleNamespace(admission=lambda:None),
                  identity=lambda:dict(run='12345',head='a'*40),use_once=lambda *_:None)
        for raw in ({},dict(primary='CLEAN',clientStatus=1,serviceFailure=False,
                            waitTimedOut=False,timeoutResult=False)):
            with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'RUNNER_TEMP':tmp}), \
                    patch.dict(sys.modules,{'native_closed':SimpleNamespace(producer=producer)}):
                folder=runner.trusted_dir('12345');folder.mkdir()
                def child(*args,**kwargs):
                    body=b'offline test'; ix=c.SELECTION[0]
                    (folder/'pending'/f'{ix:03d}-1.json').write_bytes(body)
                    return SimpleNamespace(returncode=0,stdout=runner.data(dict(index=ix,
                        state='SCORED_AWAITING_OFFICIAL',report=c.digest(body),clean=True,
                        retirement=dict.fromkeys(('protocol','dispose','eof','broker','unit','root'),True),
                        unitEvidence=raw)))
                with patch.object(runner.subprocess,'run',side_effect=child), patch.object(sys,'argv',['runner.py','--pilot']):
                    self.assertEqual(runner.main(),1)
                self.assertEqual([p.name for p in (folder/'reports').iterdir()],['coverage.json'])
                coverage=json.loads((folder/'reports/coverage.json').read_bytes())
                self.assertEqual([o['state'] for o in coverage['outcomes']],['UNCERTAIN']+['UNATTEMPTED']*(len(c.SELECTION)-1))

    def test_all_six_independent_barriers(self):
        facts=dict.fromkeys(('protocol','dispose','eof','broker','unit','root'),True)
        self.assertTrue(c.completed_retirement(dict(clean=True,retirement=facts)))
        for key in facts:
            self.assertFalse(c.completed_retirement(dict(clean=True,retirement={**facts,key:False})))
            self.assertFalse(c.completed_retirement(dict(clean=True,retirement={k:v for k,v in facts.items() if k!=key})))

if __name__=='__main__':unittest.main(verbosity=2)
