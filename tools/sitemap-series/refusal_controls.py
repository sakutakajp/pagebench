"""Sealed denial replay, resume partitions and individual SQL operations (offline only)."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import campaign as c
import coordinator
import runner
import store


class RefusalTests(unittest.TestCase):
    def test_first_owned_stylesheet_only(self):
        with patch.object(sys, 'argv', ['runner.py','--inspect-page','1']):
            cold = runner.native_module()
        from measure import PathLabels
        base = '/'.join(('https:', '', 'fonts.googleapis.com', 'css2'))
        for tail, label in (('', 'HTTPS_GOOGLE_FONTS_API_CSS2'), ('?opaque', 'HTTPS_GOOGLE_FONTS_API_CSS2'),
                            ('/nested', 'OTHER'), ('#fragment', 'OTHER')):
            for sender, typ, prior in (('s','Stylesheet',False), ('s','Stylesheet',True),
                                       ('other','Stylesheet',False), ('s','Script',False)):
                w = object.__new__(cold.ColdPage)
                w.session='s';w.source=None;w.tally={'denials':[{}] if prior else []}
                w.path_labels=PathLabels();w.r={'pauses':1,'paths':dict(fixed=0,redacted=0,missing=0)}
                w.waits={};w.resources={}
                with self.assertRaisesRegex(cold.Stop,'^ORIGIN$'):
                    w.deny('ORIGIN',sender,{'request':{'url':base+tail}},typ)
                row=w.tally['denials'][-1]
                self.assertTrue(w.cut)
                self.assertEqual(row['phase'],'REFUSAL')
                self.assertEqual(row.get('destinationClass'),label if sender=='s' and typ=='Stylesheet' and not prior else None)
                result=runner.public_denials(w.tally,1,{'ORIGIN'})[-1]
                self.assertEqual(result.get('destinationClass'),row.get('destinationClass'))
                self.assertNotIn('opaque',json.dumps(result))
                row['destinationClass']='opaque'
                self.assertNotIn('opaque',json.dumps(runner.public_denials(w.tally,1,{'ORIGIN'})))
        for raw in (None,base+'/',base.replace('css2','CSS2'),base.replace('https','http'),
                    base.replace('.com','.com.invalid'),base.replace('.com','.com:444'),
                    base.replace('fonts.','name@fonts.'),base+'?x\ny',base+'?'+'a'*8192):
            self.assertEqual(c.refused_style(raw),'OTHER')

    def test_declared_css_join_before_broker_and_font_diagnostic(self):
        from types import SimpleNamespace
        with patch.object(sys, 'argv', ['runner.py','--inspect-page','1']):
            cold = runner.native_module()
        from measure import PathLabels
        from copy import deepcopy
        page = SimpleNamespace(session='s',frame_key='f',loader='l',first_html_id='d',first_html=b'doc',
                               resources={'d':{'ack':True,'handle':'hd'}},broker_replies={'hd'})
        broker = object.__new__(cold.ScopedBroker)
        broker.page=page
        a=dict(frameId='f',loaderId='l',documentURL=c.target(1)['target'],requestId='n',type='Stylesheet',
               request=dict(url=c.LOGO_CSS,method='GET'))
        b=dict(frameId='f',networkId='n',requestId='hn',resourceType='Stylesheet',request=dict(url=c.LOGO_CSS,method='GET'))
        packet=dict(op='pair',start=dict(sessionId='s',params=a),pause=dict(sessionId='s',startSessionId='s',params=b))
        with patch.object(cold.ModuleLive,'send') as wire:
            for field,value in [('frameId','child'),('networkId','foreign'),('resourceType','Font')]:
                q=deepcopy(packet);q['pause']['params'][field]=value
                with self.assertRaisesRegex(cold.Stop,'SCOPE'):broker.send(q)
            page.resources['d']['ack']=False
            with self.assertRaisesRegex(cold.Stop,'STYLE_DOCUMENT'):broker.send(packet)
            page.resources['d']['ack']=True
            wire.assert_not_called();broker.send(packet);wire.assert_called_once_with(packet)
            with self.assertRaisesRegex(cold.Stop,'REPLAY'):broker.send(packet)
        for handle in ('h','different'):
            w=object.__new__(cold.ColdPage);w.session='s';w.waits={};w.handle_ids={'h':'n'}
            w.resources={'n':{'type':'Font','url':'https://fonts.gstatic.com/s/montserrat/v1/Synthetic.woff2'}}
            w.source=SimpleNamespace(child=SimpleNamespace(poll=lambda:0),
                                     font_fault=(handle,dict(match='DECLARED_WOFF2',released=True)))
            w.path_labels=PathLabels();w.tally={'denials':[]};w.r={'pauses':1,'paths':dict(fixed=0,redacted=0,missing=0)}
            with self.assertRaisesRegex(cold.Stop,'ORIGIN'):
                w.deny('ORIGIN','s',{'request':{'url':w.resources['n']['url']}},'Font')
            public=runner.public_denials(w.tally,1,{'ORIGIN'})[0]
            self.assertEqual(public.get('fontEvidence'),w.source.font_fault[1] if handle=='h' else None)
            self.assertNotIn('Synthetic',json.dumps(public))
            self.assertTrue(w.cut)

    def test_font_release_and_owner_before_sidecar(self):
        from copy import deepcopy
        from types import SimpleNamespace
        with patch.object(sys, 'argv', ['runner.py','--inspect-page','1']):
            cold = runner.native_module()
        url='https://fonts.gstatic.com/s/montserrat/v1/Synthetic.woff2'
        request={'url':url,'method':'GET'}
        start=dict(sessionId='s',params=dict(request=request,requestId='n',frameId='f',loaderId='l',documentURL=cold.DOC,type='Font'))
        pause=dict(sessionId='s',startSessionId='s',params=dict(request=request,requestId='h',networkId='n',frameId='f',resourceType='Font'))
        for missing in (None,'ack','response','finished','active','disposition','reply','sender','loader','duplicate'):
            css=dict(url=c.LOGO_CSS,handle='style-h',network='style-n',mime='text/css',ack=True,response=True,finished=True)
            w=SimpleNamespace(owner=SimpleNamespace(granted=True,closing=False),cut=False,trace_phase='ACTIVE',
                session='s',frame_key='f',loader='l',logo_pause={'params':{'networkId':'style-n','requestId':'style-h'}},
                active=set(),resources={'style-n':css},closed_dispatch={'style-h'},broker_replies={'style-h'})
            a,b=deepcopy(start),deepcopy(pause)
            if missing in ('ack','response','finished'): css[missing]=False
            if missing=='active': w.active.add('style-n')
            if missing=='disposition': w.closed_dispatch.clear()
            if missing=='reply': w.broker_replies.clear()
            if missing=='sender': b['sessionId']='other'
            if missing=='loader': a['params']['loaderId']='old'
            if missing=='duplicate': w.logo_font_pause=b
            broker=object.__new__(cold.ScopedBroker);broker.page=w
            packet=dict(op='pair',start=a,pause=b)
            with patch.object(cold.ModuleLive,'send') as downstream:
                if missing:
                    with self.assertRaises(cold.Stop): broker.send(packet)
                    downstream.assert_not_called()
                else:
                    broker.send(packet);downstream.assert_called_once_with(packet)
                    self.assertIs(w.logo_font_pause,b)

    def test_resume_and_hold(self):
        db=coordinator.open_ledger(':memory:')
        self.addCleanup(db.close)
        db.execute('INSERT INTO jobs VALUES(?,?,?)',('1',c.PLAN,'[3]'))
        db.execute('INSERT INTO visits VALUES(?,?,?,?,?,?,?)',(3,1,'1',c.PLAN,'VERIFIED','{}',None))
        def failed(ix,n):
            self.assertEqual((ix,n),(1,1))
            return dict(index=ix,state='FAILED',first='ORIGIN',clean=False,unitCollected=True,rootRemoved=True)
        out=coordinator.batch(db,(1,51,42), '2', failed, 500,clock=lambda:0)
        self.assertEqual([r['state'] for r in out],['FAILED','UNATTEMPTED','UNATTEMPTED'])
        review=coordinator.review_batches(db)
        self.assertEqual(review['observed'],{1:'FAILED',3:'VERIFIED'})
        self.assertEqual(review['retirementHolds'],[1])
        ids=sum(review['proposedUnattempted'],[])
        self.assertEqual(ids,[i for i in range(213) if i not in (1,3)])
        self.assertEqual(list(map(len,review['proposedUnattempted'])),[15]*14+[1])
        self.assertEqual(coordinator.batch(db,(51,), '3',lambda *_:self.fail(),500,clock=lambda:0),
                         [dict(index=51,state='UNATTEMPTED')])
        complete=dict.fromkeys(('protocol','dispose','eof','broker','unit','root'),True)
        for missing in (None, *complete):
            facts=complete.copy()
            if missing: del facts[missing]
            ledger=coordinator.open_ledger(':memory:')
            with ledger:
                def issue(i,n):
                    return (dict(index=i,state='FAILED',first='HTML_HEADING',retirement=facts,clean=True) if i==1
                            else dict(index=i,state='SCORED_AWAITING_OFFICIAL',clean=True))
                out=coordinator.batch(ledger,(1,2),'1',issue,500,clock=lambda:0,wall=lambda:100,
                    sleep=lambda _:None) if missing else coordinator.batch(ledger,(1,),'1',issue,500,clock=lambda:0)
                self.assertEqual(coordinator.review_batches(ledger)['retirementHolds'],[1] if missing else [])
                if missing:self.assertEqual(out[1]['state'],'UNATTEMPTED')
            ledger.close()

    def test_fifteen_independent_rows(self):
        self.assertEqual([s.count('?') for s in (store.SCHEMA_READ,store.ROW_READ,store.INSERT_ONE)],[2,2,9])
        rows=[]
        for ix in range(15):
            binding=c.binding(ix,'1','a'*40)
            witness=json.loads((HERE/'plans/headings.json').read_bytes())['records'][ix]
            report=dict(binding=binding,score=50+ix,performance=(50+ix)/100,
                settings='e4a216ffab10c3f9bbb8202197b5586edf92523c7ab7ef27d7b92cf7be7d8d84',
                metrics=dict.fromkeys(store.METRICS,1),uaProfile=[300,800,6],lighthouse='13.6.0',
                chrome='Chrome/158.0.8127.36',clean=True,markedPrefetch=0,peak=1,traceBytes=100,
                externalBytes=300,brokerWaitUs=10,traceSha256='4'*64,logSha256='5'*64,
                presentation=dict(template=witness['kind'],locale=c.target(ix)['locale'] if ix else 'en',
                                  heading=witness['heading_sha256']),
                observations=dict(pauses=2,expected_fonts=0,complete_fonts=0,broker_operations=2,
                    local_images=0,local_terminals=0,local_rendered=0,broker_acks=2,broker_terminals=2,
                    observed_starts=2,rum_refused=0))
            store.validate_report(report,binding)
            raw=json.dumps(report,sort_keys=True)
            rows.append((c.PLAN,ix,'1',1,store.hash_blob(raw.encode()),'a'*64,'2','3',raw))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'model.sqlite'
            db=sqlite3.connect(path,isolation_level=None);self.addCleanup(db.close)
            check=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True);self.addCleanup(check.close)
            self.assertEqual(check.execute(store.SCHEMA_READ,('table',store.TABLE)).fetchall(),[])
            db.execute(store.DDL)
            self.assertEqual(check.execute(store.SCHEMA_READ,('table',store.TABLE)).fetchall(),[(store.DDL,)])
            writes=[];db.set_trace_callback(lambda s:writes.append(1) if s.startswith('INSERT INTO') else None)
            for i,row in enumerate(rows):
                with self.assertRaisesRegex(ValueError,'READBACK'): store.readback(check,row)
                store.record(db,row)
                # Simulate loss of the insert acknowledgement: read only on a second connection.
                self.assertEqual(store.readback(check,row),50+i)
                store.record(db,row)
                with self.assertRaisesRegex(ValueError,'CONFLICT'):store.record(db,(*row[:-1],'{}'))
                with self.assertRaisesRegex(ValueError,'READBACK'):store.readback(check,(*row[:4],'b'*64,*row[5:]))
            self.assertEqual(len(writes),15)
            self.assertEqual(check.execute(f'SELECT count(*) FROM {store.TABLE}').fetchone(),(15,))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(store.INSERT_ONE,(('b'*64),*rows[0][1:]))
            self.assertIsNone(store.RELEASE)

    def test_score_claim_without_retirement_stops(self):
        db=coordinator.open_ledger(':memory:');self.addCleanup(db.close)
        claimed=dict(index=1,state='SCORED_AWAITING_OFFICIAL',clean=True)
        out=coordinator.batch(db,(1,2),'1',lambda *_:claimed,500,clock=lambda:0)
        self.assertEqual(out[0],dict(index=1,state='UNCERTAIN',first='RETIREMENT',clean=False))
        self.assertEqual(out[1],dict(index=2,state='UNATTEMPTED'))
        review=coordinator.review_batches(db)
        self.assertEqual(review['retirementHolds'],[1])
        self.assertNotIn('VERIFIED',review['observed'].values())


if __name__ == '__main__':
    unittest.main(verbosity=2)
