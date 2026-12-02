import io, json, sys, unittest, zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import report as n
import campaign as c, store, signed_store
from copy import deepcopy

HEAD='1'*40
RUN='123'
def example(i):
    b=n.binding(i,RUN,HEAD)
    spec=n.ROUTES[str(i)]
    expected=json.loads(c.pinned('plans/headings.json','ad0d042df225bd24527f78c56379d04e37dd9055397314f403b8504d3d4fbf17'))['records'][i]
    return dict(binding=b,settings='e4a216ffab10c3f9bbb8202197b5586edf92523c7ab7ef27d7b92cf7be7d8d84',
        score=78,performance=.78,metrics={k:0 for k in store.METRICS},uaProfile=[300,800,6],
        lighthouse='13.6.0',chrome=c.PROFILE['product'],presentation={'heading':spec['headingSha'],'template':expected['kind'],'locale':'ja'},
        navigation=dict(series=n.SERIES,marker=spec['marker'],viewport='INITIAL_412_823',functional='NOT_VERIFIED_LIVE'),
        markedPrefetch=0,peak=1,externalBytes=256,traceBytes=1024,brokerWaitUs=0,traceSha256='1'*64,logSha256='2'*64,clean=True,
        observations=dict(pauses=1,expected_fonts=0,complete_fonts=0,broker_operations=1,local_images=0,local_terminals=0,
                          local_rendered=0,broker_acks=1,broker_terminals=1,observed_starts=1,rum_refused=0))

class Contract(unittest.TestCase):
    def test_exact_pilot(self):
        for i in n.ROUTES:
            r=example(int(i)); n.validate(r,r['binding'])
            self.assertEqual(r['binding']['profile'],n.SERIES)
            self.assertEqual(r['binding']['browserProfile'],c.PROFILE['series'])
            with self.assertRaises(ValueError): signed_store.validate_report(r,r['binding'])
    def test_method_privacy(self):
        for i in n.ROUTES:
            r=example(int(i)); b=r['binding']
            for k,v in [('functional','MOUNTED'),('marker','UNRELATED'),('input','PRIVATE_FIXTURE'),('viewport','SCROLLED')]:
                bad=deepcopy(r);bad['navigation'][k]=v
                with self.assertRaisesRegex(ValueError,'NAV_WITNESS'):n.validate(bad,b)
            for k in ('navigation','presentation'):
                bad=deepcopy(r);del bad[k]
                with self.assertRaises(ValueError):n.validate(bad,b)
            with self.assertRaisesRegex(ValueError,'NAV_BINDING'):n.validate(r,c.signed_binding(int(i),RUN,HEAD))
    def test_method_conditions(self):
        r=example(196)
        for edits in [dict(clean=False),dict(peak=7),dict(uaProfile=[300,800,5]),dict(lighthouse='13.6.1'),dict(userInput='PRIVATE_FIXTURE')]:
            with self.assertRaises(ValueError):n.validate({**r,**edits},r['binding'])
    def test_release_closed(self):
        with self.assertRaisesRegex(ValueError,'NAV_HEAD'):n.official_rows(b'',{}, {})
    def test_archive_and_retirement(self):
        branch='diag/local-fixture';parent='2'*40;i=196;r=example(i)
        raw=json.dumps(r).encode();sha=store.hash_blob(raw)
        gates=dict.fromkeys(('protocol','dispose','eof','broker','unit','root'),True)
        for key in [None,*gates]:
            g=gates.copy()
            if key:g[key]=False
            cover=dict(plan=c.PLAN,series=n.SERIES,run=RUN,head=HEAD,outcomes=[dict(index=i,state='SCORED_AWAITING_OFFICIAL',report=sha,clean=True,retirement=g)])
            f=io.BytesIO()
            with zipfile.ZipFile(f,'w') as z:
                z.writestr('coverage.json',json.dumps(cover));z.writestr('196-1.json',raw)
            blob=f.getvalue()
            meta=dict(namespace=n.NAMESPACE,repoId=1461221435,attempt=1,repo='sakutakajp/pagebench',ref='refs/heads/'+branch,workflow=c.WORKFLOW,
                      parent=parent,event='push',jobName='staging',gates=['closed4','jit','pilot','publish'],conclusion='success',
                      digest=store.hash_blob(blob),size=len(blob),sha=HEAD,run=RUN,job='1',id='2')
            def read():return store._official_rows(blob,meta,meta,{n.NAMESPACE:(branch,parent,(i,))},n.SERIES,n.binding,n.validate)
            if key:
                with self.assertRaisesRegex(ValueError,'RETIREMENT'):read()
            else:self.assertEqual(read()[0][4],sha)

    def test_publication_namespace_and_failed_archive(self):
        import subprocess
        import release
        head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=n.ROOT,text=True).strip()
        result=example(196)
        result['binding']=n.binding(196,RUN,head)
        raw=json.dumps(result).encode()
        def build(state,members):
            outcome={'index':196,'state':state,'clean':False}
            if state=='SCORED_AWAITING_OFFICIAL':outcome.update(clean=True,report=c.digest(raw),retirement=dict.fromkeys(('protocol','dispose','eof','broker','unit','root'),True))
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w') as z:
                z.writestr('coverage.json',json.dumps(dict(plan=c.PLAN,series=n.SERIES,run=RUN,head=head,outcomes=[outcome])))
                if members:z.writestr('196-1.json',raw)
            blob=buf.getvalue();complete=state=='SCORED_AWAITING_OFFICIAL'
            meta=dict(namespace=n.NAMESPACE,repoId=1461221435,attempt=1,repo='sakutakajp/pagebench',ref='refs/heads/'+release.BRANCH,
                      parent=release.PARENT,event='push',jobName='staging',gates=['closed4','physical196','jit','pilot' if complete else 'pilot-failed','publish'],
                      conclusion='success' if complete else 'failure',workflow=c.WORKFLOW,sha=head,run=RUN,job='2',id='3',digest=c.digest(blob),size=len(blob))
            return blob,meta
        blob,meta=build('SCORED_AWAITING_OFFICIAL',True)
        self.assertEqual(len(n.official_rows(blob,meta,meta.copy())),1)
        with self.assertRaises(ValueError):signed_store.official_rows(blob,meta,meta.copy())
        mislabeled={**meta,'namespace':signed_store.NAMESPACE,'ref':'refs/heads/'+c.BRANCH,'parent':c.PARENT,
                    'gates':['closed4','jit','pilot','publish']}
        with self.assertRaisesRegex(ValueError,'MEMBERS'):signed_store.official_rows(blob,mislabeled,mislabeled.copy())
        for edit in [dict(namespace=signed_store.NAMESPACE),dict(gates=['closed4','jit','pilot','publish'])]:
            altered=meta|edit
            with self.assertRaises(ValueError):n.official_rows(blob,altered,altered.copy())
        blob,meta=build('FAILED',False)
        self.assertEqual(n.official_rows(blob,meta,meta.copy()),[])
        blob,meta=build('FAILED',True)
        with self.assertRaises(ValueError):n.official_rows(blob,meta,meta.copy())

if __name__=='__main__':unittest.main()
