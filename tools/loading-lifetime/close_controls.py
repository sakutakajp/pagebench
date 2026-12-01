"""Synthetic CDP on a real pipe, with the exact production and fourth-fixture retirement readers."""
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import launch
from close_facts import lifetime
from measure import DOC
from runtime import Stop

PAGE,UI='synthetic-page-session','synthetic-ui-session'
def event(method,params,sender=None):
    row=dict(method=method,params=params)
    if sender is not None:row['sessionId']=sender
    return row

def target(k,t,url,attached):
    v=dict(targetId=k,type=t,url=url,title='',attached=attached,canAccessOpener=False)
    if t!='browser':v['browserContextId']='disposable'
    return v

ROOT=target('root','browser','',True)
ROWS={r['targetId']:r for r in (ROOT,target('page','page',DOC,True),target('ui','browser_ui','chrome://synthetic/',True),target('tab','tab','',False))}
LIFE=[event('Page.frameSubtreeWillBeDetached',{'frameId':'frame'},PAGE),
      event('Page.frameDetached',{'frameId':'frame','reason':'remove'},PAGE),
      event('Inspector.detached',{'reason':'Render process gone.'},PAGE),
      event('Target.detachedFromTarget',{'targetId':'page','sessionId':PAGE}),
      event('Target.detachedFromTarget',{'targetId':'ui','sessionId':UI})]
LIFE+= [event('Target.targetDestroyed',{'targetId':k}) for k in ('page','ui','tab')]
ACKS=[dict(id=i+1,result=r) for i,r in enumerate(({},dict(browserContextIds=[],defaultBrowserContextId='default'),dict(targetInfos=[]),dict(targetInfo=ROOT),{}))]
COMMANDS=['Target.disposeBrowserContext','Target.getBrowserContexts','Target.getTargets','Target.getTargetInfo','Browser.close']

