"""Use the production controller and a private peer. No remote or native evidence is fabricated."""
from hashlib import sha256
from pathlib import Path
import json
import sys
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import launch
from history_page import HistoryFixture, HistoryPage, METHOD, DOC, url_class
from half_controls import receiver
from controls import drive
from runtime import Stop
from stage_single import auditor

def page():
    w=receiver()
    w.__class__=HistoryPage
    w.local={}
    a=w.owner
    a.page='page';a.context='context';a.session='s';a.rows={'page':'page'}
    a.attached={'page':'s'};a.created={'page'};a.urls={DOC}
    w.r['page_bound']=True;w.initial_loader='blank';w.navigate_sent=True
    w.command_binding=w.document_identity()
    w.event('Page.frameNavigated',{'frame':{'id':'f','url':DOC,'loaderId':'l'}},'s')
    w.tally['stage']='NAVIGATION'
    w.first_html=b'document';w.first_html_id='n'
    w.resources['n']=dict(handle='h',network='n',type='Document',pauseType='Document',method='GET',
        url=DOC,mime='text/html',bytes=8,documentBodyDigest=sha256(w.first_html).hexdigest(),
        ack=True,response=True,finished=True)
    w.handle_ids['h']='n';w.broker_replies.add('h');w.closed_dispatch.add('h')
    return w

def event(w,changes=None,sender='s',method=METHOD):
    p=dict(frameId='f',url=DOC,navigationType='historyApi')
    p.update(changes or {})
    try:w.event(method,p,sender);return 'OK'
    except Stop as e:return str(e)

def cases():
    expected='FOREIGN_EVENT'
    inputs=[('url',DOC+'#private','FRAGMENT_ONLY'),('url',DOC+'?private','QUERY_CHANGED'),
            ('url',DOC+'extra','PATH_CHANGED'),('url','https://example.invalid/','ORIGIN_CHANGED'),
            ('url',DOC.replace('.dev/','.dev:443/'),'OTHER'),('url',None,'INVALID'),
            ('url',DOC+'#\nprivate','OTHER'),('url',DOC+'?','QUERY_CHANGED'),('url',DOC+'#','FRAGMENT_ONLY'),
            ('navigationType','other','other'),('navigationType','fragment','fragment'),
            ('navigationType','private','OTHER'),('navigationType',{},'OTHER')]
    for key,value,category in inputs:
        w=page();assert event(w,{key:value})==expected
        ev=w.tally['firstForeignEvent']['sameDocument']
        assert ev['urlRelation' if key=='url' else 'navigationType']==category
        assert 'private' not in json.dumps(ev) and 'sameDocument' not in w.tally and w.tally['pairMessagesWritten']==0
    changes=[lambda w:setattr(w,'command_binding',None),lambda w:setattr(w,'frame_binding',None),
        lambda w:setattr(w,'frame_recommitted',True),lambda w:setattr(w,'frame_key','sub'),lambda w:setattr(w,'loader','changed'),
        lambda w:setattr(w.owner,'context','other'),lambda w:setattr(w.owner,'closing',True),
        lambda w:setattr(w.owner,'granted',False),lambda w:w.owner.detached.add('s'),
        lambda w:setattr(w,'cut',True),lambda w:setattr(w,'close_phase','RETIRE'),
        lambda w:w.tally.update(stage='RENDER'),lambda w:setattr(w,'trace_phase','ENDING'),lambda w:w.tally.update(firstForeignEvent={'branch':'OWNED_PAGE'}),
        lambda w:setattr(w,'source',None),lambda w:w.broker_replies.clear(),
        lambda w:w.resources['n'].update(finished=False),lambda w:w.resources['n'].update(ack=False),
        lambda w:w.resources['n'].update(response=False),lambda w:setattr(w,'first_html',b'other'),
        lambda w:setattr(w,'navigate_sent',False),lambda w:w.owner.attached.update(page='other')]
    for edit in changes:
        w=page();edit(w)
        assert event(w)==expected and 'sameDocument' not in w.tally and w.tally['pairMessagesWritten']==0
    for p,s,m in [({'frameId':'child'},'s',METHOD),({},'other',METHOD),({},None,METHOD),
                  ({'unreviewed':'private'},'s',METHOD),({},'s',METHOD+'Suffix')]:
        w=page();assert event(w,p,s,m)==expected and 'sameDocument' not in w.tally
    w=page()
    before=len(w.log)
    assert event(w)=='OK' and len(w.log)==before+1 and 'firstForeignEvent' not in w.tally
    assert w.tally['pairMessagesWritten']==0 and w.tally['ack']==w.tally['finished']==0
    assert event(w)==expected and w.tally['firstForeignEvent']['sameDocument']['first'] is False
    return len(inputs)+len(changes)+5+1

def integrated():
    class PeerFixture(HistoryFixture):
        witness='OTHER_FETCH'
        def event(self,m,p,s):
            super().event(m,p,s)
            if (m=='Network.loadingFinished' and self.tally['finished']==18 and not self.tally.get('sameDocument')):
                # The inherited synthetic peer omits the committed frame notification.
                # Replay that distinct protocol event, using the already selected frame and loader.
                assert self.frame_binding is None
                super().event('Page.frameNavigated',{'frame':dict(id=self.frame_key,loaderId=self.loader,url=DOC)},self.session)
                try:super().event(METHOD,dict(frameId=self.frame_key,url=DOC,navigationType='historyApi'),self.session)
                except Stop:raise AssertionError(self.tally.get('firstForeignEvent')) from None
    row=launch.producer.service.receipt()
    with patch('local_measure.auditor',lambda mode,p:auditor('--join',p)):
        drive(PeerFixture,row,'percent')
    assert row['producer']['joinedProof']==dict(local=1,network=18,starts=19,fixtureRGBA=True,actualLighthouse=False)
    assert row['shutdown']['eof'] and row['producer']['brokerClosed'] and row['acks']==row['terminals']==18
    bad=launch.producer.service.receipt()
    try:drive(PeerFixture,bad,'percent')
    except Stop as e:assert str(e)=='TRACE_BIND',str(e)
    else:raise AssertionError('simulated trace accepted')
    return dict(orderedLogEvents=1,modelPairAcks=18,modelTerminals=18,modeledPixel=True,pipeEOF=True,
                actualAuditorRejectedModeledTrace='TRACE_BIND',score=False)

if __name__=='__main__':
    print(json.dumps(dict(passed=True,negativeCases=cases(),modeled=integrated())))
