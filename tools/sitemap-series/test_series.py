import copy
import io
from pathlib import Path
import sqlite3
import tempfile
import unittest
import zipfile
from audit import checked_member,GATES
from checkpoint import export,reopen
from ledger import *
from manifest import collect, ROOT, NS, PRODUCTION
from compile_plan import compile_manifest

NS_URI=NS[1:-1]

def xml(index,entries):
    top,tag=('sitemapindex','sitemap') if index else ('urlset','url')
    return (f'<{top} xmlns="{NS_URI}">'+''.join(f'<{tag}><loc>{x}</loc></{tag}>' for x in entries)+f'</{top}>').encode()

class Inventory(unittest.TestCase):
    def test_observed(self):
        observed=(HERE/'evidence/sitemap.xml').read_bytes()
        self.assertEqual(digest(observed),'5bd7c94068273cd94c0a0ebc0ade31394a253034ca322c258a0a8f2816b4bc51')
        m,d=collect(lambda *_:observed)
        self.assertEqual(serialized(m),(HERE/'manifest.json').read_bytes())
        self.assertEqual(serialized(d),(HERE/'sources.json').read_bytes())
        self.assertEqual((len(m['eligible']),len(m['excluded_production']),m['duplicates']),(0,213,0))
        r=manifest_plan();self.assertEqual(len({a['sourceCandidates'][0]['path'] for a in r}),46)
        self.assertEqual(sum(a['locale']=='ja' for a in r),207)
        for a in r:
            self.assertEqual(classification(a['target'])[0],'STAGING')
            self.assertEqual(a['status'],'PROPOSED_UNAPPROVED')
        with self.assertRaisesRegex(ValueError,'UNRELEASED'):live_target(r[0])
    def test_indexes_do_not_visit_foreign_or_pages(self):
        child=ORIGIN+'/part.xml'
        store={ROOT:xml(True,[child,child,PRODUCTION+'/part.xml',ORIGIN+'/page/']),
               child:xml(False,[ORIGIN+'/ja/',ORIGIN+'/ja/',PRODUCTION+'/ja/','https://elsewhere.invalid/x'])}
        reads=[]
        def get(url,_):
            reads.append(url);return store[url]
        m,docs=collect(get)
        self.assertEqual(reads,[ROOT,child])
        self.assertEqual((m['eligible'],m['duplicates'],m['repeated_indexes']),([ORIGIN+'/ja/'],1,1))
        self.assertEqual(m['other_excluded_entries'],{'FOREIGN_ORIGIN':1})
        self.assertEqual(m['skipped_index_entries'],{'NON_XML':1,'PRODUCTION_LOCATION':1})
    def test_limits_and_spelling(self):
        for suffix in ['/?a=b','/%2E%2E/data','/%2Fadmin','/bad%','//x','/a#id','/a%20b','/%255C','/a\\b']:
            self.assertNotEqual(classification(ORIGIN+suffix)[0],'STAGING',suffix)
        for raw in [b'<foo/>',b'<!DOCTYPE abc><abc/>',b'x'*(4*1024*1024+1)]:
            with self.assertRaises(ValueError):collect(lambda *_:raw)
        with self.assertRaisesRegex(ValueError,'MANIFEST_DRIFT'):compile_manifest(b'{}',[],'proposed')

def simulated_report(b):
    h=json.loads((HERE/'plans/headings.json').read_bytes())['records'][b['index']]['heading_sha256']
    return dict(binding=b,head='b'*40,job='200',runAttempt=1,score=80,metrics=dict(lcpMs=1,fcpMs=1,siMs=1,tbtMs=0,cls=0),
                gateEvidence={g:True for g in GATES},sourceHeading=h,renderedHeading=h,deliveredHeading=h,
                originalTraceSha256='a'*64,orderedNetworkLogSha256='b'*64,operations=400,terminalOperations=400,
                peakOperations=6,observations=400,renderedH1Count=1,visibleH1=True)

def member(b,r=None,change=None):
    raw=serialized(r or simulated_report(b))
    z=io.BytesIO()
    with zipfile.ZipFile(z,'w') as f:f.writestr(f"results/{b['index']:03d}-{b['attempt']}.json",raw)
    blob=z.getvalue()
    official=dict(repo=1461221435,head='b'*40,run=b['run'],runAttempt=1,job='200',artifactId='100',zipSha256=digest(blob),
                  jobConclusion='success',namespace='pagebench-staging-sitemap-template-v1',workflowGatesPassed=True)
    if change:official.update(change)
    return checked_member(blob,official,b,'b'*40)