class Controls(unittest.TestCase):
    def play(self,packets,cls=launch.Staged,dirty=False, after_write=False, prepare=None, capture=None):
        row=launch.producer.service.receipt()
        rd,wr=os.pipe()
        payload=b''.join(json.dumps(p).encode()+b'\0' for p in packets)
        case=self
        class CommandPipe(io.BytesIO):
            def flush(sink):
                if after_write and not out.closed:
                    case.assertEqual(json.loads(sink.getvalue()[:-1]),dict(id=1,method=COMMANDS[0],params=dict(browserContextId='disposable')))
                    out.write(payload);out.close()
                super().flush()
        with os.fdopen(rd,'rb') as pipe, os.fdopen(wr,'wb') as out, CommandPipe() as sink:
            if not after_write:out.write(payload);out.close()
            row['_unitObserver']=SimpleNamespace(start=lambda:None)
            w=cls(SimpleNamespace(stdin=sink,stdout=pipe,args=[]),row,{})
            a=w.owner
            a.root,a.page,a.context,a.session='root','page','disposable',PAGE
            w.direct={k:dict(v) for k,v in ROWS.items()}
            a.created=set(ROWS);a.rows={k:t['type'] for k,t in ROWS.items()};a.urls={DOC}
            a.attached={'page':PAGE,'ui':UI}
            a.granted=a.closing=row['page_bound']=True
            w.session,w.default,w.navigation,w.frame_key,w.loader=PAGE,'default',DOC,'frame','loader'
            row.update(source_closed=True,source_removed=True,finished=290,acks=290,terminals=290,pauses=291,
                       paths=dict(fixed=1,redacted=0,missing=0),cdp_denied=1)
            w.trace_phase='SEALED'
            w.rum=dict(n='blocked-operation',h='blocked-handle',cmd=807,start=True,pause=True,ack=True,terminal=True)
            w.closed_dispatch.add('blocked-handle');w.refusal_complete=True
            from seal import METHOD
            w.cut=True;w.tally['brokerClosed']=True
            w.log=[{'method':METHOD,'params':dict(frameId='frame',url=DOC,navigationType='historyApi')} for _ in range(2)]
            w.tally['sameDocumentCount']=2
            w.artifacts=dict(trace={'traceEvents':[]},log=w.log,fetchTime='2026-12-01T00:00:00.000Z',
                             frame=w.frame_key,loader=w.loader)
            if prepare:prepare(w,row)
            before=row['reads']
            if dirty:w.pending[11]='pending'
            try:
                w.call('Browser.close');row['clean_protocol']=True;w.drain()
                self.assertTrue(w.ended())
                result='PASS'
            except Stop as exc:
                result=str(exc)
                if result=='CLOSE_EVENT':
                    first=dict(w.tally['firstCloseFault'])
                    with self.assertRaisesRegex(Stop,'^CLOSE_EVENT$'):w.fail('REPLY')
                    self.assertEqual(first,w.tally['firstCloseFault'])
            sent=[json.loads(p)['method'] for p in sink.getvalue().split(b'\0') if p]
            self.assertEqual(sent,COMMANDS[:len(sent)])
            self.assertIsNone(w.source)
            self.assertEqual(row['reads'],before)
            if capture is not None:capture.update(status=w.tally.get('disposeLoading'),readsAdded=row['reads']-before,
                scope=w.tally.get('retirementScope'),load=w.tally.get('loadingState'),trail=w.tally.get('retirementTrail',[]),hist=w.tally.get('retirementHistoryCount',0),
                seal=w.tally.get('scoreInputState'),sealedHistory=w.tally.get('sealedHistoryCount'),
                restored=w.artifacts if w.tally.get('scoreInputState')=='RESTORED_AFTER_EOF' else None)
            if not dirty:self.assertFalse(a.granted)
            return result,w.tally.get('firstCloseFault'),w.terminal

    def test_dispose_ack_races_and_eof(self):
        for cls in (launch.Staged,launch.Fourth):
            for pos in range(len(LIFE)+1):
                code,f,t=self.play(LIFE[:pos]+[ACKS[0]]+LIFE[pos:]+ACKS[1:],cls)
                self.assertEqual((code,f),('PASS',None))
                self.assertTrue(all(lifetime(t).values()))

    def test_foreign_early_duplicate_crash_and_activity(self):
        tests=[
          ([event('CSS.styleSheetRemoved',{},PAGE)],'ACTIVITY','CSS.styleSheetRemoved','PAGE'),
          ([event('CSS.styleSheetRemoved',{},'foreign')],'OWNER','CSS.styleSheetRemoved','UNKNOWN'),
          ([event('Page.lifecycleEvent',{'name':'networkIdle','frameId':'frame','loaderId':'loader'},PAGE)],'ACTIVITY','Page.lifecycleEvent','PAGE'),
          ([event('Target.targetCrashed',{'targetId':'page'})],'ACTIVITY','Target.targetCrashed','ROOT'),
          ([LIFE[1]],'ORDER','Page.frameDetached','PAGE'),
          ([LIFE[3],LIFE[3]],'DETACH','Target.detachedFromTarget','ROOT'),
          ([event('PRIVATE.method',{'something':'private-value'},UI)],'ACTIVITY','OTHER','UI'),
          ([event('Fetch.requestPaused',{'request':{'url':DOC}},PAGE)],'NETWORK','Fetch.requestPaused','PAGE'),
        ]
        for packets,reason,method,sender in tests:
            for prefix,phase in (([],'DISPOSE'),([ACKS[0]],'RETIRE')):
                code,f,_=self.play(prefix+packets)
                self.assertEqual((code,f['phase'],f['reason']),('CLOSE_EVENT',phase,reason))
                self.assertEqual((f['packet']['method'],f['packet']['sender']),(method,sender))
                self.assertTrue(f['revoked'] and f['brokerAbsent'])
                self.assertNotIn('private',json.dumps(f).lower())
                if method=='Page.lifecycleEvent':self.assertEqual((f['packet']['frame'],f['packet']['loader']),('TOP','OWNED'))
    def test_trailing_packets_and_readback(self):
        seq=[ACKS[0],*LIFE,*ACKS[1:]]
        for pos,phase in ((len(seq)-4,'CONTEXTS'),(len(seq)-3,'INVENTORY'),(len(seq)-2,'ROOT_SELF'),(len(seq)-1,'WAIT_ACK'),(len(seq),'DRAIN')):
            code,f,_=self.play(seq[:pos]+[event('Network.loadingFinished',{'requestId':'private'},PAGE)])
            self.assertEqual((code,f['phase'],f['reason']),('CLOSE_EVENT',phase,'NETWORK'))
            self.assertTrue(f['packet']['senderDetached'])
        for data,reason,kind in [([{'id':4,'error':{'message':'private'}}],'REPLY','REPLY'),
                                 ([ACKS[0],*LIFE,{'id':2,'result':{}}],'CONTEXT_READBACK','REPLY'),
                                 ([ACKS[0],LIFE[0]],'PIPE_END','EOF'),
                                 ([ACKS[0],{'method':'PRIVATE','params':{},'private':'private'}],'FORMAT','INVALID')]:
            code,f,_=self.play(data)
            self.assertEqual((code,f['reason'],f['packet']['kind']),('CLOSE_EVENT',reason,kind))
            self.assertNotIn('private',json.dumps(f).lower())
        self.assertEqual(self.play(seq,dirty=True)[:2],('CLOSE_UNSETTLED',None))

if __name__=='__main__':unittest.main()
