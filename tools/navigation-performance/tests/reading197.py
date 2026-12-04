import copy
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import entry as e
import signed_store
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_report import example

class Reading(unittest.TestCase):
    def setUp(self):
        self.record = example(197)
        del self.record['navigation']
        self.bind = e.reading_binding(197,self.record['binding']['run'],self.record['binding']['head'])
        self.record['binding'] = self.bind
        self.unit = dict(primary='CLEAN', clientStatus=0, waitTimedOut=False,
                         serviceFailure=False, timeoutResult=False)
        self.row = dict(clean_protocol=True, root_removed=True, source_closed=True, source_removed=True,
                        unit_exit='CLEAN', unit_collected=True, producer=dict(brokerClosed=True),
                        shutdown=dict.fromkeys(('disposeAck','contextsEmpty','inventoryEmpty','rootSelf','ack','eof'),True))
        self.view = dict(series='PAGEBENCH_NAVIGATION_READING_V1',visual='UNVERIFIED',
                         interaction='NOT_VERIFIED_LIVE', finalEvidence='DOM_UNCONFIRMED')

    def read(self):
        return e.reading_only(self.bind, self.record, self.view, self.row, self.unit)

    def test_performance_and_visual_are_separate(self):
        for evidence in ('DOM_UNCONFIRMED','FRAME_UNCONFIRMED','LAST_FRAME_REJECTED','DOM_AND_LAST_FRAME_CHECKS_PASSED'):
            with self.subTest(evidence=evidence):
                self.view['finalEvidence'] = evidence
                out = self.read()
                self.assertEqual(out['performanceReading']['score'], self.record['score'])
                self.assertEqual(out['finalEvidence'], evidence)
                self.assertIs(out['verifiedCoverage'], False)
                self.assertEqual((out['state'],out['finalVisual']), ('UNVERIFIED','UNVERIFIED'))
                self.assertNotIn('report',out)
                with self.assertRaises(ValueError):
                    signed_store.validate_report(out,e.c.signed_binding(197,self.bind['run'],self.bind['head']))
        for key,value in [('visual','PASS'),('finalEvidence','PASS'),('interaction','MOUNTED'),('raw','text')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                e.reading_only(self.bind, self.record, {**self.view,key:value}, self.row, self.unit)

    def test_closed_fixture_uses_real_reduced_environment_auditor(self):
        from ordinary_matrix import check_read
        page = SimpleNamespace(artifacts=dict(trace={'traceEvents':[]},frame='f',loader='l'))
        current = dict(state='READ',documentURL=self.bind['target'],pilot197={'state':'REJECT'})
        check_read(197,'shellIdle',current,page)
        check_read(197,'shellOpaque',current,page)
        with self.assertRaises(ValueError): check_read(197,'visible',current,page)
        with self.assertRaises(ValueError): check_read(197,'shellIdle',{**current,'pilot197':{}},page)
        check_read(197,'error',{'state':'REJECT'},page)
        with self.assertRaises(ValueError): check_read(197,'error',current,page)

    def test_each_retirement_required(self):
        for parent,key in [(None,'clean_protocol'),('shutdown','disposeAck'),('shutdown','eof'),
                           ('producer','brokerClosed'),(None,'unit_collected'),(None,'root_removed')]:
            row=copy.deepcopy(self.row)
            (row[parent] if parent else row)[key]=False
            with self.subTest(key=key), self.assertRaises(ValueError):
                e.reading_only(self.bind,self.record,self.view,row,self.unit)
        self.unit['clientStatus']=1
        with self.assertRaises(ValueError): self.read()

    def test_original_report_guards(self):
        for key,value in [('chrome','other'),('score',-1),('traceSha256',''),('settings','other'),
                          ('peak',7),('uaProfile',[300,800,5]),('metrics',{})]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                e.reading_only(self.bind,{**self.record,key:value},self.view,self.row,self.unit)
        self.bind['index']=200
        with self.assertRaises(ValueError): self.read()

if __name__=='__main__': unittest.main()