class Ledger(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'ledger.db';self.db=connect(self.path);self.addCleanup(self.db.close)
        init(self.db);self.m=ModelLedger(self.db);self.m.begin_batch('10',0)

    def test_all_213_attempts_and_readback(self):
        for i in range(213):
            run=str(10+i//15);self.m.begin_batch(run,i//15)
            b=self.m.claim(run,i,i*6)
            good=i==0
            self.m.finish(b,'AWAITING_OFFICIAL_ARTIFACT' if good else 'MISSING_WITNESS',i*6+1,True)
            if good:
                a=member(b);expected=self.m.ingest(b,a)
                self.assertEqual(self.m.ingest(b,a),expected)
                with sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True) as db:
                    self.assertEqual(independent_readback(db,expected),80)
                with self.assertRaisesRegex(ValueError,'RESULT_CONFLICT'):
                    different=simulated_report(b);different['score']=81
                    self.m.ingest(b,member(b,different))
        self.assertEqual(self.m.coverage(),['VERIFIED']+['MISSING_WITNESS']*212)
    def test_cross_scope_and_cooldown(self):
        with self.assertRaisesRegex(ValueError,'RUN_REBIND'):self.m.begin_batch('10',1)
        with self.assertRaisesRegex(ValueError,'SHARD_SCOPE'):self.m.claim('10',15,0)
        b=self.m.claim('10',0,0)
        with self.assertRaisesRegex(ValueError,'HOST_BUSY'):self.m.claim('10',1,0)
        with self.assertRaisesRegex(ValueError,'STALE_OR_UNKNOWN'):self.m.finish(dict(b,target=PRODUCTION),'TIMEOUT',1,True)
        self.m.finish(b,'NETWORK_POLICY',1,True)
        with self.assertRaisesRegex(ValueError,'COOLDOWN'):self.m.claim('10',1,5)
        with self.assertRaisesRegex(ValueError,'ATTEMPT_LIMIT'):self.m.claim('10',0,6)
        with self.assertRaisesRegex(ValueError,'UNPROVEN'):self.m.ingest(b,member(b))
    def test_retry_ceiling_and_credits(self):
        b=self.m.claim('10',0,0);self.m.finish(b,'TEMPORARY_UPSTREAM',1,True)
        with self.assertRaises(sqlite3.IntegrityError):self.m.claim('10',0,7)
        self.m.begin_batch('11',0);b2=self.m.claim('11',0,7);self.assertEqual(b2['attempt'],2)
        self.m.finish(b2,'TEMPORARY_UPSTREAM',8,True)
        self.m.begin_batch('12',0)
        with self.assertRaisesRegex(ValueError,'ATTEMPT_LIMIT'):self.m.claim('12',0,13)
        for run in range(13,70):self.m.begin_batch(str(run),0)
        with self.assertRaisesRegex(ValueError,'RUN_BUDGET'):self.m.begin_batch('70',0)
    def test_checkpoint_and_uncertain(self):
        b=self.m.claim('10',0,0);p=self.path.with_name('next.db');h=export(self.db,p)
        with self.assertRaisesRegex(ValueError,'CHECKPOINT_PIN'):reopen(p,'0'*64)
        db=reopen(p,h);self.addCleanup(db.close);m=ModelLedger(db)
        with self.assertRaisesRegex(ValueError,'HOST_BUSY'):m.claim('10',1,30)
        m.finish(b,'TIMEOUT',21,False)
        self.assertEqual(m.coverage()[0],'UNCERTAIN')
        with self.assertRaisesRegex(ValueError,'HOST_BUSY'):m.claim('10',1,90)
    def test_gate_and_receipt_negatives(self):
        b=self.m.claim('10',0,0);report=simulated_report(b)
        for g in sorted(GATES):
            with self.subTest(g=g),self.assertRaisesRegex(ValueError,'GATES'):
                case=copy.deepcopy(report);case['gateEvidence'][g]=False;member(b,case)
        for k,value in [('renderedHeading','0'*64),('visibleH1',False),('peakOperations',7),('observations',401),
                        ('terminalOperations',399),('renderedH1Count',2),('runAttempt',2),('job','123'),('score',True),
                        ('binding',dict(b,target=PRODUCTION)),('originalTraceSha256','wrong')]:
            with self.subTest(k=k),self.assertRaises(ValueError):member(b,dict(report,**{k:value}))
        for k,v in [('head','f'*40),('run','999'),('workflowGatesPassed',False),('zipSha256','c'*64),
                    ('jobConclusion','failure'),('namespace','pagebench-staging-cli-ja-font-roles-v2')]:
            with self.subTest(k=k),self.assertRaises(ValueError):member(b,change={k:v})
