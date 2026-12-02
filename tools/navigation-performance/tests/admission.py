"""Mock push metadata; the real sealed broker accepts only bind and close on a read-only pipe."""
import json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
N=Path(__file__).resolve().parents[1];S=N.parent/'sitemap-series'
sys.path[:0]=[str(N),str(S)]
from entry import data, trusted_dir
import campaign as c, report, release
from loading_check import physical_record
HEAD=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
class Admission(unittest.TestCase):
    def test_initial_push_only(self):
        run='12345';ref='refs/heads/'+release.BRANCH
        with tempfile.TemporaryDirectory() as z:
            d=Path(z)/('pagebench-navigation-render-v1-'+run);d.mkdir()
            path=Path(z)/'event'
            e=dict(created=True,deleted=False,forced=False,ref=ref,before='0'*40,after=HEAD,
                   head_commit=dict(id=HEAD,message=release.SUBJECT),repository=dict(full_name='sakutakajp/pagebench'))
            env=dict(PATH=os.environ['PATH'],LANG='C',GITHUB_SHA=HEAD,GITHUB_REF=ref,GITHUB_REPOSITORY='sakutakajp/pagebench',
                GITHUB_EVENT_NAME='push',GITHUB_RUN_ATTEMPT='1',GITHUB_ACTIONS='true',PB_HOSTED='github-hosted',RUNNER_OS='Linux',
                RUNNER_ARCH='X64',GITHUB_EVENT_PATH=str(path),GITHUB_RUN_ID=run,GITHUB_JOB='staging',RUNNER_TEMP=z,PB_SEALED_OWNER_CHECK='1')
            def invoke(*args,changes=None):
                return subprocess.run(['/usr/bin/python3','-I','-B','tools/navigation-performance/entry.py',*args],
                                      env=env|(changes or {}),capture_output=True)
            path.write_bytes(data(e))
            self.assertNotEqual(invoke('--pilot').returncode,0)
            self.assertFalse((d/'reports').exists())
            identity=dict(**c.IDENTITY,head=HEAD,run=run,attempt=1,job='staging',closed=True)
            closed=physical_record(identity)
            lease=dict(binding=report.binding(196,run,HEAD),issued=int(time.time()),closed=True,jit=True)
            (d/'consumed').write_bytes(b'1')
            (d/'lease-196').write_bytes(data(lease))
            def issue(row):
                (d/'closed.json').write_bytes(data(row));(d/'jit.json').write_bytes(data(dict(row,issued=int(time.time()*1000))))
            for field in ('index','navigationSeries','physical','inlineControl','pairWitness','binary'):
                issue({k:v for k,v in closed.items() if k!=field})
                self.assertNotEqual(invoke('--page','196').returncode,0)
            issue(closed)
            for change in (dict(forced=True),dict(created=False),dict(deleted=True),dict(after='f'*40)):
                path.write_bytes(data(e|change));self.assertNotEqual(invoke('--page','196').returncode,0)
            path.write_bytes(data(e))
            for change in (dict(GITHUB_RUN_ATTEMPT='2'),dict(GITHUB_EVENT_NAME='workflow_dispatch'),dict(GITHUB_REF=ref+'x')):
                self.assertNotEqual(invoke('--page','196',changes=change).returncode,0)
            for ix in ('195','197','0196'):
                self.assertNotEqual(invoke('--page',ix).returncode,0)
            self.assertFalse((d/'consumed-196').exists())
            got=invoke('--page','196')
            self.assertEqual((got.returncode,json.loads(got.stdout)),(0,dict(sealed=True,index=196,operations=0)))
            self.assertNotEqual(invoke('--page','196').returncode,0)
            self.assertFalse((Path(z)/('pagebench-staging-'+run)).exists())

    def test_pre_navigation_credit_and_replay(self):
        from unittest.mock import patch
        import resume
        with patch.dict(os.environ,GITHUB_RUN_ID='12345'):
            snapshot=release.history()
            self.assertEqual(resume.select(snapshot,(196,),'12345'),(196,))
        for run in ('46923657375','46927990695','46930846690','46932630329'):
            with patch.dict(os.environ,GITHUB_RUN_ID=run), self.assertRaisesRegex(ValueError,'RUN_REPLAY'):
                release.history()

if __name__=='__main__':unittest.main()
