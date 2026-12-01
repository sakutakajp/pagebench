"""Exercise the reviewed Python send path with synthetic broker replies and CDP ACKs."""
import base64
import io
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import launch
from command_lanes import CHUNK, MAX_BYTES, CommandBudget
from measure import Measure
from protocol import Wire
from runtime import Stop
from single import Single


class Model:
    def __init__(self):
        self.seq=0
        self.child=SimpleNamespace(stdin=io.BytesIO())
        self.owner=SimpleNamespace(granted=True,closing=False,session="page")
        self.session="page"
        self.role="MEASURE"
        self.close_phase=None
        self.tally=dict(stage="NAVIGATION",externalBytes=0,http=0,brokerWaitUs=0)
        self.command_budget=CommandBudget(self.tally)
        self.cut=False
        self.fixture_burst=False
        self.source=SimpleNamespace(pop=lambda:self.reply)
        self.pending={}
        self.active=set()
        self.resources={}
        self.handle_ids={}
        self.closed_dispatch=set()
        self.broker_replies=set()
        self.trace_phase="ACTIVE"
        self.stream=None
        self.deadline=time.monotonic()+35
        self.navigation=None

    def send(self, method, params, session=None):
        return Wire.send(self,method,params,session)

    def delivery(self, i):
        h,n='h'+str(i),'n'+str(i)
        self.handle_ids[h]=n
        self.active.add(n)
        self.resources[n]=dict(network=n,handle=h,cross=False,dispatched=time.monotonic_ns(),
                               url="https://example.invalid/test.js",type="Script",method="GET")
        self.reply=dict(handle=h,responseCode=200,responseHeaders=[],bytes=1,body="eA==",mime="text/javascript")
        Measure.process_broker(self)
        self.resources[n]["ack"]=True
        self.pending.pop(self.seq)
        self.active.remove(n)

    def tracing(self):
        self.trace_phase="ENDING"
        self.tally["stage"]="TRACE"
        Single.event(self,"Tracing.tracingComplete",{"stream":"fixed","dataLossOccurred":False},self.session)

    def call(self, m, p, s):
        self.send(m,p,s)
        if m=="IO.close":return {}
        return next(self.replies)

    def trace(self):
        return self.command_budget.read_trace(self)


