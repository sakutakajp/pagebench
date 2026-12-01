"""Model the observed order with distinct positive/negative counterfactuals. Never inject a native event."""
import hashlib
import json
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import close_controls as c
from notice_controls import START,FULL,settled
from notice import OBSERVED,RETIRED
from seal import METHOD,seal_inputs,restore_inputs

def history(url=c.DOC,kind='historyApi',frame='frame',sender=c.PAGE):
    return c.event(METHOD,dict(frameId=frame,url=url,navigationType=kind),sender)

def meta(target='ui',**fields):
    return c.event('Target.targetInfoChanged',dict(targetInfo={**c.ROWS[target],**fields}))

class Scope(unittest.TestCase):
    def replay(self,seq,cls=c.launch.Staged,change=None,post=True):
        def prepare(w,r):
            settled(w,r)
            if change:change(w,r)
        cap={}
        rc,f,t=c.Controls().play(seq,cls,prepare=prepare,capture=cap,after_write=post)
        self.assertEqual(cap['readsAdded'],0)
        self.assertLessEqual(len(cap['trail']),6)
        return rc,f,cap

    def test_interleaved_actual_order_model(self):
        for cls in (c.launch.Staged,c.launch.Fourth):
            for middle in ([meta()],[meta('page',title='presentation')],[]):
                rc,_,cap=self.replay([START,*middle,history(),history(),*FULL],cls)
                self.assertEqual((rc,cap['hist'],cap['status'],cap['seal']),('PASS',2,RETIRED,'RESTORED_AFTER_EOF'))
                self.assertEqual(cap['sealedHistory'],2)
                self.assertEqual([e['method'] for e in cap['restored']['log']],[METHOD,METHOD])
                self.assertEqual(cap['restored']['fetchTime'],'2026-12-01T00:00:00.000Z')

    def test_ambiguous_fields(self):
        for e,key,val in [
            (history(c.DOC+'#private'),'urlRelation','FRAGMENT_ONLY'),(history(c.DOC+'?private'),'urlRelation','QUERY_CHANGED'),
            (history(c.DOC+'other'),'urlRelation','PATH_CHANGED'),(history('https://example.invalid/path'),'urlRelation','ORIGIN_CHANGED'),
            (history(None),'urlRelation','INVALID'),(history(kind='fragment'),'navigationType','fragment'),
            (history(kind='private-kind'),'navigationType','OTHER'),(history(frame='child'),'frame','OTHER'),
            (history(sender='foreign-session'),'sender','UNKNOWN'),
            (c.event(METHOD,{**history()['params'],'private-extra':True},c.PAGE),'shape',False)]:
            rc,f,cap=self.replay([START,meta(),e,*FULL])
            self.assertEqual((rc,f['phase'],f['events'],f['packet'][key],cap['status'],cap['hist']),
                             ('CLOSE_EVENT','DISPOSE',3,val,OBSERVED,0))
            self.assertEqual([v['method'] for v in cap['trail']],['Page.frameStartedLoading','Target.targetInfoChanged',METHOD])
            self.assertIn(f['packet']['scope'],('HISTORY_FIELDS','SENDER'))
            self.assertEqual(cap['trail'][-1]['scope'],f['packet']['scope'])
            self.assertNotIn('private',json.dumps(f)+json.dumps(cap['trail']))

    def test_scope_and_binding(self):
        for change in [lambda w,r:setattr(w,'command_binding',None),lambda w,r:setattr(w,'frame_binding',None),
                       lambda w,r:setattr(w,'frame_recommitted',True),lambda w,r:setattr(w,'navigate_sent',False),
                       lambda w,r:w.resources['example'].update(documentBodyDigest='0'*64),
                       lambda w,r:w.resources['example'].update(mime='text/plain'),
                       lambda w,r:setattr(w,'first_html',b'else'),lambda w,r:setattr(w,'initial_loader',w.loader),
                       lambda w,r:w.owner.urls.add('https://example.invalid/'),
                       lambda w,r:(w.log.clear(),w.tally.update(sameDocumentCount=0))]:
            rc,_,cap=self.replay([START,history(),*FULL],change=change)
            self.assertEqual((rc,cap['hist']),('CLOSE_EVENT',0))
        seq=[START,meta('page',attached=False),history(),*FULL]
        self.assertEqual(self.replay(seq)[0],'CLOSE_EVENT')
        for drift in [dict(type='worker'),dict(browserContextId='else'),dict(url=c.DOC+'?private')]:
            _,f,_=self.replay([START,meta('page',**drift),*FULL])
            self.assertEqual(f['reason'],'INFO_FIELDS')
        result,_,only=self.replay([history(),*FULL])
        self.assertEqual((result,only['status'],only['hist'],only['scope']),('PASS',None,1,RETIRED))
        for seq in [[START,c.ACKS[0],history(),*c.LIFE,*c.ACKS[1:]],
                    [START,c.LIFE[0],history(),*FULL],[START,c.LIFE[3],history(),*FULL],
                    [START,history(),START,*FULL]]:
            self.assertEqual(self.replay(seq)[0],'CLOSE_EVENT')
        self.assertEqual(self.replay([START,history(),*FULL],post=False)[0],'CLOSE_EVENT')

    def test_terminal_budgets_and_actual_activity(self):
        self.assertEqual(self.replay([START,*[history()]*23,*FULL])[0],'PASS') # 1+23+8=32
        self.assertEqual(self.replay([START,*[history()]*24,*FULL])[0],'CLOSE_EVENT')
        for e in [c.event('Network.requestWillBeSent',{},c.PAGE),c.event('Fetch.requestPaused',{},c.PAGE),
                  c.event('Page.frameNavigated',{'frame':{'url':c.DOC}},c.PAGE),
                  c.event('Page.frameStartedNavigating',{},c.PAGE),c.event('Target.targetCrashed',{}),
                  c.event('Inspector.targetCrashed',{},c.PAGE),c.event('Page.frameStoppedLoading',{'frameId':'frame'},c.PAGE)]:
            rc,f,cap=self.replay([START,history(),e,*FULL])
            self.assertEqual((rc,cap['hist'],cap['status']),('CLOSE_EVENT',1,OBSERVED))
            self.assertEqual(cap['trail'][-1]['method'],f['packet']['method'])
        rc,_,cap=self.replay([START,history(),*FULL[:-1]])
        self.assertEqual((rc,cap['seal']),('CLOSE_EVENT','FROZEN'))

    def test_snapshot_isolated_from_aliases(self):
        from types import SimpleNamespace
        w=SimpleNamespace(log=[{'method':METHOD,'params':history()['params']}],navigation=c.DOC,cut=True,trace_phase='SEALED',
             source=None,tally={'brokerClosed':True,'sameDocumentCount':1},owner=SimpleNamespace(granted=False),
             frame_key='frame',loader='loader',fixture_burst=False,ended=lambda:True)
        art={'log':w.log,'frame':'frame','loader':'loader','fetchTime':'original','trace':{'traceEvents':[{'ts':123}]}}
        w.artifacts=art
        w._score_bytes=seal_inputs(w)
        art['trace']['traceEvents'].clear();art['fetchTime']='modified';art['log'].clear()
        restore_inputs(w)
        self.assertEqual(w.artifacts['trace'],{'traceEvents':[{'ts':123}]})
        self.assertEqual((w.artifacts['fetchTime'],len(w.artifacts['log'])),('original',1))
if __name__=='__main__':unittest.main()
