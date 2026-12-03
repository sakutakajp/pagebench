"""Network-free batch, restart and immutable evidence controls."""
import sqlite3
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import campaign as c
import coordinator
import resume
import runner
import signed_store as store

FIELDS=('protocol','dispose','eof','broker','unit','root')
RUN='1234567'
HEAD='a'*40
N=len(c.SELECTION)


def archive(states, *, edit_outcomes=None, edit_report=None):
    headings=json.loads((HERE/'plans/headings.json').read_bytes())['records']
    out=[]
    buf=io.BytesIO()
    with ZipFile(buf,'w') as z:
        for ix,state in zip(c.SELECTION,states):
            o={'index':ix,'state':state}
            if state=='SCORED_AWAITING_OFFICIAL':
                h=headings[ix]
                r=dict(binding=c.signed_binding(ix,RUN,HEAD),settings='e4a216ffab10c3f9bbb8202197b5586edf92523c7ab7ef27d7b92cf7be7d8d84',
                    score=80,performance=.8,metrics=dict.fromkeys(store.METRICS,1),uaProfile=[300,800,6],
                    lighthouse='13.6.0',chrome='Chrome/158.0.8127.107',clean=True,markedPrefetch=0,
                    peak=1,externalBytes=300,brokerWaitUs=10,traceBytes=100,traceSha256='a'*64,logSha256='b'*64,
                    presentation=dict(template=h['kind'],locale='ja',heading=h['heading_sha256'],
                                      **{8:{'directory':'FONT_DIRECTORY_CARDS'},48:{'directory':'IMAGE_EDITOR_TEXT_CARD'},194:{'tool':'PASSWORD_INITIAL_GENERATED'}}.get(ix,{})),
                    observations=dict(pauses=1,expected_fonts=0,complete_fonts=0,broker_operations=1,
                    local_images=0,local_terminals=0,local_rendered=0,broker_acks=1,broker_terminals=1,
                    observed_starts=1,rum_refused=0))
                if edit_report is not None:edit_report(r)
                raw=runner.data(r)
                o.update(clean=True,retirement=dict.fromkeys(FIELDS,True),report=c.digest(raw))
                z.writestr(f'{ix:03}-1.json',raw)
            if state=='UNATTEMPTED':o['reason']='RETIREMENT_HOLD'
            if state=='FAILED':o.update(first='ORIGIN',clean=False)
            if state=='REDIRECT_ONLY':o.update(redirect=dict(source=ix,status=302,destination=3,relation='SAME_ORIGIN_MEMBER',measured=False),clean=False)
            out.append(o)
        if edit_outcomes is not None:
            edit_outcomes(out)
        z.writestr('coverage.json',runner.data(dict(plan=c.PLAN,series=c.PROFILE['series'],run=RUN,head=HEAD,outcomes=out)))
    blob=buf.getvalue()
    complete=all(o['state']=='SCORED_AWAITING_OFFICIAL' for o in out)
    meta=dict(repoId=1461221435,repo='sakutakajp/pagebench',attempt=1,ref='refs/heads/'+c.BRANCH,
        parent=c.PARENT,workflow=c.WORKFLOW,event='push',jobName='staging',sha=HEAD,run=RUN,job='2',id='3',
        namespace=resume.NAMESPACE,gates=['closed4','jit','pilot' if complete else 'pilot-failed','publish'],
        conclusion='success' if complete else 'failure',size=len(blob),digest=c.digest(blob))
    return blob,meta


def metadata(status):
    return dict(repoId=1461221435,attempt=1,event='push',workflow=c.WORKFLOW,branch=c.BRANCH,
                sha=HEAD,run=RUN,status=status,artifactCount=0)


