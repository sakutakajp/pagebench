"""Positive and negative admissions and finite projection. No unit or browser is started."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import json, os, sys, tempfile, unittest
N=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(N))
import diagnose as d
import native_closed

class Controls(unittest.TestCase):
    def test_admission(self):
        s=native_closed.producer.service
        d.scope(s)
        head=s.git('rev-parse','HEAD')
        ref='refs/heads/'+d.BRANCH
        event=dict(ref=ref,created=True,forced=False,deleted=False,before='0'*40,after=head,
            repository=dict(id=1461221435,full_name='sakutakajp/pagebench'),head_commit=dict(id=head,message=d.SUBJECT))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'event'
            env=dict(GITHUB_SHA=head,GITHUB_REPOSITORY='sakutakajp/pagebench',GITHUB_REF=ref,GITHUB_JOB='staging',
                GITHUB_ACTIONS='true',GITHUB_RUN_ATTEMPT='1',GITHUB_EVENT_NAME='push',GITHUB_EVENT_PATH=str(path),
                RUNNER_OS='Linux',RUNNER_ARCH='X64',PB_HOSTED='github-hosted')
            with patch.dict(os.environ,env,clear=True):
                path.write_text(json.dumps(event))
                s.admission()
                for key,val in [('created',False),('forced',True),('after','0'*40),('repository',dict(id=1))]:
                    path.write_text(json.dumps(event|{key:val}))
                    with self.assertRaises(ValueError):s.admission()
                path.write_text(json.dumps(event))
                with patch.dict(os.environ,GITHUB_RUN_ATTEMPT='2'):
                    with self.assertRaises(ValueError):s.admission()
    def test_fields(self):
        from unittest.mock import patch
        flags=dict.fromkeys(d.FLAGS,True)
        w=SimpleNamespace(nav_evaluations=1,presentation={'closedModule':True,'closedNav':{'state':'READ','documentURL':'doc'}})
        row={'reads':2,'cdp_denied':0}
        o=d.Observation()
        with patch.object(d.c,'retirement_facts',return_value=flags):
            for name in d.FLAGS:
                flags[name]=False;o.capture(row,[w],'doc');o.site='CONTROL'
                self.assertEqual(o.first(),name.upper());flags[name]=True
            for key,val,label in [('reads',1,'READ_COUNT'),('cdp_denied',1,'CDP_DENIED')]:
                o.capture(row|{key:val},[w],'doc');self.assertEqual(o.first(),label)
            w.nav_evaluations=928;o.capture(row,[w],'doc')
            self.assertEqual((o.first(),o.facts['evaluations']),('EVALUATIONS',2))
            w.nav_evaluations=1;w.presentation['closedModule']=False;o.capture(row,[w],'doc')
            self.assertEqual(o.first(),'MODULE')
            o.site='READ'
            for phase in ('DOCUMENT','HEADING','VIEWPORT','private-sentinel'):
                w.presentation['closedNav']={'state':'REJECT','phase':phase,'detail':'private-sentinel'}
                o.capture(row,[w],'doc')
                self.assertEqual(o.first(),phase if phase!='private-sentinel' else 'READ_STATE')
                self.assertNotIn('private-sentinel',json.dumps(o.facts))
            w.presentation['closedNav']={'state':'READ','documentURL':'private-sentinel'};o.capture(row,[w],'doc')
            self.assertEqual(o.first(),'DOCUMENT_IDENTITY')
            self.assertNotIn('private-sentinel',json.dumps(o.facts))
            o.site='PIXEL';self.assertEqual(o.first(),'PIXEL')
    def test_overlap_projection(self):
        pair=['RESULT','SPAN','INPUT_WRAP','DIV','BRANCH','FULL','START',160,1]
        self.assertEqual(d.validated_pair(pair),pair)
        for i in range(9):
            for invalid in (None,'private-sentinel',True,0,-1,3293,0.5,[]):
                trial=pair.copy()
                trial[i]=invalid
                self.assertIsNone(d.validated_pair(trial))
        for trial in (pair[:-1],pair+[1]):
            self.assertIsNone(d.validated_pair(trial))
        row={'reads':2,'cdp_denied':0}
        reading={'state':'REJECT','phase':'VIEWPORT','detail':'OVERLAP','pair':pair}
        w=SimpleNamespace(nav_evaluations=1,presentation={'closedModule':True,'closedNav':reading})
        obs=d.Observation()
        obs.site='READ'
        obs.capture(row,[w],'doc')
        self.assertEqual((obs.first(),obs.facts['overlap']),('VIEWPORT',pair))
        reading['pair']=pair+['private-sentinel']
        obs.capture(row,[w],'doc')
        self.assertEqual((obs.first(),obs.facts['overlap']),('VIEWPORT',None))
        for phase,detail in [('VIEWPORT','HIT'),('HEADING','OVERLAP')]:
            reading.update(phase=phase,detail=detail,pair=pair)
            obs.capture(row,[w],'doc')
            self.assertNotIn('overlap',obs.facts)

    def test_cli_scope(self):
        for cmd in ('--page','--pilot','--inspect-page','--jit','--publish','--staging','--fixture'):
            self.assertEqual(d.main([cmd],d.Observation()),1)

if __name__=='__main__':unittest.main()