class BudgetControls(unittest.TestCase):
    def test_boundary_and_wire_ids(self):
        for assets in (290,400):
            with self.subTest(assets=assets):
                w=Model()
                for _ in range(400):w.send("Target.getTargetInfo",{})
                for i in range(assets):w.delivery(i)
                if assets==400:
                    with self.assertRaisesRegex(Stop,"COMMAND_LIMIT"):w.delivery(400)
                with self.assertRaisesRegex(Stop,"COMMAND_LIMIT"):w.send("Target.getTargetInfo",{})
                w.tracing()
                part=base64.b64encode(b"z"*CHUNK).decode()
                w.replies=iter([{"data":part,"base64Encoded":True}]*(MAX_BYTES//CHUNK)+[{"data":"","eof":True}])
                buf=w.trace()
                self.assertEqual((len(buf),buf[:1],buf[-1:]),(MAX_BYTES,b'z',b'z'))
                counts=w.command_budget.counts
                self.assertEqual((counts["ordinary"],counts["fulfill"],counts["read"],counts["close"]),
                                 (400,assets,241,1))
                packets=[json.loads(v) for v in w.child.stdin.getvalue().split(b'\0') if v]
                self.assertEqual([p['id'] for p in packets],list(range(1,w.seq+1)))

    def test_read_bound_and_empty_eof(self):
        for reads,success in ((480,True),(481,False)):
            w=Model();w.tracing()
            w.replies=iter([{"data":"x"}]*(reads-1)+[{"data":"","eof":True}])
            if success:self.assertEqual(len(w.trace()),479)
            else:
                with self.assertRaisesRegex(Stop,"TRACE_LIMIT"):w.trace()
            self.assertEqual((w.command_budget.counts['read'],w.command_budget.counts['close']),(480,int(success)))

    def test_byte_size_and_grammar(self):
        full={"data":"a"*CHUNK}
        for replies in ([full]*(MAX_BYTES//CHUNK)+[{"data":"a","eof":True}],
                        [{"data":""}],[{"data":"x","eof":1}],[{"data":"!","base64Encoded":True}],
                        [{"data":"z"*(CHUNK+1)}],[{"data":"é"*CHUNK}],[{"data":"x","base64Encoded":None}]):
            w=Model();w.tracing();w.replies=iter(replies)
            with self.assertRaises(Stop):w.trace()
            self.assertLessEqual(w.command_budget.counts["traceBytes"],MAX_BYTES)
            self.assertEqual(w.command_budget.counts['close'],0)

    def test_wrong_command_session_handle_and_phase(self):
        for mutate in (lambda w,p:setattr(w,'session','different'),lambda w,p:setattr(w,'stream','impostor'),
                       lambda w,p:setattr(w,'source',None),lambda w,p:setattr(w.owner,'closing',True),
                       lambda w,p:setattr(w,'cut',True),lambda w,p:setattr(w,'trace_phase','SEALED'),
                       lambda w,p:setattr(w,'deadline',0)):
            w=Model();w.tracing()
            def call(m,p,s):
                mutate(w,p)
                return w.send(m,p,s)
            w.call=call
            with self.assertRaises(Stop):w.trace()
            self.assertEqual(w.seq,0)
        for modify in (lambda p:p.update(offset=0),lambda p:p.update(size=CHUNK+1),lambda p:p.update(handle="impostor")):
            w=Model();w.tracing()
            def altered(m,p,s):
                modify(p)
                return w.send(m,p,s)
            w.call=altered
            with self.assertRaises(Stop):w.trace()
            self.assertEqual(w.seq,0)
        for method,p in (("IO.close",{"handle":"fixed"}),("IO.read",{"handle":"fixed","offset":0})):
            w=Model();w.tracing()
            with self.assertRaises(Stop):w.send(method,p,w.session)
            self.assertEqual(w.seq,0)
        for session,loss in (('other',False),('page',True)):
            w=Model();w.trace_phase="ENDING"
            with self.assertRaises(Stop):Single.event(w,"Tracing.tracingComplete",{"stream":"fixed","dataLossOccurred":loss},session)
            self.assertIsNone(w.stream)

    def test_interruption_duplicate_or_missing_close_ack(self):
        for fail in ('read','close','invalid_close'):
            w=Model();w.tracing();w.replies=iter([{'data':'x','eof':True}])
            normal=w.call
            def call(m,p,s):
                result=normal(m,p,s)
                if m=='IO.'+fail:raise Stop("CDP_COMMAND")
                if m=='IO.close' and fail=='invalid_close':return {'unexpected':True}
                return result
            w.call=call
            with self.assertRaises(Stop):w.trace()
            count=w.seq
            with self.assertRaises(Stop):w.trace()
            self.assertEqual((w.seq,w.command_budget.counts['close']),(count,int(fail!='read')))

    def test_delivery_cannot_borrow_another_lane(self):
        for mutate in (lambda w:setattr(w,'cut',True),lambda w:w.active.clear(),
                       lambda w:w.broker_replies.clear(),lambda w:w.closed_dispatch.clear(),
                       lambda w:setattr(w,'_delivery_packet',None),lambda w:setattr(w.owner,'session','other'),
                       lambda w:w.command_budget.delivered.add('h0')):
            w=Model();original=w.send
            def send(m,p,s):
                mutate(w)
                return original(m,p,s)
            w.send=send
            with self.assertRaises(Stop):w.delivery(0)
            self.assertEqual(w.seq,0)

    def test_unselected_wire_keeps_original_cap(self):
        w=Model();del w.command_budget
        for _ in range(400):w.send("Target.getTargetInfo",{})
        with self.assertRaisesRegex(Stop,"COMMAND_LIMIT"):w.send("IO.read",{"handle":"fixed"},'page')
        self.assertEqual(w.seq,400)


if __name__=="__main__":unittest.main()
