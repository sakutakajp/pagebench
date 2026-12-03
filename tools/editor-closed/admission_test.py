from pathlib import Path
import json,os,shutil,subprocess,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import lane
import native_closed

class Controls(unittest.TestCase):
    def test_admission(self):
        svc=native_closed.producer.service
        lane.scope(svc)
        head=svc.git('rev-parse','HEAD');ref='refs/heads/'+lane.BRANCH
        event=dict(ref=ref,created=True,forced=False,deleted=False,before='0'*40,after=head,
            repository=dict(id=1461221435,full_name='sakutakajp/pagebench'),head_commit=dict(id=head,message=lane.SUBJECT))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'event'
            env=dict(GITHUB_SHA=head,GITHUB_REPOSITORY='sakutakajp/pagebench',GITHUB_REF=ref,GITHUB_JOB='staging',
                GITHUB_ACTIONS='true',GITHUB_RUN_ATTEMPT='1',GITHUB_EVENT_NAME='push',GITHUB_EVENT_PATH=str(path),
                RUNNER_OS='Linux',RUNNER_ARCH='X64',PB_HOSTED='github-hosted')
            for changes,overrides in [({},{}),({'created':False},{}),({'forced':True},{}),({'deleted':True},{}),
                ({'after':'0'*40},{}),({'repository':{'id':1}},{}),({'ref':ref+'x'},{}),
                ({},{'GITHUB_EVENT_NAME':'workflow_dispatch'}),({},{'GITHUB_RUN_ATTEMPT':'2'})]:
                with self.subTest(changes=changes,overrides=overrides),patch.dict(os.environ,env|overrides,clear=True):
                    path.write_text(json.dumps(event|changes))
                    if changes or overrides:
                        with self.assertRaises(Exception):svc.admission()
                    else:
                        svc.admission()
                        # Run the real process entry with the exact modeled event and absent native
                        # receipt. It must stop before it constructs a browser or a fixture broker.
                        env2=env|dict(PATH='/usr/bin:/bin',RUNNER_TEMP=tmp,GITHUB_RUN_ID='1234')
                        result=subprocess.run(['/usr/bin/python3','-IB',str(lane.HERE/'lane.py'),'--matrix'],
                            env=env2,capture_output=True,timeout=15)
                        self.assertEqual((result.returncode,result.stdout,result.stderr),(1,b'reference/CLOSED\n',b''))
                        self.assertFalse((Path(tmp)/'pagebench-staging-1234').exists())
    def test_bound_memory_channel(self):
        import base64,hashlib
        doc=lane.c.target(49)['target']
        for refuse in (False,True):
            with subprocess.Popen([shutil.which('node'),str(lane.HERE/'memory.mjs'),'paint'],
                    cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C'},stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as child:
                import os
                pending=bytearray()
                def receive():
                    while 0 not in pending:
                        chunk=os.read(child.stdout.fileno(),65536)
                        self.assertTrue(chunk);pending.extend(chunk)
                        self.assertLess(len(pending),7_000_000)
                    at=pending.index(0);data=bytes(pending[:at]);del pending[:at+1]
                    return json.loads(data)
                def send(obj):
                    child.stdin.write(json.dumps(obj).encode()+b'\n');child.stdin.flush()
                self.assertEqual(receive(),{'ready':True})
                send(dict(op='bind',session='s',frame='f',loader='l',witness='OTHER_FETCH'))
                for kind,url in [('Document',doc),('Script',doc.split('/ja/')[0]+'/_nuxt/fixture.js'),
                                 ('Font',doc.split('/ja/')[0]+'/font/NotoSansJP-Regular.otf')]:
                    if refuse and kind=='Font':url+='?bad'
                    req=dict(url=url,method='GET',headers={})
                    send(dict(op='pair',start=dict(sessionId='s',params=dict(requestId=kind,frameId='f',
                        loaderId='l',documentURL=doc,type=kind,request=req)),pause=dict(sessionId='s',
                        params=dict(networkId=kind,requestId='h'+kind,frameId='f',resourceType=kind,request=req))))
                    packet=receive()
                    if refuse and kind=='Font':
                        self.assertIn('error',packet);self.assertNotIn('body',packet);break
                    self.assertEqual(packet.get('responseCode'),200)
                    if kind=='Font':
                        raw=base64.b64decode(packet['body'],validate=True)
                        self.assertEqual((packet['mime'],packet['bytes'],len(raw),hashlib.sha256(raw).hexdigest()),
                                         ('font/otf',4548208,4548208,lane.FONT_SHA))
                    release=dict(op='release',handle='h'+kind,network=kind)
                    if kind=='Script':release['completedScript']=True
                    send(release)
                if not refuse:
                    send(dict(op='close'));self.assertEqual(receive()['ops'],3)
                child.stdin.close();self.assertEqual(child.wait(timeout=8),int(refuse))
    def test_only_closed_cases(self):
        for args in (['--jit'],['--page','49'],['--publish'],['--memory','48','paint'],['--memory','49','anything']):
            self.assertEqual(lane.main(args,None),1)
    def test_refusals_do_not_pass_as_positive(self):
        with tempfile.TemporaryFile() as out:
            def valid(name,base):
                if name=='reference':return {'w':206,'h':412,'bins':[110]*108}
                if name in ('hidden','duplicate'):return {'reject':'HIDDEN' if name=='hidden' else 'COUNT'}
                return {'w':206,'h':412,'match':name=='paint'}
            with patch.object(lane,'child',valid):self.assertEqual(lane.run(out.fileno()),0)
            for case in lane.CASES[1:]:
                def wrong(name,base):
                    if name!=case:return valid(name,base)
                    return {'w':206,'h':412,'match':name!='paint'}
                with self.subTest(case=case),patch.object(lane,'child',wrong),self.assertRaisesRegex(Exception,'VERDICT'):
                    lane.run(out.fileno())
if __name__=='__main__':unittest.main()
