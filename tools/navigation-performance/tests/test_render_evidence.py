"""Replay the real parent heading validator with synthetic, closed CDP replies."""
import runpy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
with patch.object(sys,'argv',['entry.py','--page','196']):
    entry=runpy.run_path(str(ROOT/'entry.py'),run_name='review_entry')
    cold=entry['native_module']()
import navigation_page as nav
from render_evidence import filter_receipt, validated_pair
from campaign import retirement_facts

class RenderEvidence(unittest.TestCase):
    def test_generator(self):
        for status,out,reason in ((1,b'x','GENERATOR_EXIT'),(0,b'','GENERATOR_SIZE'),(0,b'x'*65536,'GENERATOR_SIZE')):
            page=object.__new__(nav.NavigationPage);page.r={}
            with patch.object(cold.ColdPage,'__init__',lambda *_:None), patch.object(nav,'node',return_value=(status,out)):
                with self.assertRaisesRegex(cold.Stop,'^RENDER_WITNESS$'):page.__init__()
            self.assertEqual(nav.failure_evidence(page.r,None,False), dict(reason=reason,document='PRE_GRANT'))
        self.assertEqual(nav.failure_evidence({'renderReason':'GENERATOR_EXIT','inside_boundary':True},None,False)['document'],'UNPROVEN')

    def wire(self):
        p=object.__new__(nav.NavigationPage)
        p.r={};p.nav_evaluations=0;p.trace_phase='SEALED';p.cut=False
        p.owner=SimpleNamespace(page='page',context='context',granted=True,closing=False,prove=lambda *_:None)
        p.frame_key='frame';p.loader='loader';p.session='session';p.frame_read=lambda *_:('frame','loader')
        p.pump=lambda *_:{'executionContextId':1}
        base=(cold.HERE/'witness.mjs').read_text().split('export function readExistingHeading()',1)[1]
        p.heading_expression='(function()'+base+')()';p.nav_script='SYNTHETIC'
        p.original_document=lambda:True;p.first_html_id='n'
        p.resources={'n':{'ack':True,'response':True,'finished':True}};p.tally={}
        return p

    def test_native_read(self):
        good=dict(state='READ',documentURL=cold.DOC)
        cases=[({'exceptionDetails':{'text':'private'}},2,'CDP_EXCEPTION'),
               ({'result':{'value':{'state':'REJECT','reason':'DOCUMENT_CONTROL'}}},2,'DOCUMENT_CONTROL'),
               ({'result':{'value':{'state':'REJECT','reason':['private']}}},2,'READ_STATE'),
               ({'result':{'value':dict(good,documentURL='private')}},2,'DOCUMENT_URL'),
               ({'result':{'value':good}},0,'H1_NODE'),({'result':{'value':good}},2,None)]
        for value,node,reason in cases:
            p=self.wire();calls=[]
            def reply(page,method,params=None,session=None):
                calls.append(method)
                return {'Runtime.evaluate':value,'DOM.getDocument':{'root':{'nodeId':1}},
                        'DOM.querySelector':{'nodeId':node},'CSS.getPlatformFontsForNode':{'fonts':[{'glyphCount':2}]}}[method]
            with patch.object(cold.Wire,'send',return_value=2),patch.object(cold.ColdPage,'call',reply):
                if reason:
                    with self.assertRaisesRegex(cold.Stop,'^RENDER_WITNESS$'):p.read_presentation()
                    self.assertEqual(nav.failure_evidence(p.r,p,False),dict(reason=reason,document='DELIVERED_ACK_TERMINAL'))
                    self.assertEqual(retirement_facts(dict(p.r,unit_exit='CLEAN',unit_collected=True,root_removed=True)),
                                     dict(protocol=False,dispose=False,eof=False,broker=False,unit=True,root=True))
                else:self.assertEqual(p.read_presentation(),(True,True))
            self.assertEqual(calls.count('Runtime.evaluate'),1)
    def test_gate_and_contact(self):
        p=self.wire()
        for session,count in [('alien',0),('session',1)]:
            p.nav_evaluations=count
            with patch.object(cold.ColdPage,'call',side_effect=AssertionError('extra command')):
                with self.assertRaisesRegex(cold.Stop,'^RENDER_WITNESS$'):
                    p.call('Runtime.evaluate',{'expression':p.heading_expression},session)
            self.assertEqual(p.r['renderReason'],'EVALUATION_GATE')
        for key in ('ack','response','finished'):
            p.resources['n'][key]=False
            self.assertEqual(nav.failure_evidence(p.r,p,False)['document'],'DELIVERED')
            p.resources['n'][key]=True
        p.original_document=lambda:False
        self.assertEqual(nav.failure_evidence(p.r,p,True),dict(reason='AUDIT_PRESENTATION',document='UNPROVEN'))
        p.command_binding=p.document_identity();p.navigation=cold.DOC;p.navigate_sent=True
        self.assertEqual(nav.failure_evidence(p.r,p,False)['document'],'NAV_COMMAND_CONFIRMED')
        with self.assertRaisesRegex(ValueError,'CLEANUP'):
            entry['proof'](dict(producer={},shutdown={}),SimpleNamespace(refused=lambda:0))
    def test_overlap_boundaries(self):
        pair=['HEADING','H1','NOTICE_SHELL_MATCH','DIV','BRANCH','FULL','FULL',1648,3292]
        self.assertEqual(validated_pair(pair),pair)
        for idx in range(9):
            for malformed in (None,{},True,1.25,0,-1,3293,'private sentinel'):
                copy=pair.copy();copy[idx]=malformed
                self.assertIsNone(validated_pair(copy))
        for malformed in (pair[:-1],pair+[0],dict(pair=pair),tuple(pair)):
            self.assertIsNone(validated_pair(malformed))
        self.assertIsNone(validated_pair(pair[:7]+[1649,1]))
        def close(reason,index=196):
            receipt=dict(index=index,state='FAILED',first='RENDER_WITNESS',renderEvidence=dict(
                reason=reason,document='DELIVERED_ACK_TERMINAL',pair=pair,private='private'))
            filter_receipt(receipt)
            return receipt['renderEvidence']
        self.assertEqual(close('VIEWPORT_OVERLAP'),dict(reason='VIEWPORT_OVERLAP',
                         document='DELIVERED_ACK_TERMINAL',pair=pair))
        for index in (197,None,196.0):
            self.assertNotIn('pair',close('VIEWPORT_OVERLAP',index))
        self.assertNotIn('pair',close('VIEWPORT_GENERATED'))
        self.assertNotIn('pair',close('AUDIT_PRESENTATION'))

    def test_pair_from_owned_reply(self):
        page=self.wire()
        pair=['RESULT','SPAN','INPUT_WRAP','DIV','BRANCH','FULL','START',164,4]
        reply={'result':{'value':dict(state='REJECT',reason='VIEWPORT_OVERLAP',pair=pair)}}
        with patch.object(cold.ColdPage,'call',return_value=reply) as call:
            page.call('Runtime.evaluate',{'expression':page.heading_expression},page.session)
        call.assert_called_once()
        self.assertEqual(nav.failure_evidence(page.r,page,False),dict(reason='VIEWPORT_OVERLAP',
                         document='DELIVERED_ACK_TERMINAL',pair=pair))
        self.assertNotIn('pair',nav.failure_evidence(page.r,page,True))

    def test_child_projection(self):
        r=dict(state='FAILED',first='RENDER_WITNESS',renderEvidence={'reason':{},'document':['private'],'extra':'private'})
        filter_receipt(r);self.assertEqual(r['renderEvidence'],dict(reason='UNCLASSIFIED',document='UNPROVEN'))
        r['state']='SCORED_AWAITING_OFFICIAL';filter_receipt(r);self.assertNotIn('renderEvidence',r)
        r.update(state='FAILED',first='FRAME',renderEvidence={'reason':'H1_NODE'})
        filter_receipt(r);self.assertNotIn('renderEvidence',r)

if __name__=='__main__':unittest.main()