class Resume(unittest.TestCase):
    def test_frozen_bootstrap(self):
        s=resume.history()
        self.assertEqual(resume.summary(s)[2],15)
        self.assertEqual(resume.select(s,c.SELECTION,RUN),c.SELECTION)
        self.assertEqual(s['runs']['46796275091']['states'], ['STORED_READBACK']*5)
        for vals in [(195,), (52,), (164,), (205,), (3,), (4,), (1,), (0,), (211,), (-1,), (4,4), tuple(range(4,10))]:
            with self.assertRaises(ValueError):resume.select(s,vals)
        prev=s['runs']['46802329681']
        self.assertEqual(prev['states'],['STORED_READBACK']*6+['FAILED']+['UNATTEMPTED']*8)
        remaining,seen,_=resume.summary(s)
        self.assertEqual(remaining,61)
        for run in ('46848516675', '46854839752'):
            closed = s['runs'][run]
            self.assertEqual(closed['states'], ['UNATTEMPTED']*2)
            for field, wrong in [('head', HEAD), ('selection', [170,166]), ('archive', '0'*64),
                                 ('kind', 'NO_ARCHIVE'), ('states', ['FAILED','UNATTEMPTED'])]:
                drift = dict(s, runs={**s['runs'], run: dict(closed, **{field:wrong})})
                with self.assertRaisesRegex(ValueError, 'UNKNOWN_COVERAGE'):
                    resume.summary(drift)
        self.assertEqual(s['runs']['46805938871']['states'],['STORED_READBACK'])
        latest=s['runs']['46808331715']
        self.assertEqual(latest['archive'],'9a9127dadd2eafd8bf33b6b7cee549fa3317d7088ecdc5a52bafc5b066345815')
        self.assertEqual(latest['states'],['STORED_READBACK']*15)
        self.assertEqual(latest['selection'][-1],158)
        previous=s['runs']['46810952118']
        self.assertEqual(previous['states'],['STORED_READBACK']*15)
        self.assertEqual(previous['archive'],'919eb8fdfbb5f175ef7a2d8444fb2576c781b023fd8e4de0eb56aa64c30cc6c1')
        shard005=s['runs']['46813629308']
        self.assertEqual(shard005['archive'],'346b2919ca9555bf6ed34d8a924ee56a2251946fb5014b0475da17afb457661c')
        self.assertEqual(shard005['states'],['STORED_READBACK']*15)
        self.assertEqual(shard005['selection'],[96,97,98,99,100,101,102,103,104,106,107,108,110,111,112])
        shard006=s['runs']['46820753036']
        self.assertEqual(shard006['archive'],'dce6212f9100a23c21146befdaa00b6da44d0585ec7c1fada4373df5eb315511')
        self.assertEqual(shard006['states'],['STORED_READBACK']*15)
        self.assertEqual(shard006['selection'],[113,114,115,116,117,118,119,120,122,123,124,125,126,128,129])
        self.assertEqual(sum(r['states'].count('STORED_READBACK') for r in s['runs'].values()),127)
        shard007=s['runs']['46827235164']
        self.assertEqual(shard007['archive'],'a4a6b30cc0bd2263941d35f58b1a73da961c158ce4f2180070f6bfaf851bdfbe')
        self.assertEqual(shard007['states'],['STORED_READBACK']*12+['FAILED','UNATTEMPTED','UNATTEMPTED'])
        self.assertEqual(shard007['selection'][-3:],[147,148,149])
        shard008=s['runs']['46831259472']
        self.assertEqual(shard008['archive'],'2c57bc7fab119ac8909772190f5d96326efc2b9175056a4a8f6a4b7175f4f082')
        self.assertEqual(shard008['states'],['STORED_READBACK']*3+['FAILED']+['UNATTEMPTED']*10)
        self.assertEqual(shard008['selection'][:4],[148,149,150,151])
        shard009=s['runs']['46835494251']
        self.assertEqual(shard009['archive'],'441ef467c7182958ecf97a3f2e5b611425ec07781995ee37d3936428c58f954b')
        self.assertEqual(shard009['states'],['STORED_READBACK']*10)
        self.assertEqual(s['runs']['46860928251'],{'archive': '832596ded0a47e980d7cae34235a5c22439c49d9bdddac0e6de28aaa8f5d518f', 'head': '36f0f16b72436e3a195eeaefc5b0ed0ee5109ee6', 'kind': 'JA_BATCH', 'selection': [166, 170], 'states': ['FAILED', 'UNATTEMPTED']})
        self.assertEqual(s['runs']['46867214979'],{'archive': '0dc8ba1e1eca8c27976aa015cce6b4060278e40a0496090a0d4c2aec0bdbb5a8', 'head': 'aecb5830eac948c7ae77afaca1c2170e5bedbf0c', 'kind': 'JA_BATCH', 'selection': [170], 'states': ['FAILED']})
        self.assertEqual(s['runs']['46873054198'],{'archive': '0365b5f367772d4516676fee8e8241bcaaf22380b7e48c6951c347f00a1ef7b7', 'head': '56f31e9eeaca369368c835ee3505d3566d99a43b', 'kind': 'JA_BATCH', 'selection': [170, 166], 'states': ['STORED_READBACK', 'STORED_READBACK']})
        receipt=json.loads((HERE/'evidence/shard-015-readback.json').read_bytes())
        self.assertEqual(s['runs'][receipt['run']],{k:receipt[k] for k in ('head','archive','kind','selection','states')})
        self.assertEqual((receipt['job'],receipt['artifact'],receipt['selection'],receipt['states']),
                         ('143468070782','15603287805',[193,207],['STORED_READBACK']*2))
        receipt=json.loads((HERE/'evidence/shard-016-readback.json').read_bytes())
        self.assertEqual(s['runs'][receipt['run']],{k:receipt[k] for k in ('head','archive','kind','selection','states')})
        self.assertEqual((receipt['job'],receipt['artifact'],receipt['scores'],receipt['selection'],receipt['states']),
                         ('143493160072','15609217694',[69,70],[176,201],['STORED_READBACK']*2))
        receipt=json.loads((HERE/'evidence/shard-017-readback.json').read_bytes())
        self.assertEqual(s['runs'][receipt['run']],{k:receipt[k] for k in ('head','archive','kind','selection','states')})
        self.assertEqual((receipt['job'],receipt['artifact'],receipt['scores'],receipt['selection'],receipt['states']),
                         ('143513888254','15615275223',[69],[163],['STORED_READBACK']))
        receipt=json.loads((HERE/'evidence/shard-018-readback.json').read_bytes())
        self.assertEqual(s['runs'][receipt['run']],{k:receipt[k] for k in ('head','archive','kind','selection','states')})
        self.assertEqual((receipt['run'],receipt['job'],receipt['artifact'],receipt['selection'],receipt['scores'],receipt['states']),
                         ('46903800008','143540290601','15616092705',[48,194],[68,88],['STORED_READBACK']*2))
        shard019=json.loads((HERE/'evidence/shard-019-readback.json').read_bytes())
        self.assertEqual(s['runs'][shard019['run']],{k:shard019[k] for k in ('head','archive','kind','selection','states')})
        self.assertEqual((shard019['selection'],shard019['scores'],shard019['states']),([151,147],[75,75],['STORED_READBACK']*2))
        self.assertEqual(c.SELECTION,(8,))
        self.assertEqual(shard008['selection'][4:],shard009['selection'])
        self.assertNotIn(127,c.SELECTION)
        self.assertNotIn(189,c.SELECTION)
        scored={i for row in s['runs'].values() for i,v in zip(row['selection'],row['states']) if v in resume.SCORED}
        self.assertEqual(len(scored),127)
        self.assertEqual(seen-scored,{1,4,205})
        self.assertEqual(213-len(seen),83)
        self.assertFalse(set(c.SELECTION)&seen)
        for prior in ((170,), (166,), (166,170)):
            with self.assertRaises(ValueError):resume.select(s,prior,RUN)
        for indices in ((147,151),(147,),(151,),(158,),tuple(latest['selection']),(*c.SELECTION[:-1],158)):
            with self.assertRaisesRegex(ValueError,'BATCH_SCOPE'):resume.select(s,indices,RUN)
        for run in set(s['runs']) | resume.NAVIGATION_RUNS:
            with self.assertRaisesRegex(ValueError,'RUN_REPLAY'):resume.select(s,c.SELECTION,run)
        self.assertEqual(s['runs']['46662189646']['states'][0],'STORED_READBACK')
        self.assertEqual(s['runs']['46793332333']['states'], ['STORED_READBACK']*3)
        self.assertEqual([c.target(i)['sourceCandidates'][0]['blob'] for i in c.SELECTION],
                         ['700a60d5fdefe76542fa1e7eec5181b77a4e0d2b'])
        self.assertIsNone(store.RELEASE)

    def test_unique_charge_and_independent_full_archive(self):
        start=resume.history()
        m=metadata('in_progress')
        busy=resume.official_attempt(start,m,m)
        self.assertEqual(resume.summary(busy)[0],resume.summary(start)[0]-1)
        self.assertEqual(resume.official_attempt(busy,m,m),busy)
        with self.assertRaises(ValueError):resume.propose(busy,1)
        bad=dict(m,sha='b'*40)
        with self.assertRaisesRegex(ValueError,'HISTORY_CONFLICT'):resume.official_attempt(busy,bad,bad)
        with self.assertRaises(ValueError):resume.official_attempt(start,dict(m,attempt=2),m)
        blob,meta=archive(['SCORED_AWAITING_OFFICIAL']*N)
        for supplied in [blob[:-1],blob+b'x']:
            with self.assertRaises(ValueError):resume.reconcile(busy,supplied,meta,meta)
        with self.assertRaises(ValueError):resume.reconcile(busy,blob,meta,dict(meta,digest='0'*64))
        complete=resume.reconcile(busy,blob,meta,meta)
        self.assertEqual(resume.reconcile(complete,blob,meta,meta),complete)
        self.assertEqual(resume.summary(complete),(resume.summary(start)[0]-1,resume.summary(start)[1]|set(c.SELECTION),15))
        self.assertEqual(complete['runs']['46802329681']['states'][6],'FAILED')
        self.assertEqual(complete['runs'][RUN]['states'],['OFFICIALLY_VERIFIED']*N)
        self.assertEqual(resume.propose(start,15),(127,))
        proposed=resume.propose(complete,15)
        self.assertTrue(all(c.target(i)['sourceCandidates'] in [c.target(52)['sourceCandidates'],c.target(164)['sourceCandidates']] for i in proposed))
        self.assertEqual(proposed,(127,))
        self.assertFalse(set(proposed)&{0,1,2,3,*c.SELECTION})
        # Exercise the full batch limit on 15 recorded same-template indices in a local model.
        next15=tuple(start['runs']['46810952118']['selection'])
        db=coordinator.open_ledger(':memory:');self.addCleanup(db.close)
        now=[1.]
        called=[]
        def launch(ix,number):
            called.append((ix,number,now[0]))
            return dict(index=ix,state='SCORED_AWAITING_OFFICIAL',clean=True,retirement=dict.fromkeys(FIELDS,True))
        def advance(n):now[0]+=n
        out=coordinator.batch(db,next15,'9999',launch,1021,lambda:now[0],lambda:now[0],advance)
        self.assertEqual([o['index'] for o in out],list(next15))
        self.assertEqual(called,[(ix,1,1.+5*n) for n,ix in enumerate(next15)])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'model.sqlite'
            writer=sqlite3.connect(path,isolation_level=None);self.addCleanup(writer.close)
            reader=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True);self.addCleanup(reader.close)
            writer.execute(store.DDL)
            with self.assertRaisesRegex(ValueError,'READBACK'):resume.confirm_storage(complete,blob,meta,meta,reader,c.SELECTION[0])
            row=store.official_rows(blob,meta,meta)[0]
            store.record(writer,row)
            saved=resume.confirm_storage(complete,blob,meta,meta,reader,c.SELECTION[0])
            self.assertEqual(saved['runs'][RUN]['states'],['STORED_READBACK']+['OFFICIALLY_VERIFIED']*(N-1))
            self.assertEqual(resume.reconcile(saved,blob,meta,meta),saved)
        with self.assertRaises(ValueError):resume.propose(complete,16)
        with self.assertRaises(ValueError):resume.select(complete,c.SELECTION,'9999')

    def test_font_directory_archive_marker(self):
        for marker in (None, '', 'FAKE', 'MATH_RADIX_DIRECTORY_CARDS', 'FONT_DIRECTORY_CARDS'):
            def rewrite(report):
                proof=report['presentation']
                if marker is None:proof.pop('directory')
                else:proof['directory']=marker
            blob, meta=archive(['SCORED_AWAITING_OFFICIAL'],edit_report=rewrite)
            if marker=='FONT_DIRECTORY_CARDS':
                row,=store.official_rows(blob,meta,meta.copy())
                self.assertEqual(row[1],8)
            else:
                with self.assertRaisesRegex(ValueError,'WITNESS'):
                    store.official_rows(blob,meta,meta.copy())

    @patch.object(c,'SELECTION',(48,194))
    @patch.object(store,'SELECTION',(48,194))
    def test_each_signed_directory_report_requires_its_own_witness(self):
        blob,meta = archive(['SCORED_AWAITING_OFFICIAL']*len(c.SELECTION))
        rows = store.official_rows(blob,meta,meta)
        for row in rows:
            report = store.validated(row)
            witness = report['presentation']
            bound = report['binding']
            key = 'tool' if bound['index']==194 else 'directory'
            swapped = 'IMAGE_EDITOR_TEXT_CARD' if key=='tool' else 'PASSWORD_INITIAL_GENERATED'
            for fake in (None,'','FAKE',swapped,'NETWORK_IP_CARDS','TEXT_CONVERSION_CARDS','DISCOUNT_1000_AT_0'):
                altered = {k:v for k,v in witness.items() if k!=key}
                if fake is not None:
                    altered[key] = fake
                with self.assertRaisesRegex(ValueError,'WITNESS'):
                    store.validate_report(dict(report,presentation=altered),bound)

    def test_single_directory_archive_requires_exact_coverage(self):
        for reason, change in [
            ('COVERAGE', lambda outcomes: outcomes.clear()),
            ('COVERAGE', lambda outcomes: outcomes.extend(outcomes[:1])),
            ('OUTCOME', lambda outcomes: outcomes[0].update(index=176)),
            ('OUTCOME', lambda outcomes: outcomes[0].update(report='0'*64)),
            ('RETIREMENT', lambda outcomes: outcomes[0]['retirement'].update(unit=False)),
        ]:
            blob,meta=archive(['SCORED_AWAITING_OFFICIAL']*N,edit_outcomes=change)
            with self.assertRaisesRegex(ValueError,reason):
                store.official_rows(blob,meta,meta.copy())

    def test_failed_retry_redirect_and_missing_archive(self):
        blob,m=archive(['UNATTEMPTED']*N)
        self.assertEqual(store.official_rows(blob,m,m),[])
        for failure in ('FAILED','REDIRECT_ONLY','UNCERTAIN'):
            blob,m=archive([failure]+['UNATTEMPTED']*(N-1))
            s=resume.reconcile(resume.history(),blob,m,m)
            self.assertEqual(s['runs'][RUN]['states'],[failure]+['UNATTEMPTED']*(N-1))
            with self.assertRaises(ValueError):resume.select(s,c.SELECTION,'9999')
            self.assertNotIn(c.SELECTION[0],resume.propose(s,15))
        m=metadata('completed')
        held=resume.official_attempt(resume.history(),m,m)
        self.assertEqual(resume.summary(held),(resume.summary(resume.history())[0]-1,resume.summary(resume.history())[1]|set(c.SELECTION),15))
        self.assertEqual(resume.official_attempt(held,m,m),held)
        self.assertNotIn(205,resume.propose(resume.history(),5))
        drift=resume.history()
        drift['runs']['46780078704']['states'][0]='STORED_READBACK'
        with self.assertRaises(ValueError):resume.select(drift,(205,),RUN)

    def test_four_or_five_and_credits_boundary(self):
        # Synthetic history, no official measurements or credentials.
        base=resume.history()
        for count in (3,4,5):
            record=dict(selection=list(range(10,10+count)),states=['OFFICIALLY_VERIFIED']*count,
                        head=HEAD,archive='e'*64,kind='JA_BATCH')
            trial=dict(base,runs={})
            s=resume.observed_run(trial,RUN,record)
            self.assertEqual(resume.summary(s)[2],15 if count>=4 else 5)
        s=base
        for rid in range(resume.summary(base)[0]):
            r=dict(selection=[207],states=['UNATTEMPTED'],head=HEAD,archive='e'*64,kind='JA_BATCH')
            s=resume.observed_run(s,str(100+rid),r)
        self.assertEqual(resume.summary(s)[0],0)
        self.assertEqual(resume.observed_run(s,str(100+rid),r),s)
        with self.assertRaisesRegex(ValueError,'RUN_BUDGET'):resume.observed_run(s,'195',r)

    def test_deadline_and_cooldown(self):
        now=[1000];seen=[]
        def launch(i,n):
            seen.append(i);now[0]+=100
            return dict(index=i,state='SCORED_AWAITING_OFFICIAL',clean=True,retirement=dict.fromkeys(FIELDS,True))
        def sleep(t):now[0]+=t
        db=coordinator.open_ledger(':memory:');self.addCleanup(db.close)
        out=coordinator.batch(db,(205,195),RUN,launch,1240,lambda:now[0],lambda:now[0],sleep,explain=True)
        self.assertEqual(seen,[205])
        self.assertEqual(out[1:], [dict(index=195,state='UNATTEMPTED',reason='DEADLINE')])

    def test_pilot_entry_preserves_first_report_on_stop(self):
        # The scheduler invokes the exact per-page argv. Only the child and hosted JIT are modeled.
        g=dict(run=RUN,head=HEAD)
        producer=SimpleNamespace(service=SimpleNamespace(admission=lambda:None),identity=lambda:g,use_once=lambda *_:None)
        # Model a three-page batch to retain coverage for a successful prefix and an unstarted tail.
        with patch.object(c,'SELECTION',(196,127,189)), tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'RUNNER_TEMP':tmp}), \
                patch.dict(sys.modules,{'native_closed':SimpleNamespace(producer=producer)}):
            d=runner.trusted_dir(RUN);d.mkdir()
            seen=[]
            def child(argv,**kw):
                ix=c.SELECTION[len(seen)];seen.append(ix)
                self.assertEqual(argv,['/usr/bin/python3','-I','-B','tools/sitemap-series/runner.py','--page',str(ix)])
                self.assertTrue(kw['close_fds'])
                self.assertNotIn('GITHUB_TOKEN',kw['env'])
                self.assertEqual(json.loads((d/f'lease-{ix}').read_bytes())['binding'],c.signed_binding(ix,RUN,HEAD))
                if ix==c.SELECTION[1]:
                    failed=dict(index=ix,state='FAILED',first='REFERER',clean=False)
                    return SimpleNamespace(returncode=0,stdout=runner.data(failed))
                raw=b'offline placeholder';(d/'pending'/f'{ix:03}-1.json').write_bytes(raw)
                receipt=dict(index=ix,state='SCORED_AWAITING_OFFICIAL',clean=True,
                    unitEvidence=dict(primary='CLEAN',clientStatus=0,waitTimedOut=False,serviceFailure=False,timeoutResult=False),retirement=dict.fromkeys(FIELDS,True),report=c.digest(raw))
                return SimpleNamespace(returncode=0,stdout=runner.data(receipt))
            with patch.object(runner.subprocess,'run',side_effect=child), patch.object(sys,'argv',['runner.py','--pilot']):
                self.assertEqual(runner.main(),1)
            self.assertEqual(seen,list(c.SELECTION[:2]))
            self.assertEqual({p.name for p in (d/'reports').iterdir()},{f'{c.SELECTION[0]:03}-1.json','coverage.json'})
            out=json.loads((d/'reports/coverage.json').read_bytes())['outcomes']
            self.assertEqual([o['state'] for o in out],['SCORED_AWAITING_OFFICIAL','FAILED']+['UNATTEMPTED']*(len(c.SELECTION)-2))
            for ix, outcome in zip(c.SELECTION[2:],out[2:]):
                self.assertEqual(outcome,dict(index=ix,state='UNATTEMPTED',reason='RETIREMENT_HOLD'))
                self.assertFalse((d/f'lease-{ix}').exists())



if __name__=='__main__':unittest.main(verbosity=2)
