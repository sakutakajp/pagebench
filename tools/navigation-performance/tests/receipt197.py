import copy
import io
import subprocess
import sys
import unittest
from pathlib import Path
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parent))
import reading197
import reading_receipt as r

class Receipt(unittest.TestCase):
    def setUp(self):
        fixture=reading197.Reading()
        fixture.setUp()
        self.head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
        fixture.bind['head']=self.head
        self.packet=dict(audit=fixture.record,reading=fixture.read())
        self.meta=dict(namespace=r.NAMESPACE,repoId=1461221435,repo='sakutakajp/pagebench',attempt=1,event='push',
                       ref='refs/heads/'+r.BRANCH,workflow=r.WORKFLOW,parent=r.PARENT,sha=self.head,
                       jobName='staging',conclusion='success',steps=dict.fromkeys(('native','physical','jit','pilot','publish'),'success'),
                       run=fixture.bind['run'],job='42',id='1234')
    def inputs(self,packet,member=r.MEMBER):
        body=r.data(packet); buf=io.BytesIO()
        with ZipFile(buf,'w') as z:z.writestr(member,body)
        blob=buf.getvalue()
        return blob,self.meta|dict(size=len(blob),digest=r.digest(blob)),r.terminal(packet['reading'],body)
    def test_original_zip_and_terminal(self):
        blob,m,t=self.inputs(self.packet)
        self.assertEqual(r.official(blob,m,t,self.head), self.packet['reading'])
        for key,x in [('namespace','pagebench-staging-sitemap-stable107-v2'),('attempt',True),('sha','0'*40),
                      ('ref','refs/heads/main'),('run','2'),('jobName','build'),('steps',m['steps']|{'physical':'skipped'})]:
            with self.subTest(key=key),self.assertRaises(ValueError):r.official(blob,m|{key:x},t,self.head)
        with self.assertRaises(ValueError):r.official(blob+b'x',m,t,self.head)
        with self.assertRaises(ValueError):r.official(blob,m,t|{'memberSha':'0'*64},self.head)
        with self.assertRaises(ValueError):r.official(*self.inputs(self.packet,'197-1.json'),self.head)
    def test_even_rehashed_false_receipts_fail(self):
        for path,val in [(('reading','verifiedCoverage'),True),(('reading','finalVisual'),'PASS'),(('reading','interaction'),'TESTED'),
                         (('reading','retirement','protocol'),False),(('reading','unitEvidence','clientStatus'),1),
                         (('reading','performanceReading','score'),70),(('audit','binding','index'),198),
                         (('audit','metrics','first-contentful-paint'),0),(('audit','traceBytes'),0)]:
            packet=copy.deepcopy(self.packet)
            target=packet
            for key in path[:-1]:target=target[key]
            target[path[-1]]=val
            with self.subTest(path=path),self.assertRaises(ValueError):r.official(*self.inputs(packet),self.head)

    def test_single_lease_publication(self):
        import os, tempfile
        from contextlib import redirect_stdout
        from unittest.mock import patch
        from types import SimpleNamespace
        from unittest.mock import Mock
        import entry
        producer=SimpleNamespace(service=SimpleNamespace(admission=Mock()),identity=Mock())
        from loading_check import physical_record
        g=dict(**entry.c.IDENTITY,head=self.head,run=self.meta['run'],attempt=1,job='staging',closed=True)
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); gate=physical_record(g)
            with patch.dict(sys.modules,{'native_closed':SimpleNamespace(producer=producer)}),patch.object(entry,'scope'), \
                    patch.object(producer,'identity',return_value=g),patch.object(entry,'trusted_dir',return_value=d), \
                    patch.dict(os.environ,{'GITHUB_TOKEN':'not-forwarded'}),patch.object(subprocess,'run') as launch:
                with self.assertRaises(FileNotFoundError):entry.pilot()
                (d/'closed.json').write_bytes(r.data(gate))
                with self.assertRaises(FileNotFoundError):entry.pilot()
                self.assertFalse((d/'lease-197').exists())
                launch.assert_not_called()
                (d/'jit.json').write_bytes(r.data(dict(gate,issued=int(entry.time.time()*1000))))
                launch.return_value=subprocess.CompletedProcess([],0,r.data(self.packet))
                with redirect_stdout(io.StringIO()) as log:
                    self.assertEqual(entry.pilot(),0)
                self.assertEqual(r.parse(log.getvalue()), r.terminal(self.packet['reading'],r.data(self.packet)))
                argv=launch.call_args.args[0]
                self.assertEqual(argv,['/usr/bin/python3','-I','-B','tools/navigation-performance/entry.py','--page','197'])
                self.assertNotIn('GITHUB_TOKEN',launch.call_args.kwargs['env'])
                self.assertEqual((d/'reports'/r.MEMBER).read_bytes(),r.data(self.packet))
                with self.assertRaises(FileExistsError):entry.pilot()
                launch.assert_called_once()

if __name__=='__main__':unittest.main()
