"""Offline entry, scheduling and independent persistence checks. No site or D1 access."""
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import campaign as c
import store
from coordinator import batch,open_ledger
from runner import data

class Entry(unittest.TestCase):
    def test_scope(self):
        for ix in c.SELECTION:
            result=subprocess.check_output(['/usr/bin/python3','-I','-B','tools/sitemap-series/runner.py','--inspect-page',str(ix)])
            self.assertEqual(json.loads(result),dict(integration='EXACT_DOCUMENT_BOUND',index=ix))
        for v in ('195','0','1','3','4','51','42','01','213','2','-1','https://hirameki.dev'):
            self.assertNotEqual(subprocess.run(['/usr/bin/python3','-I','-B','tools/sitemap-series/runner.py','--inspect-page',v],capture_output=True).returncode,0)

    def test_sealed_owner(self):
        head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
        subject=subprocess.check_output(['git','show','-s','--format=%B','HEAD'],text=True).rstrip('\n')
        self.assertEqual(subject,c.SUBJECT)
        self.assertIn("github.event.head_commit.message == '"+subject+"'",Path(c.WORKFLOW).read_text())
        run='12345';ref='refs/heads/'+c.BRANCH
        with tempfile.TemporaryDirectory() as z:
            event=Path(z)/'event'
            event.write_bytes(data(dict(created=True,deleted=False,forced=False,ref=ref,before='0'*40,after=head,
                head_commit=dict(id=head,message=c.SUBJECT),repository=dict(full_name='sakutakajp/pagebench'))))
            env=dict(PATH=os.environ['PATH'],LANG='C',GITHUB_SHA=head,GITHUB_REF=ref,GITHUB_REPOSITORY='sakutakajp/pagebench',
                GITHUB_EVENT_NAME='push',GITHUB_RUN_ATTEMPT='1',GITHUB_ACTIONS='true',PB_HOSTED='github-hosted',RUNNER_OS='Linux',
                RUNNER_ARCH='X64',GITHUB_EVENT_PATH=str(event),GITHUB_RUN_ID=run,GITHUB_JOB='staging',RUNNER_TEMP=z,PB_SEALED_OWNER_CHECK='1')
            folder=Path(z)/('pagebench-staging-'+run);folder.mkdir()
            closed=dict(**c.IDENTITY,head=head,run=run,attempt=1,job='staging',closed=True,pairWitness='OTHER_FETCH',inlineControl='CLOSED_JA_FONT_ROLES_AND_ENDPOINT')
            # The real pilot entry must stop before a page lease when the native proof is missing.
            no_native=subprocess.run(['/usr/bin/python3','-I','-B','tools/sitemap-series/runner.py','--pilot'],env=env,capture_output=True)
            self.assertNotEqual(no_native.returncode,0)
            self.assertFalse(any(folder.glob('lease-*')))
            (folder/'closed.json').write_bytes(data(closed))
            (folder/'sample.json').write_bytes(data(dict(closed,sample='NATIVE_FETCH_XHR_PAGEBENCH_DEJAVU_V1')))
            (folder/'jit.json').write_bytes(data(dict(closed,issued=int(time.time()*1000))))
            (folder/'consumed').write_bytes(b'1')
            for ix in c.SELECTION:
                lease=dict(binding=c.signed_binding(ix,run,head),issued=int(time.time()),closed=True,jit=True)
                invoke=lambda:subprocess.run(['/usr/bin/python3','-I','-B','tools/sitemap-series/runner.py','--page',str(ix)],env=env,capture_output=True)
                for value in (dict(lease,issued=0),dict(lease,binding=c.binding(3,run,head)),dict(lease,jit=False)):
                    (folder/f'lease-{ix}').write_bytes(data(value));self.assertNotEqual(invoke().returncode,0)
                (folder/f'lease-{ix}').write_bytes(data(lease))
                actual=invoke()
                self.assertEqual((actual.returncode,json.loads(actual.stdout)),(0,{'index':ix,'sealed':True,'operations':0}))
                self.assertNotEqual(invoke().returncode,0)

