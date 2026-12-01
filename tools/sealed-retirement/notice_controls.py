"""Modeled CDP only. No native packet injection; production workflow uses its ordinary browser pipe."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import close_controls as cc
import launch
from notice import OBSERVED,RETIRED

START=cc.event('Page.frameStartedLoading',{'frameId':'frame'},cc.PAGE)
FULL=[cc.ACKS[0],*cc.LIFE,*cc.ACKS[1:]]
def settled(w,row):
    w.cut=True
    row.update(rendered=True,custom_font=True,trace_closed=True,reads=1,finished=1,acks=1,terminals=1,pauses=2)
    w.tally.update(pageContent='ORIGINAL_VISIBLE',fontPresentation={'result':'FIXTURE_VERIFIED' if w.fixture_burst else 'STAGE_VERIFIED'},
                   pairMessagesWritten=1,http=1,ack=1,finished=1,brokerClosed=True)
    w.resources['example']={'ack':True,'response':True,'finished':True}
    from hashlib import sha256
    w.first_html=b'fixture'
    w.first_html_id='example'
    w.command_binding=w.frame_binding=w.document_identity()
    w.navigate_sent=True;w.initial_loader='initial'
    w.resources['example'].update(handle='delivery',network='example',type='Document',pauseType='Document',
        url=cc.DOC,method='GET',mime='text/html',bytes=len(w.first_html),documentBodyDigest=sha256(w.first_html).hexdigest())
    w.handle_ids['delivery']='example'
    w.broker_replies.add('delivery');w.closed_dispatch.add('delivery');w.handles.update(w.closed_dispatch)

class Notice(unittest.TestCase):
    def run_case(self,data,cls=launch.Staged,mutate=None,post=True):
        def prepare(w,row):
            settled(w,row)
            if mutate:mutate(w,row)
        capture={}
        code,f,term=cc.Controls().play(data,cls,after_write=post,prepare=prepare,capture=capture)
        self.assertEqual(capture['readsAdded'],0)
        return code,f,term,capture['status']

    def test_postsend_one_and_no_event(self):
        for cls in (launch.Staged,launch.Fourth):
            for pos in range(len(cc.LIFE)+1):
                seq=[START,*cc.LIFE[:pos],cc.ACKS[0],*cc.LIFE[pos:],*cc.ACKS[1:]]
                code,f,t,status=self.run_case(seq,cls)
                self.assertEqual((code,f,status),('PASS',None,RETIRED))
                self.assertTrue(t['disposeLoadingRetired'] and all(cc.lifetime(t).values()))
            self.assertEqual(self.run_case(FULL,cls)[3],None)

    def test_wrong_owner_phase_shape_count(self):
        for event in [cc.event('Page.frameStartedLoading',{'frameId':'child'},cc.PAGE),
                      cc.event('Page.frameStartedLoading',{'frameId':'frame'},cc.UI),
                      cc.event('Page.frameStartedLoading',{'frameId':'frame'},'foreign'),
                      cc.event('Page.frameStartedLoading',{'frameId':'frame'}),
                      cc.event('Page.frameStartedLoading',{'frameId':'frame','extra':False},cc.PAGE)]:
            self.assertEqual(self.run_case([event,*FULL])[0],'CLOSE_EVENT')
        self.assertEqual(self.run_case([START,*FULL],post=False)[0],'CLOSE_EVENT')
        for index in range(1,len(FULL)+1):
            self.assertEqual(self.run_case([*FULL[:index],START,*FULL[index:]])[0],'CLOSE_EVENT')
        for prefix in [[cc.LIFE[0]],[cc.LIFE[3]]]:
            self.assertEqual(self.run_case([*prefix,START,*FULL])[0],'CLOSE_EVENT')
        for ev in [START,cc.event('Page.frameStoppedLoading',{'frameId':'frame'},cc.PAGE),
                   cc.event('Page.frameNavigated',{'frame':{}},cc.PAGE),
                   cc.event('Network.requestWillBeSent',{},cc.PAGE),cc.event('Fetch.requestPaused',{},cc.PAGE),
                   cc.event('Target.targetCreated',{}),cc.event('Target.targetCrashed',{})]:
            code,f,t,status=self.run_case([START,ev,*FULL])
            self.assertEqual((code,status),('CLOSE_EVENT',OBSERVED));self.assertIsNotNone(f)

    def test_dirty_cannot_accept(self):
        for mutate in [lambda w,r:setattr(w,'cut',False),lambda w,r:r.update(trace_closed=False),
          lambda w,r:r.update(custom_font=False),lambda w,r:r.update(rendered=False),
          lambda w,r:w.tally.update(brokerClosed=False),lambda w,r:w.waits.update(x={}),
          lambda w,r:w.active.add('x'),lambda w,r:setattr(w,'half_bytes',1),
          lambda w,r:w.tally.update(pairMessagesWritten=2),lambda w,r:w.broker_replies.clear(),
          lambda w,r:w.resources['example'].update(response=False),lambda w,r:w.local.update(x={'finished':False}),
          lambda w,r:w.inspector_ended.add(cc.PAGE)]:
            code,_,_,status=self.run_case([START,*FULL],mutate=mutate)
            self.assertNotEqual(code,'PASS');self.assertIsNone(status)

    def test_provisional_does_not_survive_bad_retirement(self):
        for seq in [[],[dict(id=99,result={})],[dict(id=1,result={'bad':True})],
                    *[FULL[:i] for i in range(1,len(FULL))],
                    [*FULL[:-4],dict(id=2,result={})],[*FULL[:-3],dict(id=3,result={'targetInfos':[cc.ROWS['page']]})],
                    [*FULL[:-2],dict(id=4,result={'targetInfo':cc.ROWS['page']})],
                    [*FULL,cc.event('Network.loadingFinished',{},cc.PAGE)]]:
            code,f,t,status=self.run_case([START,*seq])
            self.assertNotEqual(code,'PASS');self.assertEqual(status,OBSERVED)
            self.assertNotIn('disposeLoadingRetired',t)
if __name__=='__main__':unittest.main()
