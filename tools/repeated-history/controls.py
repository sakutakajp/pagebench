"""Run the selected receiver and the closed memory fixture with modeled CDP."""
import importlib.util
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import launch
from controls import drive
from history_page import DOC, METHOD
from runtime import Stop
from sequence import RepeatedFixture, RepeatedPage
from method_evidence import MethodPage
from stage_single import auditor

# Load the published Slot 88's bound receiver setup, not its single-event policy.
spec = importlib.util.spec_from_file_location('previous_history_controls', HERE.parent/'same-document'/'controls.py')
baseline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)


def receiver():
    w = baseline.page()
    w.__class__ = RepeatedPage
    return w


def params():
    return dict(frameId='f', url=DOC, navigationType='historyApi')


def check_original_order():
    w = receiver()
    before = len(w.log)
    original = []
    for i in range(12):
        p = params()
        w.event(METHOD, p, 's')
        original.append((METHOD, p))
        event = {'timestamp': float(i)}
        w.event('Page.domContentEventFired', event, 's')
        original.append(('Page.domContentEventFired', event))
    tail = w.log[before:]
    assert len(tail) == len(original) and all(
        row['method'] == name and row['params'] is p for row,(name,p) in zip(tail,original))
    assert w.tally['sameDocumentCount'] == 12 and w.tally['sameDocument']['first'] is True
    assert w.tally['pairMessagesWritten'] == w.r['cdp_denied'] == 0 and not w.tally['denials']
    with patch.object(MethodPage,'collect',return_value=None):
        w.artifacts={'log':w.log}
        w.collect()
        w.artifacts['log']=list(w.log)
        refused(w.collect,'LOCAL_COMPLETION')
        w.artifacts['log']=w.log
        w.log.pop(-2)  # modeled omission of one accepted event
        refused(w.collect,'LOCAL_COMPLETION')



def refused(call, label):
    try:
        call()
    except Stop as exc:
        assert exc.args == (label,), exc.args
    else:
        raise AssertionError(label)


def invalid_after_valid():
    probes = [
        (lambda w: setattr(w, 'frame_recommitted', True), {}, 's'),
        (lambda w: setattr(w, 'command_binding', None), {}, 's'),
        (lambda w: setattr(w, 'loader', 'changed'), {}, 's'),
        (lambda w: setattr(w.owner,'granted', False), {}, 's'),
        (lambda w: setattr(w.owner,'closing', True), {}, 's'),
        (lambda w: setattr(w.owner,'context','changed'), {}, 's'),
        (lambda w: setattr(w,'cut',True), {}, 's'),
        (lambda w: setattr(w,'trace_phase','ENDING'), {}, 's'),
        (lambda w: setattr(w,'close_phase','RETIRE'), {}, 's'),
        (lambda w: w.tally.update(stage='RENDER'), {}, 's'),
        (lambda w: w.resources['n'].update(finished=False), {}, 's'),
        (lambda w: w.resources['n'].update(ack=False), {}, 's'),
        (lambda w: setattr(w,'first_html',b'different'), {}, 's'),
        (lambda w: w.closed_dispatch.clear(), {}, 's'),
        (lambda w: w.tally['denials'].append({'reason':'STOPPED'}), {}, 's'),
        (lambda w: setattr(w,'deadline',0), {}, 's'),
        (None, {'url':DOC+'#held'}, 's'), (None, {'url':DOC+'?held'}, 's'),
        (None, {'url':DOC+'held'}, 's'), (None, {'url':'https://example.invalid/'}, 's'),
        (None, {'frameId':'child'}, 's'), (None, {'navigationType':'other'}, 's'),
        (None, {'navigationType':'fragment'}, 's'), (None, {'extra':True}, 's'), (None, {}, 'foreign')]
    for edit,change,sender in probes:
        w=receiver()
        for _ in range(3):w.event(METHOD, params(), 's')
        if edit:edit(w)
        refused(lambda:w.event(METHOD, {**params(),**change}, sender), 'FOREIGN_EVENT')
        row=w.tally['firstForeignEvent']
        assert row['sameDocument']['first'] is False and w.tally['sameDocumentCount']==3
        assert not w.tally['pairMessagesWritten']
        refused(lambda:w.event(METHOD,params(),'s'),'FOREIGN_EVENT')
        assert w.tally['firstForeignEvent'] is row and w.tally['sameDocumentCount']==3
    return len(probes)


