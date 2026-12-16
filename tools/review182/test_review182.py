"""Closed integration tests. Only local Git objects, fixture metadata and a sealed broker."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import hashlib
import json
import os
import subprocess
import sys
import time
import unittest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import gate
import local182
import operator182
import policy as p
import receive182
import source


def stamp(n):
    return datetime.fromtimestamp(n,timezone.utc).isoformat().replace('+00:00','Z')


def cmd(args,where,**kw):
    return subprocess.check_output(args,cwd=where,stderr=subprocess.PIPE,**kw)


def bootstrap(payload_repo):
    with TemporaryDirectory() as tmp:
        home=Path(tmp)
        control=home/'control'
        worker=home/'worker'
        operator=HERE.parents[1]
        cmd(['git','clone','--quiet','--shared',str(operator),str(control)],home)
        reviewed=cmd(['git','rev-parse','HEAD'],control,text=True).strip()
        cmd(['git','init','--quiet',str(worker)],home)
        cmd(['git','fetch','--quiet','--no-tags','--depth=1',str(payload_repo),source.BASE],worker)
        cmd(['git','checkout','--quiet','--detach',source.BASE],worker)
        assert cmd(['git','rev-parse','--is-shallow-repository'],worker,text=True).strip()=='true'
        source_file=str(control/'tools/review182/source.py')
        cmd([sys.executable,'-IB',source_file,'restore'],worker)
        modules=payload_repo/'tools/lighthouse-once/node_modules'
        if not modules.is_dir():
            raise ValueError('LOCAL_FIXED_DEPENDENCIES_REQUIRED')
        dest=worker/'tools/lighthouse-once/node_modules'
        dest.mkdir()
        cmd(['cp','-as',str(modules)+'/.',str(dest)],worker)
        return subprocess.run([sys.executable,'-IB',str(control/'tools/review182/test_review182.py'),'--fixture'],
                              cwd=worker).returncode


class Fixture:
    def __init__(self,now,head,pr_head):
        self.now=now
        self.run=1234567
        self.head=head
        self.pr=23
        self.job=2727
        self.art=2323
        self.sent=0
        self.fail=False
        self.rows={}
        repo=dict(id=p.REPO_ID,full_name=p.REPO)
        self.note=p.reservation(head)
        self.rows['git/commits/'+head]=dict(sha=head,tree=dict(sha=self.note['controlTree']))
        self.branch=p.BRANCH_PREFIX+head
        self.rows['git/ref/heads/main']=dict(ref='refs/heads/main',object=dict(type='commit',sha=p.BASE))
        for name in p.OLD:self.rows['git/ref/heads/'+name]=None
        for prefix in ('heads/claims/sitemap-campaign-v1/','tags/pagebench-claims/ja-stable107-179-first','tags/pagebench-claims/ja-stable107-198-first','tags/pagebench-claims/ja-stable107-202-first','tags/pagebench-claims/ja-stable107-182-first','tags/pagebench-claims/ja-stable107-180-first','tags/pagebench-claims/ja-stable107-181-first','heads/control/sitemap-campaign-v1'):
            self.rows['git/matching-refs/'+prefix]=[]
        self.row=dict(id=self.run,repository=repo,head_repository=repo,workflow_id=p.WORKFLOW,path=p.PATH,
                      head_sha=head,head_branch=self.branch,event='push',run_attempt=1,run_number=43,
                      actor={'id':p.OWNER},triggering_actor={'id':p.OWNER},status='in_progress',
                      display_title='Pagebench v3 serial 62-63-64 '+self.note['head'],created_at=stamp(now-10))
        self.priors=[dict(self.row,id=run,head_sha=head,head_branch=prefix+head,
                          run_number=number,status='completed',conclusion='success' if run in (48266483568,48278909343,48290955080,48529154355,49787229742,49791162847,49795390520,49799803380,49804524143,49808588135,49817499178) else 'failure') for run,head,number,prefix in p.PRIOR_RUNS]
        for run,release,_,aid,digest in p.PILOTS:
            self.rows[f'actions/runs/{run}/artifacts?per_page=100']=dict(total_count=1,artifacts=[
                dict(id=aid,digest='sha256:'+digest,name='pagebench-staging-speed213-v3',expired=False,
                     workflow_run=dict(id=run,head_sha=release['head']))])
        for i,release,items in p.SERIAL:
            self.rows[f'actions/runs/{i}/artifacts?per_page=100']=dict(total_count=len(items),artifacts=[
                 dict(id=aid,digest='sha256:'+digest,name='pagebench-staging-speed213-v3-'+str(ix),
                      expired=False,workflow_run=dict(id=i,head_sha=release['head'])) for ix,aid,digest in items])
        self.rows['actions/runs/49813408734/attempts/1/jobs?per_page=100']=dict(total_count=1,jobs=[
            dict(id=153476221883,run_id=49813408734,run_attempt=1,head_sha=p.PRECHECK_41['head'],name='staging',
                 status='completed',conclusion='failure',steps=[dict(name=k,conclusion=v) for k,v in p.PRIOR_STEPS_41])])
        self.rows['actions/runs/49813408734/artifacts?per_page=100']=dict(total_count=0,artifacts=[])
        self.rows['git/commits/'+p.PRECHECK_41['head']]=dict(tree=dict(sha=p.PRECHECK_41['tree']))
        for prior in self.priors:self.rows[f"actions/runs/{prior['id']}"]=prior
        self.rows[f'actions/runs/{self.run}']=self.row
        self.rows[f'actions/workflows/{p.WORKFLOW}']=dict(id=p.WORKFLOW,path=p.PATH,state='active')
        self.rows['actions/runs?head_sha='+head+'&per_page=100']=dict(total_count=0,workflow_runs=[])
        self.active(False)

    def active(self,started):
        for branch in (p.OLD[0],p.WAIT32,p.ORDERED_31,p.QUEUE_25,p.INK,p.CURRENT_24,p.PAINT_23,p.PAIR_22,p.HISTORY_21,p.HISTORY_FIRST,p.NAV_FIRST,p.AXES_FIRST,p.INPUT_PAINT,p.PILLOW,p.FIRST_CROP,p.KANA,p.PREVIOUS_POINT,p.PREVIOUS_VIEWPORT,p.PREVIOUS_198,p.NOTICE,p.OBS_REGEXP,p.DIAGNOSTIC,p.REGEXP,p.COIN,p.DICE,p.LEGACY):
            self.rows['git/matching-refs/heads/'+branch]=[
                dict(ref='refs/heads/'+prefix+head,object=dict(type='commit',sha=head)) for _,head,_,prefix in p.PRIOR_RUNS if prefix==branch+'/fixed-']
        if started:
            self.rows['git/matching-refs/heads/'+p.OLD[0]].append(dict(ref=self.note['ref'],object=dict(type='commit',sha=self.head)))
        runs=[dict(id=i,run_attempt=1,status='completed') for i in p.SPENT]
        selected=[self.row] if started else []
        self.rows['actions/runs?created=%3E%3D'+p.START+'&per_page=100']=dict(total_count=len(runs+selected),workflow_runs=runs+selected)
        self.rows[f'actions/workflows/{p.WORKFLOW}/runs?per_page=100']=dict(total_count=len(selected)+len(self.priors),workflow_runs=selected+self.priors)

    def __call__(self,key):
        return self.rows[key]

    def push(self,note):
        assert note==self.note
        self.sent+=1
        if self.fail:raise TimeoutError()


class Checks(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d=Path(self.tmp.name)
        self.now=int(time.time())
        head=cmd(['git','rev-parse','HEAD'],HERE,text=True).strip()
        pr_head=None
        self.a=Fixture(self.now,head,pr_head)
        self.env=dict(PATH=os.environ['PATH'],LANG='C',RUNNER_TEMP=str(self.d),GITHUB_RUN_ID=str(self.a.run),
            GITHUB_SHA=head,GITHUB_REPOSITORY=p.REPO,GITHUB_REF=self.a.note['ref'],GITHUB_EVENT_NAME='push',
            GITHUB_RUN_ATTEMPT='1',GITHUB_ACTIONS='true',GITHUB_JOB='staging',PB_HOSTED='github-hosted',RUNNER_OS='Linux',
            RUNNER_ARCH='X64',GITHUB_EVENT_PATH=str(self.d/'event'),GITHUB_REF_PROTECTED='true',
            GITHUB_WORKFLOW_SHA=head,GITHUB_WORKFLOW_REF=p.REPO+'/'+p.PATH+'@'+self.a.note['ref'])
        self.event=dict(ref=self.a.note['ref'],repository=dict(id=p.REPO_ID,full_name=p.REPO,default_branch='main'),
                        sender={'id':p.OWNER},created=True,deleted=False,forced=False,before='0'*40,after=head,head_commit={'id':head})
        (self.d/'event').write_bytes(p.canonical(self.event))
        self.a.active(True)
        n=self.a.note
        self.ready=self.d/'serial-11-ready.json'
        policy=p.contract(n)
        synthetic=p.canonical(dict(approval=hashlib.sha256(p.canonical(policy)).hexdigest(),slot=10,
            issued=self.now-15,expires=n['until'],release=policy['releases'][10],
            members=[[i,hashlib.sha256(u.encode()).hexdigest(),1] for i,u in p.ROUTES]))
        (self.d/'serial-11-ticket.json').write_bytes(synthetic)
        self.ready.write_bytes(p.canonical(dict(ticket=hashlib.sha256(synthetic).hexdigest(),reservation=n,verifiedDeployment=n['build'],verifiedSchema=n['schema'],
                  independentReader=True,priorVerified=[52,54,56,58,59,61,164,165,166,167,168,169,170,171],available=n['budgetBefore'])))

    def step(self,mode):
        gate.stage(self.a,self.env,mode,self.now)

    def test_worker_and_sealed_native_page_entry(self):
        source.source_check(False)
        source.activate()
        self.addCleanup(cmd,['git','restore','--staged','--worktree','.'],Path.cwd())
        self.step('prepare')
        with self.assertRaises(FileExistsError):self.step('prepare')
        # The real pilot CLI must hold before it can create leases or open the broker.
        before=subprocess.run(['/usr/bin/python3','-I','-B','tools/sitemap-series/runner.py','--pilot'],
                              env=self.env,capture_output=True,timeout=10)
        self.assertNotEqual(before.returncode,0)
        self.assertFalse(list(self.d.rglob('lease-*')))
        with self.assertRaises(FileNotFoundError):self.step('admit')
        folder=self.d/f'pagebench-staging-{self.a.run}'
        folder.mkdir()
        proof=dict(run=str(self.a.run),head=self.a.head,attempt=1,job='staging',closed=True,profile=p.SERIES,
                   product='Chrome/158.0.8127.107',binary=p.BINARY,pairWitness='OTHER_FETCH',
                   inlineControl='CLOSED_JA_FONT_ROLES_AND_ENDPOINT')
        (folder/'closed.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'NATIVE_CLOSED'):self.step('admit')
        (folder/'closed.json').write_bytes(p.canonical(proof))
        with patch.dict(self.a.rows,{'git/ref/heads/'+p.OLD[0]:{'ref':'unexpected'}}),self.assertRaisesRegex(ValueError,'OLD_REF'):
            self.step('admit')
        with self.assertRaises(FileNotFoundError):self.step('admit')
        expected=gate.EXPECTED_GATE
        history=dict(head=self.a.head,run=self.a.run,attempt=1,closed=True,sandboxProbe=True,passed=True,retired=5,expected=expected,
                     cases={k:dict(classification=v if k not in ("RELOAD","OTHER_URL") else "HOLD_ATTEMPT_BINDING",committedPair=v if k in ("RELOAD","OTHER_URL") else None,
                     evidence=dict(sameFrame=True,sameLoader=False,docResponses=2,frameCommits=2,sameDocument=0),singleDocument=k in ("CONTROL","REPLACE","PUSH"),
                     secondDocumentRejected=k in ("RELOAD","OTHER_URL"),retirement=dict(unitExit="CLEAN",unitCollected=True,rootRemoved=True))
                     for k,v in expected.items()})
        from acceptance import CURRENT
        history['current']={k:dict(label=v,collected=True) for k,v in CURRENT.items()}
        history_file=self.d/'history-closed-summary.json'
        for obj,field,bad in ((history['current']['MOVE'],'collected',False),(history['current']['WHITE'],'label','CURRENT_INK'),(history,'head','0'*40),(history,'run',0),(history,'passed',False),
                              (history['cases']['OTHER_URL'],'secondDocumentRejected',False),
                              (history['cases']['OTHER_URL']['retirement'],'unitExit','FAILURE'),
                              (history['cases']['PUSH']['retirement'],'rootRemoved',False)):
            with patch.dict(obj,{field:bad}):
                history_file.write_bytes(p.canonical(history))
                with self.assertRaisesRegex(ValueError,'HISTORY_PROOF'):self.step('admit')
                self.assertFalse((folder/'jit.json').exists())
        history_file.write_bytes(p.canonical(history))
        self.step('admit')
        with self.assertRaises(FileExistsError):self.step('admit')
        sys.path.insert(0,str(Path.cwd()/'tools/sitemap-series'))
        import campaign
        (folder/'consumed').write_text('1')
        from serial_proof import make_lease
        (folder/'lease-62').write_bytes(p.canonical(make_lease(62,campaign.signed_binding(62,str(self.a.run),self.a.head),self.now)))
        def page(i,extra=None):
            env=dict(self.env,PB_SEALED_OWNER_CHECK='1',**(extra or {}))
            return subprocess.run(['/usr/bin/python3','-I','-B','tools/sitemap-series/runner.py','--page',str(i)],
                                  env=env,capture_output=True,timeout=12)
        lease=make_lease(63,campaign.signed_binding(63,str(self.a.run),self.a.head),self.now)
        (folder/'lease-63').write_bytes(p.canonical(lease))
        self.assertNotEqual(page(63).returncode,0)
        self.assertNotEqual(page(166).returncode,0)
        self.assertNotEqual(page(179).returncode,0)
        self.assertNotEqual(page(181).returncode,0)
        self.assertNotEqual(page(182).returncode,0)
        self.assertNotEqual(page(180).returncode,0)
        self.assertNotEqual(page(62,{'GH_TOKEN':'fixture'}).returncode,0)
        grant=local182.note_path(self.env,self.a.run,'admit')
        original=grant.read_bytes()
        for field,bad in [('page',182),('pages',list(reversed(self.a.note['pages']))),('pages',[dict(x,url=x['url']+'?x') for x in self.a.note['pages']]),('controlTree','1'*40),('workerTree','2'*40),
                          ('profileDigest','3'*64),('manifest','4'*64),('plan','5'*64),('until',self.now-1)]:
            grant.write_bytes(p.canonical(dict(json.loads(original),**{field:bad})))
            self.assertNotEqual(page(62).returncode,0)
            self.assertFalse((folder/'consumed-62').exists())
        grant.write_bytes(original)
        actual=page(62)
        self.assertEqual((actual.returncode,json.loads(actual.stdout)),(0,dict(index=62,sealed=True,operations=0)))
        self.assertNotEqual(page(62).returncode,0)

        import serial_proof,unit_evidence
        unit=unit_evidence.public(dict(primary='CLEAN',serviceResult='success',mainCode='EXITED',mainStatus=0,clientStatus=0,waitTimedOut=False,serviceFailure=False,timeoutResult=False))
        outcome=dict(index=62,state='FAILED',first='RENDER_WITNESS',denialCount=0,projectedCount=0,clean=True,
            unitEvidence=unit,retirement=dict.fromkeys(('protocol','dispose','eof','broker','unit','root'),True))
        for bad in (dict(denialCount=1),dict(first='BUILD_MISMATCH'),dict(clean=False),dict(retirement={}),dict(state='UNCERTAIN')):
            self.assertFalse(serial_proof.allowed(dict(outcome,**bad)))
        (folder/'reports').mkdir()
        g=dict(run=str(self.a.run),head=self.a.head)
        serial_proof.checkpoint(folder,g,62,outcome)
        self.assertNotEqual(page(63).returncode,0)
        time.sleep(5)
        actual=page(63)
        self.assertEqual((actual.returncode,json.loads(actual.stdout)),(0,dict(index=63,sealed=True,operations=0)))
        self.assertNotEqual(page(63).returncode,0)

        lease=make_lease(64,campaign.signed_binding(64,str(self.a.run),self.a.head),int(time.time()))
        (folder/'lease-64').write_bytes(p.canonical(lease))
        self.assertNotEqual(page(64).returncode,0)
        serial_proof.checkpoint(folder,g,63,dict(outcome,index=63))
        time.sleep(5)
        actual=page(64)
        self.assertEqual((actual.returncode,json.loads(actual.stdout)),(0,dict(index=64,sealed=True,operations=0)))
        self.assertNotEqual(page(64).returncode,0)

    def test_exact_push_and_reserved_ref(self):
        key='git/matching-refs/heads/'+p.OLD[0]
        for rows in ([],[dict(ref='refs/heads/main',object=dict(type='commit',sha=self.a.head))],
                     self.a.rows[key]*2,[dict(ref=self.a.note['ref'],object=dict(type='tag',sha=self.a.head))]):
            with patch.dict(self.a.rows,{key:rows}),self.assertRaises(ValueError):self.step('prepare')
        for changes in ({'forced':True},{'created':False},{'deleted':True},{'before':self.a.head},
                        {'after':'0'*40},{'sender':{'id':0}}):
            with patch.dict(self.event,changes):
                (self.d/'event').write_bytes(p.canonical(self.event))
                with self.assertRaises(ValueError):self.step('prepare')

    def test_remote_git_ref_exclusion(self):
        remote=self.d/'remote.git'
        cmd(['git','init','--bare','-q',str(remote)],self.d)
        cmd(['git','config','receive.autogc','false'],remote)
        old='refs/heads/'+p.OLD[0]
        def push(ref):return subprocess.run(['git','push','--quiet',str(remote),self.a.head+':'+ref],cwd=HERE,capture_output=True).returncode
        self.assertEqual(push(self.a.note['ref']),0)
        self.assertNotEqual(push(old),0)
        cmd(['git','--git-dir',str(remote),'update-ref','-d',self.a.note['ref']],self.d)
        self.assertEqual(push(old),0)
        self.assertNotEqual(push(self.a.note['ref']),0)

    def test_origin_request_rerun_or_different_page(self):
        for change in ({'run_number':1},{'run_number':2},{'run_number':3},{'run_number':4},{'run_number':5},{'run_number':6},{'run_number':7},{'run_number':8},{'run_attempt':2},{'id':1},{'head_sha':'1'*40},{'head_branch':'fork'},
                       {'triggering_actor':{'id':987}},{'event':'workflow_dispatch'},{'status':'completed'},{'display_title':'other'}):
            with patch.dict(self.a.row,change),self.assertRaises(ValueError):self.step('prepare')
        for change in ({'GITHUB_REF':'refs/heads/main'},{'GITHUB_EVENT_NAME':'pull_request'},{'PB_HOSTED':'self-hosted'}):
            with patch.dict(self.env,change),self.assertRaises(ValueError):self.step('prepare')
        self.event['ref']='refs/heads/other'
        (self.d/'event').write_bytes(p.canonical(self.event))
        with self.assertRaises(ValueError):self.step('prepare')

    def test_legacy_or_uncertain_allocation(self):
        for name in p.OLD:
            with patch.dict(self.a.rows,{'git/ref/heads/'+name:{}}),self.assertRaisesRegex(ValueError,'OLD_REF'):self.step('prepare')
        for k in list(self.a.rows):
            if k.startswith(('git/matching-refs/heads/claims/','git/matching-refs/tags/pagebench-claims/')):
                with patch.dict(self.a.rows,{k:[{}]}),self.assertRaisesRegex(ValueError,'OLD_RESERVATION'):self.step('prepare')
        history=self.a.rows['actions/runs?created=%3E%3D'+p.START+'&per_page=100']
        for change in ({'total_count':100},{'workflow_runs':[]}):
            with patch.dict(history,change),self.assertRaises(ValueError):self.step('prepare')

    def test_prior_attempt_is_terminal_and_bound(self):
        for change in ({'head_sha':'0'*40},{'head_branch':'other'},{'status':'in_progress'},
                       {'conclusion':'cancelled'},{'run_attempt':2},{'id':1}):
            for prior in self.a.priors:
                with patch.dict(prior,change),self.assertRaisesRegex(ValueError,'PRIOR_RUN'):
                    self.step('prepare')
        with self.assertRaisesRegex(ValueError,'HEAD'):
            p.reservation(p.PRIOR_RUNS[0][1])

    def test_unstarted(self):
        j=self.a.rows['actions/runs/49813408734/attempts/1/jobs?per_page=100']['jobs'][0]
        for i in range(25,32):
            with patch.dict(j['steps'][i],conclusion='success'),self.assertRaisesRegex(ValueError,'PRIOR_NOT_SKIPPED'):
                self.step('prepare')
        for change in (dict(id=1),dict(head_sha='1'*40),dict(run_attempt=2),dict(conclusion='cancelled')):
            with patch.dict(j,change),self.assertRaisesRegex(ValueError,'PRIOR_NOT_SKIPPED'):
                self.step('prepare')
        with patch.dict(self.a.rows['actions/runs/49813408734/artifacts?per_page=100'],total_count=1,artifacts=[{}]),self.assertRaisesRegex(ValueError,'PRIOR_ARCHIVE'):
            self.step('prepare')

    def test_readiness_and_approval(self):
        self.a.active(False)
        for now in (self.a.note['validFrom']-1,self.a.note['until']):
            with self.assertRaises(ValueError):operator182.preflight(self.a,self.a.head,now)
        token=self.d/'serial-11-ticket.json'
        original_token=token.read_bytes()
        for field,bad in [('members',[]),('slot',0),('approval','0'*64),('issued',self.now+1),
                          ('release',dict(p.contract(self.a.note)['releases'][10],tree='1'*40))]:
            token.write_bytes(p.canonical(dict(json.loads(original_token),**{field:bad})))
            with self.assertRaisesRegex(ValueError,'PILOT_TICKET'):
                operator182.send_once(self.a,self.a.head,self.d,self.a.push,lambda:self.now)
        token.write_bytes(original_token)
        original=json.loads(self.ready.read_bytes())
        for k,v in [('verifiedDeployment','0'*40),('verifiedSchema','0'*64),('independentReader',False),
                    ('reservation',dict(self.a.note,page=182)),('available',0)]:
            self.ready.write_bytes(p.canonical(dict(original,**{k:v})))
            with self.assertRaisesRegex(ValueError,'PILOT_NOT_READY'):
                operator182.send_once(self.a,self.a.head,self.d,self.a.push,lambda:self.now)
        self.ready.unlink()
        with self.assertRaises(FileNotFoundError):operator182.send_once(self.a,self.a.head,self.d,self.a.push,lambda:self.now)
        self.assertFalse(list(self.d.glob('*-sent.json')))
        self.assertEqual(self.a.sent,0)

    def test_immutable_worker_and_remote_tree(self):
        self.a.rows['git/commits/'+self.a.head]['tree']['sha']='f'*40
        with self.assertRaisesRegex(ValueError,'OFFICIAL_TREE'):self.step('prepare')
        with self.assertRaisesRegex(ValueError,'SOURCE_TREE'):source.source_check(True)
        source.activate()
        self.addCleanup(cmd,['git','restore','--staged','--worktree','.'],Path.cwd())
        p.bind_worker(self.a.note)
        with self.assertRaises(ValueError):p.bind_worker(dict(self.a.note,url='https://staging.hirameki.dev/'))
        with self.assertRaises(ValueError):p.bind_worker(dict(self.a.note,page=182))
        cmd(['git','restore','--staged','tools/sitemap-series/campaign.py'],Path.cwd())
        with self.assertRaisesRegex(ValueError,'SOURCE_TREE'):p.bind_worker(self.a.note)

    def test_single_send_in_race(self):
        self.a.active(False)
        def submit(i):
            try:
                operator182.send_once(self.a,self.a.head,self.d,self.a.push,lambda:self.now)
                return 1
            except FileExistsError:return 0
        with ThreadPoolExecutor(4) as pool:self.assertEqual(sum(pool.map(submit,range(8))),1)
        self.assertEqual(self.a.sent,1)

    def test_uncertain_send_is_never_repeated(self):
        self.a.active(False);self.a.fail=True
        with self.assertRaises(TimeoutError):operator182.send_once(self.a,self.a.head,self.d,self.a.push,lambda:self.now)
        with self.assertRaises(FileExistsError):operator182.send_once(self.a,self.a.head,self.d,self.a.push,lambda:self.now)
        self.assertEqual(self.a.sent,1)

    def test_resolution_never_resends(self):
        a=self.a
        k=f'actions/workflows/{p.WORKFLOW}/runs?event=push&head_sha='+a.head+'&per_page=100'
        a.rows[k]=dict(total_count=1,workflow_runs=[a.row])
        self.assertEqual(operator182.resolve(a,a.note,self.now)['run'],a.run)
        for rows in ([],[a.row,a.row]):
            with patch.dict(a.rows,{k:dict(total_count=len(rows),workflow_runs=rows)}),self.assertRaises(ValueError):
                operator182.resolve(a,a.note,self.now)
        self.assertEqual(a.sent,0)

    def test_source_integrity_and_workflow_selection(self):
        f=Path('tools/sitemap-series/runner.py')
        original=f.read_bytes()
        try:
            f.write_bytes(original+b'\n')
            with self.assertRaisesRegex(ValueError,'SOURCE_DIRTY'):source.source_check(False)
        finally:f.write_bytes(original)
        projection=(HERE.parents[1]/p.PATH).read_text()
        old=Path('.github/workflows/sitemap-bound-pilot-once-20261201.yml').read_text()
        controls='      - name: Prepare signed fixed browser'
        self.assertEqual(projection.split(controls)[1].split('      - name: Attach the reviewed admission')[0],
                         old.split(controls)[1].split('      - id: native')[0].replace(
                            'working-directory: tools/lighthouse-once','working-directory: worker/tools/lighthouse-once'))
        self.assertEqual(projection.split('on:\n',1)[1].split('permissions:',1)[0],
                         "  push:\n    branches: ['"+p.BRANCH_PREFIX+"*']\n")
        self.assertNotIn('secrets.',projection)
        self.assertEqual(projection.count('persist-credentials: false'),2)

    def test_document_gate_preserves_cleanup(self):
        source.activate()
        self.addCleanup(cmd,['git','restore','--staged','--worktree','.'],Path.cwd())
        sys.path.insert(0,str(Path.cwd()/'tools/sitemap-series'))
        from types import SimpleNamespace
        import runner
        row=dict.fromkeys(('inside_boundary','page_bound','rendered','documentCaptured','trace_closed',
                           'clean_protocol','unit_collected','root_removed','source_closed','source_removed'),True)
        row.update(unit_exit='CLEAN',binary=p.BINARY,chrome='Chrome/158.0.8127.107',trace_bytes=8,
            paths=dict(fixed=0,redacted=0,missing=0),cdp_denied=0,reads=1,
            shutdown=dict.fromkeys(('disposeAck','contextsEmpty','inventoryEmpty','rootSelf','ack','eof'),True),
            producer=dict(scoreInputState='RESTORED_AFTER_EOF',brokerClosed=True,denials=[],http=1,ack=1,finished=1,peak=1))
        worker=SimpleNamespace(expected_binary=p.BINARY,refused=lambda:0,rum_ok=lambda:True)
        self.assertEqual(runner.proof(row,worker),0)
        for obj,key,value in [(row,'documentCaptured',False),(row,'unit_collected',False),(row,'root_removed',False),
                (row['shutdown'],'eof',False),(row['producer'],'denials',['STOP']),(row['producer'],'ack',0)]:
            with patch.dict(obj,{key:value}),self.assertRaises(ValueError):
                runner.proof(row,worker)

    def test_scoped_history(self):
        source.activate()
        self.addCleanup(cmd,['git','restore','--staged','--worktree','.'],Path.cwd())
        sys.path.insert(0,str(Path.cwd()/'tools/sitemap-series'))
        import resume
        old=resume.history()
        with self.assertRaisesRegex(ValueError,'BATCH_SCOPE'):resume.select(old,(62, 63, 64))
        same=p.series_history(self.a.note,old,str(self.a.run))
        self.assertEqual(resume.select(same,(62, 63, 64),str(self.a.run)),(62, 63, 64))
        for i in (52,54,56,58,59,61,164,165,166,167,168,169,170,171,181,182):
            with self.assertRaisesRegex(ValueError,'BATCH_SCOPE'):resume.select(same,(i,))
        for i in ('49787229742','49779385525','49783074037','46873054198'):
            with self.assertRaises(ValueError):p.series_history(self.a.note,old,i)
        for series in ('legacy',''):
            with self.assertRaises(ValueError):p.series_history(dict(self.a.note,resultSeries=series),old,str(self.a.run))
        self.assertEqual(old,resume.history())
        with self.assertRaisesRegex(ValueError,'BATCH_SCOPE'):resume.select(old,(62, 63, 64))
        for i,*_ in p.PILOTS:
            art=self.a.rows[f'actions/runs/{i}/artifacts?per_page=100']['artifacts'][0]
            with patch.dict(art,digest='sha256:'+'a'*64),self.assertRaisesRegex(ValueError,'PILOT_IDENTITY'):
                p.allocation(self.a,self.a.run)

        for i,release,items in p.SERIAL:
            for item in self.a.rows[f'actions/runs/{i}/artifacts?per_page=100']['artifacts']:
                with patch.dict(item,expired=True),self.assertRaisesRegex(ValueError,'SERIAL_IDENTITY'):
                    p.allocation(self.a,self.a.run)

    def test_history_pages(self):
        for total in (83,100,101,179,300):
            def api(path):
                n=int(path.split('&page=')[-1]) if '&page=' in path else 1
                return dict(total_count=total,_more=n*100<total,workflow_runs=[
                    dict(id=i+1,status='completed',run_attempt=1) for i in range((n-1)*100,min(n*100,total))])
            self.assertEqual(p.history_pages(api,p.HISTORY_PATH)['total_count'],total)
        for change in (dict(_more=False),dict(total_count=301),dict(workflow_runs=[])):
            with self.assertRaises(ValueError):p.history_pages(lambda path:dict(api(path),**change),p.LANE_PATH)
        with self.assertRaises(ValueError):p.history_pages(lambda path:api(p.LANE_PATH),p.LANE_PATH)
        calls=[]
        def shifted(path):
            calls.append(path)
            r=api(path)
            if len(calls)>3:r['workflow_runs'].reverse()
            return r
        with self.assertRaises(ValueError):p.history_pages(shifted,p.HISTORY_PATH)

    def test_independent_receipt(self):
        source.activate()
        self.addCleanup(cmd,['git','restore','--staged','--worktree','.'],Path.cwd())
        sys.path.insert(0,str(Path.cwd()/'tools/sitemap-series'))
        import resume_controls as fixtures
        with patch.object(fixtures,'HEAD',self.a.head):
            blob,_=fixtures.archive(['SCORED_AWAITING_OFFICIAL']*3)
        import io,zipfile
        def sample(ix):
            page=p.page_note(self.a.note,ix)
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                r=json.loads(z.read(f'{ix:03d}-1.json'))
                coverage=json.loads(z.read('coverage.json'))
            r.pop('presentation')
            series=self.a.note['resultSeries']
            r['binding']['series']=series
            r.update(series=series,build=self.a.note['build'],document={'state':'NORMAL','navigation':'BOUND_INITIAL_BLANK','documentDigest':'c'*64},speed='pass',
                     display={'state':'unknown','reason':'READABILITY_UNCONFIRMED'},
                     operation={'state':'unknown','reason':'NO_ISOLATED_USE_TRIAL'},qualified=False,
                     reservationDigest=hashlib.sha256(p.canonical(page)).hexdigest())
            raw=p.canonical(r)
            coverage.update(series=series,ordinal=page['ordinal'],reservation=r['reservationDigest'],
                            outcomes=[coverage['outcomes'][page['ordinal']]])
            coverage['outcomes'][0]['report']=hashlib.sha256(raw).hexdigest()
            out=io.BytesIO()
            with zipfile.ZipFile(out,'w') as z:
                z.writestr(f'{ix:03d}-1.json',raw)
                z.writestr('coverage.json',p.canonical(coverage))
            return out.getvalue(),r
        third,_=sample(64)
        other,_=sample(63)
        blob,r=sample(62)
        self.a.row.update(status='completed',conclusion='success')
        job=dict(id=self.a.job,head_sha=self.a.head,run_id=self.a.run,run_attempt=1,name='staging',conclusion='success',
                 status='completed',steps=[dict(name=n,conclusion='success') for n in receive182.GATES])
        a=dict(id=self.a.art,name=receive182.NAMESPACE+"-62",expired=False,size_in_bytes=len(blob),
               digest='sha256:'+hashlib.sha256(blob).hexdigest(),workflow_run=dict(id=self.a.run,head_sha=self.a.head,
               repository_id=p.REPO_ID,head_repository_id=p.REPO_ID,head_branch=self.a.branch))
        self.a.rows[f'actions/runs/{self.a.run}/attempts/1/jobs?per_page=100']=dict(total_count=1,jobs=[job])
        self.a.rows[f'actions/runs/{self.a.run}/artifacts?per_page=100']=dict(total_count=3,artifacts=[a,
            dict(a,id=a['id']+2,name=receive182.NAMESPACE+"-64",size_in_bytes=len(third),digest='sha256:'+hashlib.sha256(third).hexdigest()),
            dict(a,id=a['id']+1,name=receive182.NAMESPACE+"-63",size_in_bytes=len(other),digest='sha256:'+hashlib.sha256(other).hexdigest())])
        ticket=json.loads((self.d/'serial-11-ticket.json').read_bytes())
        def receive(data):
            return receive182.verify(self.a,self.a.note,self.a.run,self.a.job,self.a.art,data,self.now,ticket=ticket)
        for change in (dict(issued=self.now),dict(slot=0),dict(slot=1),dict(slot=2),dict(members=[]),dict(approval='a'*64)):
            with patch.dict(ticket,change),self.assertRaises(ValueError):receive(blob)
        def both(archives):
            return receive182.verify_job(self.a,self.a.note,self.a.run,self.a.job,archives,self.now,ticket=ticket)
        k=self.a.art
        pages=both({k+2:third,k+1:other,k:blob})['pages']
        self.assertEqual([v['page'] for v in pages],[62,63,64])
        self.assertEqual(len({v['expectedRow']['reservation_sha256'] for v in pages}),3)
        for bad in ({k:blob},{k:other,k+1:blob,k+2:third},{k:blob,k+1:blob,k+2:third}):
            with self.assertRaises(ValueError):both(bad)
        import serial_proof
        g=dict(run=str(self.a.run),head=self.a.head)
        (self.d/'reports').mkdir()
        (self.d/'pending').mkdir()
        summary=[]
        for page,blob0 in zip(pages,(blob,other,third)):
            i=page['page']
            with zipfile.ZipFile(io.BytesIO(blob0)) as z:
                o=json.loads(z.read('coverage.json'))['outcomes'][0]
                (self.d/'pending'/f'{i:03d}-1.json').write_bytes(z.read(f'{i:03d}-1.json'))
                serial_proof.checkpoint(self.d,g,i,o)
                for name in z.namelist():self.assertEqual((self.d/'reports'/str(i)/name).read_bytes(),z.read(name))
                summary.append(o)
        self.assertTrue(serial_proof.finalized(self.d,g,summary))
        with self.assertRaises(ValueError):serial_proof.finalized(self.d,g,summary[::-1])
        # Reject the older two-digit spelling even with otherwise consistent ZIP metadata.
        changed=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(blob)) as z,zipfile.ZipFile(changed,'w') as bad:
            for filename in z.namelist():
                bad.writestr(filename.replace('062-','62-'),z.read(filename))
        otherzip=changed.getvalue()
        with patch.dict(a,digest='sha256:'+hashlib.sha256(otherzip).hexdigest(),size_in_bytes=len(otherzip)):
            with self.assertRaisesRegex(ValueError,'ARCHIVE'):receive(otherzip)
        record=receive(blob)
        self.assertEqual((record['speed'],record['page'],record['run']),(80,62,self.a.run))
        self.assertIs(record['qualified'],False)
        expected=record['expectedRow']
        self.assertEqual(len(expected),14)
        import sqlite3
        from contextlib import closing
        ddl=(HERE/'speed213.sql').read_bytes()
        self.assertEqual(hashlib.sha256(ddl).hexdigest(),self.a.note['schema'])
        path=self.d/'isolated.db'
        with closing(sqlite3.connect(path)) as db,db:
            db.executescript(ddl.decode())
            insert='INSERT INTO pagebench_staging_speed213_v3 VALUES ('+','.join('?' for _ in expected)+')'
            db.execute(insert,tuple(expected.values()))
            for v in pages[1:]:db.execute(insert,tuple(v["expectedRow"].values()))
            for conflict in (expected,dict(expected,idx=182),dict(expected,artifact_id='314159')):
                with self.assertRaises(sqlite3.IntegrityError):db.execute(insert,tuple(conflict.values()))
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as ro:
            ro.row_factory=sqlite3.Row
            records=[dict(row) for row in ro.execute('SELECT * FROM pagebench_staging_speed213_v3 WHERE series=? AND build_sha=? AND plan_sha256=? AND profile_sha256=? AND idx=?',tuple(expected.values())[:5])]
            self.assertTrue(receive182.check_readback(record,records))
        self.assertTrue(receive182.check_readback(record,[dict(expected)]))
        for rows in [[],[expected,expected]]+[[dict(expected,**{k:None})] for k in expected]:
            with self.assertRaises(ValueError):receive182.check_readback(record,rows)
        from independent.hosted_report import validate
        import campaign
        binding=campaign.signed_binding(62,str(self.a.run),self.a.head)
        projected=dict(r, document=dict(r['document'],displayHold='PAINT_REGION_VIEWPORT'),
                       display=dict(state='unknown',reason='PAINT_REGION_VIEWPORT'))
        validate(projected,binding,r['reservationDigest'])
        for altered in (dict(r,build='1'*40),{k:v for k,v in r.items() if k!='build'}):
            with self.assertRaises(ValueError):validate(altered,binding,r['reservationDigest'])
        for bad in (dict(state='pass',reason='INITIAL_PERCENTAGE_STATE'),dict(state='unknown',reason='NAV_CONTRAST')):
            with self.assertRaises(ValueError):
                validate(dict(projected,display=bad),binding,r['reservationDigest'])
        import campaign,signed_store
        with self.assertRaises(ValueError):
            signed_store.validate_report(record['report'],campaign.signed_binding(62,str(self.a.run),self.a.head))
        with self.assertRaises(ValueError):receive(blob+b'changed')
        for changed in ({'run_attempt':2},{'conclusion':'failure'},{'steps':job['steps'][1:]}):
            with patch.dict(job,changed),self.assertRaises(ValueError):receive(blob)
        for changed in ({'expired':True},{'id':3},{'digest':'sha256:'+'0'*64}):
            with patch.dict(a,changed),self.assertRaises(ValueError):receive(blob)


if __name__=='__main__':
    if sys.argv[1:]==['--fixture']:
        unittest.main(argv=[sys.argv[0]],verbosity=2)
    elif len(sys.argv)==2:
        sys.exit(bootstrap(Path(sys.argv[1]).resolve()))
    else:sys.exit('Supply an existing local payload checkout with fixed dependencies.')
