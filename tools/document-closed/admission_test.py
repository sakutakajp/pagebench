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
                        self.assertEqual((result.returncode,result.stdout,result.stderr),(1,b'197/flow/CLOSED\n',b''))
                        for index in lane.ORDER:
                            result=subprocess.run(['/usr/bin/python3','-IB',str(lane.HERE/'lane.py'),'--memory',str(index),'flow'],
                                env=env2,input=b'[null,null]',capture_output=True,timeout=15)
                            self.assertEqual((result.returncode,result.stdout,result.stderr),(1,b'CLOSED\n',b''))
                        self.assertFalse((Path(tmp)/'pagebench-staging-1234').exists())

    def test_serial_matrix(self):
        calls=[];pauses=[];published=[]
        normal=dict(width=206,height=412,boxes=[[16,10,80,30],[16,120,55,28],[16,52,200,60],[16,165,75,22]],masks=[s*64 for s in 'abcd'])
        def case(index,name,boxes,baseline):
            calls.append((index,name))
            if name=='reference':self.assertEqual(boxes,normal['boxes'])
            if name in ('pattern','blank','wrong','lostInput','lostMethod'):self.assertEqual(baseline['masks'],normal['masks'])
            if name in ('error','input'):return {'rejected':True}
            if name=='blank':return normal|{'masks':[None]*4}
            changes={'wrong':'efcd','pattern':'efgh','lostInput':'abed','lostMethod':'abce'}
            if name in changes:return normal|{'masks':[s*64 for s in changes[name]]}
            return normal.copy()
        self.assertEqual(lane.run(case,lambda i,*_:published.append(i),pauses.append),0)
        self.assertEqual(len(calls),22)
        self.assertEqual(pauses,[5]*4)
        self.assertEqual(published,list(lane.ORDER))
        def bad(i,n,b,v):
            r=case(i,n,b,v)
            return normal if i==200 and n=='wrong' else r
        calls.clear()
        with self.assertRaisesRegex(ValueError,'WRONG_TEXT'):lane.run(bad,lambda *_:None,lambda _:None)
        self.assertEqual(calls[-1],(200,'wrong'))

    def test_memory_broker_wrong_bind(self):
        with tempfile.TemporaryFile() as registration:
            registration.write(b'null');registration.seek(0)
            fd=registration.fileno()
            event={'op':'bind','frame':'f','loader':'l','session':'s','witness':'STRICT'}
            r=subprocess.run([shutil.which('node'),str(lane.HERE/'memory.mjs'),'197','flow'],
                env={'REGISTER_FD':str(fd),'PATH':'/usr/bin:/bin'},pass_fds=(fd,),
                input=(json.dumps(event)+'\n').encode(),capture_output=True,timeout=10)
            self.assertEqual(r.returncode,1)
            rows=[json.loads(item) for item in r.stdout.split(b'\0') if item]
            self.assertEqual([rows[0],rows[1]['error']],[{'ready':True},'JS_WITNESS'])
            self.assertEqual(len(rows),2);self.assertNotIn('body',rows[1])

    def test_closed_entry(self):
        for arg in ('--page','--jit','--pilot','--publish','--dispatch','--inspect-page','--sealed-broker'):
            self.assertEqual(lane.main([arg],None),1)
        for i in (196,199,208):
            self.assertEqual(lane.main(['--memory',str(i),'flow'],None),1)
        for b in ([],[True]*4,[[0,0,10,10],[0,0,float('inf'),10]],[[410,0,20,20]]*2):
            self.assertFalse(lane.valid_boxes(b))

if __name__=='__main__':unittest.main()