def limits_and_method():
    for limit in ('count','bytes'):
        w=receiver()
        if limit=='count':w.log.extend([{'method':'Page.loadEventFired','params':{}}]*(15999-len(w.log)))
        else:w.log_bytes=4*1024*1024-len(json.dumps(params()))
        w.event(METHOD,params(),'s')
        old=len(w.log)
        refused(lambda:w.event(METHOD,params(),'s'),'LOG_LIMIT')
        assert len(w.log)==old and w.tally['sameDocumentCount']==1 and not w.tally['pairMessagesWritten']
    for pause in (False,True):
        w=receiver()
        for _ in range(4):w.event(METHOD,params(),'s')
        writes=[]
        w.send=lambda m,p,s:writes.append(m)
        req=dict(frameId='f',request={'method':'POST','headers':{},'url':DOC,'hasPostData':True})
        if pause:req.update(resourceType='XHR',networkId='next',requestId='nextHandle')
        else:req.update(type='XHR',loaderId='l',documentURL=DOC,requestId='next')
        event='Fetch.requestPaused' if pause else 'Network.requestWillBeSent'
        refused(lambda:w.event(event,req,'s'),'METHOD')
        facts=w.tally['firstMethod']
        assert (facts['method'],facts['side'],facts['reason'])==('POST','PAUSE' if pause else 'START','VERB_AND_BODY_SIGNAL')
        assert facts['frame']==facts['sender']=='EXPECTED' and len(w.tally['denials'])==1
        assert w.tally['sameDocumentCount']==4 and w.tally['pairMessagesWritten']==0
        assert writes==(['Fetch.failRequest'] if pause else []) and not w.tally.get('firstForeignEvent')


def integrated():
    class Peer(RepeatedFixture):
        witness='OTHER_FETCH'
        copies=2
        def event(self,m,p,s):
            super().event(m,p,s)
            if m=='Network.loadingFinished' and self.tally['finished']==18 and not self.tally.get('sameDocumentCount'):
                assert self.frame_binding is None
                super().event('Page.frameNavigated',{'frame':dict(id=self.frame_key,loaderId=self.loader,url=DOC)},self.session)
                for _ in range(self.copies):
                    super().event(METHOD,dict(frameId=self.frame_key,url=DOC,navigationType='historyApi'),self.session)
    for n in (1,2,5):
        row=launch.producer.service.receipt()
        Peer.copies=n
        with patch('local_measure.auditor',lambda mode,p:auditor('--join',p)):
            run=lambda:drive(Peer,row,'percent')
            if n==1:refused(run,'LOCAL_FIXTURE')
            else:
                run()
                assert row['shutdown']['eof'] and row['producer']['brokerClosed'] and row['acks']==row['terminals']==18
                assert row['producer']['joinedProof']==dict(local=1,network=18,starts=19,fixtureRGBA=True,actualLighthouse=False)
        assert row['producer']['sameDocumentCount']==n
    bad=launch.producer.service.receipt()
    refused(lambda:drive(Peer,bad,'percent'),'TRACE_BIND')
    return dict(mode='MODELED_CDP_REAL_PRIVATE_BROKER',requiredMinimum=2,oneRejected=True,passes=[2,5],
                completeNetwork=18,local=1,pipeEOF=True,actualAuditorRejectedModel='TRACE_BIND',score=False)


if __name__=='__main__':
    check_original_order()
    negatives=invalid_after_valid()
    limits_and_method()
    print(json.dumps(dict(passed=True,ordered=12,negativeAfterThree=negatives,sharedLimits=['COUNT','BYTES'],
                          bothMethodSidesAfterFour=True,modeled=integrated())))