class Serial(unittest.TestCase):
    def exercise(self,db,indices,run,fn,remaining=500):
        timer=[1000.]
        def advance(n):timer[0]+=n
        return batch(db,indices,run,fn,1000.+remaining,lambda:timer[0],lambda:timer[0],advance)
    def test_resume_and_timeout(self):
        with tempfile.TemporaryDirectory() as z:
            file=Path(z)/'jobs.sqlite';db=open_ledger(file)
            def attempt(ix,n):
                return dict(index=ix,state='RETRYABLE',first='TEMPORARY_UPSTREAM',clean=True,retirement=dict.fromkeys(('protocol','dispose','eof','broker','unit','root'),True)) if ix==3 and n==1 else dict(index=ix,state='SCORED_AWAITING_OFFICIAL',clean=True,retirement=dict.fromkeys(('protocol','dispose','eof','broker','unit','root'),True))
            self.assertEqual([o['state'] for o in self.exercise(db,(3,1),'1',attempt)],['RETRYABLE','SCORED_AWAITING_OFFICIAL'])
            db.close();db=open_ledger(file)
            self.assertEqual([o['state'] for o in self.exercise(db,(3,1),'2',attempt)],['SCORED_AWAITING_OFFICIAL','PRIOR_ATTEMPT'])
            self.assertEqual(self.exercise(db,(51,),'3',lambda *_:self.fail(),150)[0]['state'],'UNATTEMPTED')
            def killed(ix,n):return dict(index=ix,state='REDIRECT_ONLY',clean=False)
            self.assertEqual([o['state'] for o in self.exercise(db,(0,205),'4',killed)],['REDIRECT_ONLY','UNATTEMPTED'])
            self.assertEqual(self.exercise(db,(205,),'5',lambda *_:self.fail())[0]['state'],'UNATTEMPTED')
            db.close()
    def test_capacity(self):
        db=open_ledger(':memory:')
        for r in range(c.MAX_RUNS):self.exercise(db,(1,),str(r+1),lambda *_:self.fail(),15)
        with self.assertRaisesRegex(ValueError,'RUN_BUDGET'):self.exercise(db,(1,),str(c.MAX_RUNS+1),lambda *_:self.fail(),15)
        with self.assertRaisesRegex(ValueError,'SELECTION'):self.exercise(db,tuple(range(16)),'1',lambda *_:self.fail())
        db.close()

class Persistence(unittest.TestCase):
    def test_partial_archive_and_separate_readback(self):
        ix=3;run='1001';head='a'*40;b=c.binding(ix,run,head)
        h=json.loads((HERE/'plans/headings.json').read_bytes())['records'][ix]
        r=dict(binding=b,settings='e4a216ffab10c3f9bbb8202197b5586edf92523c7ab7ef27d7b92cf7be7d8d84',score=50,
            performance=.5,metrics={k:5 for k in store.METRICS},observations=dict(pauses=2,expected_fonts=0,complete_fonts=0,
            broker_operations=2,local_images=0,local_terminals=0,local_rendered=0,broker_acks=2,broker_terminals=2,observed_starts=2,rum_refused=0),
            uaProfile=[300,800,6],lighthouse='13.6.0',chrome='Chrome/158.0.8127.36',
            presentation=dict(template=h['kind'],locale='ja',heading=h['heading_sha256']),markedPrefetch=0,peak=1,externalBytes=50,brokerWaitUs=2,
            traceSha256='4'*64,traceBytes=500,logSha256='5'*64,clean=True)
        raw=data(r);out=[dict(index=ix,state='SCORED_AWAITING_OFFICIAL',clean=True,report=c.digest(raw)),
            dict(index=1,state='FAILED',clean=False),*[dict(index=i,state='UNATTEMPTED') for i in c.PILOT[2:]]]
        buf=io.BytesIO()
        with ZipFile(buf,'w') as z:
            z.writestr('003-1.json',raw);z.writestr('coverage.json',data(dict(plan=c.PLAN,series=c.SERIES,head=head,run=run,outcomes=out)))
        blob=buf.getvalue();meta=dict(repo='sakutakajp/pagebench',ref='refs/heads/'+c.PILOT_BRANCH,workflow=c.WORKFLOW,parent=c.PILOT_PARENT,event='push',jobName='staging',sha=head,run=run,job='2',id='3',attempt=1,repoId=1461221435,namespace='pagebench-staging-sitemap-pilot-v1',
            gates=['closed4','jit','pilot-failed','publish'],conclusion='failure',size=len(blob),digest=c.digest(blob))
        with self.assertRaises(ValueError):store.official_rows(blob,dict(meta,namespace='production'),meta)
        with self.assertRaises(ValueError):store.official_rows(blob+b'x',meta,meta)
        row,=store.official_rows(blob,meta,meta)
        with tempfile.TemporaryDirectory() as z:
            path=Path(z)/'offline.db'
            with sqlite3.connect(path) as db:
                db.execute(store.DDL);store.record(db,row);store.record(db,row)
                with self.assertRaisesRegex(ValueError,'CONFLICT'):store.record(db,(*row[:-1],'{}'))
            with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:self.assertEqual(store.readback(db,row),50)
        from coordinator import restore_pilot
        nextdb=open_ledger(':memory:');restore_pilot(nextdb,blob,meta,meta);restore_pilot(nextdb,blob,meta,meta)
        self.assertEqual(nextdb.execute('SELECT ix,state FROM visits ORDER BY ix').fetchall(),[(1,'UNCERTAIN'),(3,'VERIFIED')])
        from coordinator import review_batches
        review = review_batches(nextdb)
        self.assertEqual(review['observed'], {1:'FAILED', 3:'VERIFIED'})
        self.assertEqual(review['retirementHolds'], [1])
        self.assertEqual(sum(review['proposedUnattempted'], []), [i for i in range(213) if i not in (1,3)])
        self.assertEqual(nextdb.execute('SELECT count(*) FROM jobs').fetchone(),(1,))
        with self.assertRaises(ValueError):restore_pilot(nextdb,blob,dict(meta,workflow='unrelated'),meta)
        nextdb.close()
        self.assertIsNone(store.RELEASE)
if __name__=='__main__':unittest.main(verbosity=2)
