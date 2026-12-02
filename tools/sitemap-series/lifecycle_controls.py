"""Synthetic pipe transcripts for the fourth fixture's final command. No browser or broker."""
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import native_closed
import close_controls as c
from notice_controls import settled
from fourth import BASE, Fourth, ModuleFixture
from seal import METHOD
from runtime import Stop

TOGGLE = 'Page.setLifecycleEventsEnabled'


def milestone(sender=c.PAGE, frame='frame', loader='loader'):
    return c.event('Page.lifecycleEvent', dict(frameId=frame, loaderId=loader,
                   name='InteractiveTime', timestamp=1.0), sender)


class Replay(unittest.TestCase):
    def replay(self, *, ack=None, late=None, mutate=None, due=True, spoiled=None, lost=None, trailing=None):
        # Model only browser output; use the real command writer, pipe reader, exercise,
        # fourth-fixture final checks, freeze, root retirement and EOF reader.
        rd, wr = os.pipe()
        commands = []
        enabled = True
        raw_input = None
        with os.fdopen(rd, 'rb') as source, os.fdopen(wr, 'wb', buffering=0) as peer:
            class Commands(io.BytesIO):
                def write(sink, data):
                    nonlocal enabled
                    p = json.loads(data[:-1])
                    commands.append(p['method'])
                    i = p['id']
                    def emit(obj):
                        peer.write((obj if isinstance(obj, bytes) else json.dumps(obj).encode()) + b'\0')
                    if p['method'] == TOGGLE:
                        self.assertEqual(p, dict(id=i, method=TOGGLE, params={'enabled': False}, sessionId=c.PAGE))
                        enabled = False
                        if ack is not None:
                            if ack == 'EOF': peer.close()
                            else: emit(ack)
                        else: emit(dict(id=i, sessionId=c.PAGE, result={}))
                    else:
                        j = c.COMMANDS.index(p['method'])
                        if j == 0 and ((enabled and due) or late): emit(late or milestone())
                        emit(dict(id=i, result=c.ACKS[j]['result'] if j != spoiled else {'wrong': True}))
                        if j == 0:
                            for obj in c.LIFE:
                                if obj != lost: emit(obj)
                            if lost: peer.close()
                        if j == 4:
                            if trailing: emit(trailing)
                            peer.close()
                    return len(data)
            row = native_closed.producer.service.receipt()
            row['_unitObserver'] = SimpleNamespace(start=lambda: None)
            w = Fourth(SimpleNamespace(stdin=Commands(), stdout=source, args=[]), row, {})
            a = w.owner
            a.root, a.page, a.context, a.session = 'root', 'page', 'disposable', c.PAGE
            w.direct = {k: dict(v) for k,v in c.ROWS.items()}
            a.created = set(w.direct)
            a.rows = {k:v['type'] for k,v in w.direct.items()}
            a.urls, a.attached, a.granted = {c.DOC}, {'page':c.PAGE,'ui':c.UI}, True
            w.session, w.default, w.navigation, w.frame_key, w.loader = c.PAGE,'default',c.DOC,'frame','loader'
            row.update(page_bound=True,source_closed=True,source_removed=True,cdp_denied=1,
                       paths=dict(fixed=1,redacted=0,missing=0))
            w.rum = dict(n='rum', h='rum-h', cmd=807, start=True, pause=True, ack=True, terminal=True)
            w.closed_dispatch.add('rum-h')
            w.refusal_complete = True
            w.trace_phase = 'SEALED'
            settled(w,row)
            w.log = [{'method':METHOD,'params':dict(frameId='frame',url=c.DOC,navigationType='historyApi')} for _ in range(2)]
            w.tally.update(sameDocumentCount=2, moduleFixture='DYNAMIC_LITERAL_LOADED')
            w.artifacts = dict(log=w.log,trace={'traceEvents':[]},frame='frame',loader='loader',fetchTime='synthetic')
            raw_input = json.dumps(w.artifacts)
            # Synthetic prerequisites for real Fourth.collect after its inherited browser work.
            w.resources['module'] = dict(url=BASE+'burst-0.js', type='Script',pauseType='Script',method='GET',
                bytes=1024*1024,mime='text/javascript',network='module',handle='m',ack=True,response=True,finished=True,
                pairFacts=dict.fromkeys(('sessionOwned','startFrame','pauseFrame','loader','document','network','url','method'),True))
            w.handle_ids['m']='module'; w.broker_replies.add('m'); w.closed_dispatch.add('m')
            w.resources['content'] = dict(url='fixture',contentPause=True,type='Fetch',pauseType='XHR',mime='application/json',
                                          ack=True,response=True,finished=True,bytes=1)
            w.resources['style'] = dict(url=BASE+'future.css',stylePause=True,type='Other',pauseType='Fetch',pauseMarked=True,
                                        responseType='Other',mime='text/css',ack=True,response=True,finished=True,bytes=1)
            if mutate: mutate(w)
            inherited_call = w.call
            def call(method,*args,**kwargs):
                if method == 'Runtime.evaluate': return {'result':{'value':True}}
                return inherited_call(method,*args,**kwargs)
            with patch.object(w,'bind'), patch.object(ModuleFixture,'collect'), patch.object(w,'call',call), \
                    patch.object(a,'prove'), patch.object(w,'frame_read', return_value=('frame','loader')):
                try:
                    w.exercise()
                    w.drain()
                    self.assertTrue(w.ended())
                    self.assertEqual(json.dumps(w.artifacts),raw_input)
                    code='PASS'
                except Stop as exc: code=str(exc)
            return code, commands, w

    def test_subscription_and_freeze(self):
        rc, cmds, w = self.replay()
        self.assertEqual((rc,cmds),('PASS',[TOGGLE,*c.COMMANDS]))
        self.assertTrue(all(c.lifetime(w.terminal).values()) and w.tally['lifecycleDisableAck'])
        self.assertEqual((w.tally['scoreInputState'],w.tally['sealedHistoryCount']),('RESTORED_AFTER_EOF',2))

    def test_ack_boundary(self):
        for bad in ('EOF',milestone(),c.event('Network.requestWillBeSent',{},c.PAGE),
                c.event('DOM.documentUpdated',{},c.PAGE), dict(id=2,sessionId=c.PAGE,result={}),
                dict(id=True,sessionId=c.PAGE,result={}),dict(id=1,result={}),dict(id=1,sessionId=c.UI,result={}),
                dict(id=1,sessionId=c.PAGE,error={}),dict(id=1,sessionId=c.PAGE,result={'extra':1}),
                dict(id=1,sessionId=c.PAGE,result={},extra=None),b' ' * 4097,b'null',
                b'{"id":1,"id":1,"result":{},"sessionId":"synthetic-page-session"}', b'{'):
            with self.subTest(bad=bad):
                rc,cmds,w=self.replay(ack=bad)
                self.assertNotEqual(rc,'PASS'); self.assertEqual(cmds,[TOGGLE])
                self.assertIs(w.tally['lifecycleDisableAck'],False)

    def test_late_packets(self):
        for event in (milestone(),milestone(c.UI),milestone(frame='child'),milestone(loader='foreign'),
                c.event('Network.requestWillBeSent',{},c.PAGE),c.event('Fetch.requestPaused',{},c.PAGE),
                c.event('DOM.documentUpdated',{},c.PAGE),c.event('Page.frameNavigated',{},c.PAGE),
                c.event('Target.targetCrashed',{'targetId':'page'}),
                dict(id=1, sessionId=c.PAGE, result={})):
            with self.subTest(event=event):
                rc,_,w=self.replay(late=event)
                self.assertEqual((rc,w.tally['scoreInputState']),('CLOSE_EVENT','FROZEN'))
                self.assertTrue(w.tally['firstCloseFault']['revoked'])

    def test_conditions(self):
        for change in (lambda w: setattr(w.owner,'granted',False),lambda w: setattr(w.owner,'session','other'),
                       lambda w: w.waits.update(x={}),lambda w: setattr(w,'frame_binding',None),
                       lambda w: w.tally.update(lifecycleDisableAck=False),lambda w: w.tally.update(brokerClosed=False)):
            rc,cmds,_=self.replay(mutate=change)
            self.assertNotEqual(rc,'PASS'); self.assertEqual(cmds,[])

    def test_bad_retirement_reply(self):
        for j in range(5):
            self.assertNotEqual(self.replay(spoiled=j)[0],'PASS')
        for missing in (c.LIFE[3], c.LIFE[5]):
            self.assertNotEqual(self.replay(lost=missing)[0],'PASS')
        self.assertNotEqual(self.replay(trailing=c.event('Network.loadingFinished',{},c.PAGE))[0],'PASS')

if __name__ == '__main__': unittest.main()
