"""Real pipes, scorer and broker dispatcher. Only synthetic events and a no-network body source."""
from pathlib import Path
import contextlib
import io
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import types
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import producer as entry
from measure import Broker,Measure,DOC,VISIBLE
from runtime import Stop
prior=runpy.run_path(str(HERE.parent/'context-retirement'/'controls.py'))
fixture='http://127.0.0.1:47500'
urls={fixture+a:b for a,b in zip(('/fixture','/fixture.css','/fixture.js','/font-a.ttf','/closed-prefetch.txt'),
       (DOC,*('https://staging.hirameki.dev/_nuxt/'+x for x in ('demo.css','demo.js','font.woff2','lazy.js'))))}
class FixtureBroker(Broker):
    def __init__(self):
        self.child=subprocess.Popen([shutil.which('node'),str(HERE/'fixture-source.mjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL,close_fds=True,env={'PATH':'/usr/bin:/bin'},cwd='/')
        self.buf=bytearray();self.bound=False

def peer(case):
    visual_case=case if case in ('burst_no_font','burst_not_visible','burst_bad_font') else None
    if visual_case:case='burst'
    stream,out=sys.stdin.buffer,sys.stdout.buffer;pending={};held=[];doc_terminals=[]
    from burst_peer import BurstPeer
    burst=BurstPeer(lambda pkt:out.write(prior['encode'](pkt)),case=='observer35')
    class Reader:
        data=bytearray()
        def read(self,count):
            while not self.data:
                raw=bytearray()
                while len(raw)<1000000:
                    ch=stream.read(1)
                    if not ch:return b''
                    if ch==b'\0':break
                    raw.extend(ch)
                c=json.loads(raw);m=c['method'];p=c['params']
                if case in ('burst','burst_cancel','observer35','passive','percent','percent_nopixel') and m=='Fetch.fulfillRequest':
                    burst.fulfill(c)
                    if case in ('passive','percent','percent_nopixel') and p['requestId']=='p0':
                        from inline_image import FIXTURE_URL,PIXELS
                        if case in ('percent','percent_nopixel'):
                            import base64,re
                            from svg_policy import passive_bytes
                            body=base64.b64decode(p['body'],validate=True).decode('utf8')
                            raw_src=re.search(r'src="(data:image/svg\+xml,[^"]+)"',body)[1]
                            assert raw_src.count('&#39;')==2 and raw_src.count('&')==2
                            FIXTURE_URL=raw_src.replace('&#39;',"'")
                            PIXELS=passive_bytes(FIXTURE_URL)
                            self.fixture_url=FIXTURE_URL
                        nid='closed-inline'
                        common=dict(requestId=nid,frameId='top',loaderId='measured',type='Image')
                        burst.event('Network.requestWillBeSent',dict(**common,documentURL=DOC,request={'url':FIXTURE_URL,'method':'GET','headers':{'Referer':''},'referrerPolicy':'strict-origin-when-cross-origin'}))
                        burst.event('Network.requestServedFromCache',{'requestId':nid})
                        burst.event('Network.responseReceived',dict(**common,response={'url':FIXTURE_URL,'mimeType':'image/svg+xml','status':200,'headers':{}}))
                        burst.event('Network.dataReceived',dict(requestId=nid,dataLength=len(PIXELS)))
                        burst.event('Network.loadingFinished',dict(requestId=nid,encodedDataLength=0))
                    if case=='burst_cancel' and p['requestId']=='p0':burst.event('Network.loadingFailed',{'requestId':'17','canceled':True})
                    out.flush();continue
                if case in ('percent','percent_nopixel') and m=='Page.createIsolatedWorld':
                    assert p=={'frameId':'top','worldName':'PagebenchPassiveImageV4'}
                    out.write(prior['encode']({'id':c['id'],'sessionId':c['sessionId'],'result':{'executionContextId':17}}))
                    out.flush();continue
                if case in ('percent','percent_nopixel') and m=='Runtime.evaluate' and p.get('contextId')==17:
                    from local_measure import pixel_expression
                    assert c['sessionId']=='page-session' and p==dict(contextId=17,returnByValue=True,timeout=2000,
                        allowUnsafeEvalBlockedByCSP=False,expression=pixel_expression([self.fixture_url],True))
                    model=subprocess.run([shutil.which('node'),str(HERE/'pixel-peer.mjs')],
                        input=json.dumps(dict(case=case,expression=p['expression'],url=self.fixture_url)).encode(),
                        capture_output=True,check=True,timeout=5,close_fds=True,env={'LANG':'C'})
                    out.write(prior['encode']({'id':c['id'],'sessionId':c['sessionId'],'result':{'result':{'type':'object','value':json.loads(model.stdout)}}}))
                    out.flush();continue
                if m=='Runtime.evaluate' and case=='passive' and 'img#pb-inline' in p['expression']:
                    out.write(prior['encode']({'id':c['id'],'sessionId':c['sessionId'],'result':{'result':{'type':'boolean','value':True}}}))
                    out.flush()
                    continue
                pending[c['id']]=(m,p)
                if m=='Runtime.enable':c['method']='DOM.enable'
                if m=='Page.navigate':assert p['url']==DOC
                if m=='Fetch.failRequest':
                    if case=='burst_cancel':continue
                    return b''
                self.data.extend(json.dumps(c).encode()+b'\0')
            v=self.data[:count];del self.data[:count];return bytes(v)
    class Writer:
        def write(self,data):
            for chunk in data.split(b'\0')[:-1]:
                obj=json.loads(chunk);m=obj.get('method');p=obj.get('params',{});r=obj.get('result')
                cmd,cp=pending.pop(obj['id'],(None,{})) if 'id' in obj else (None,{})
                if case.startswith('cache_') and m=='Network.loadingFinished' and p.get('requestId')=='0':
                    doc_terminals.append(obj)
                    continue
                if m in ('Network.requestWillBeSent','Fetch.requestPaused'):
                    req=p['request'];req['url']=urls[req['url']]
                    if 'documentURL' in p:p['documentURL']=DOC
                    if m=='Fetch.requestPaused' and p['networkId']=='0':
                        if case=='missing':del p['networkId']
                        if case=='foreign':obj['sessionId']='ui-session'
                        if case=='post':req['method']='POST'
                        if case=='duplicate':req['headers'].update({'X-Omit':'sentinel-private','x-omit':'redacted'})
                        if case=='authority':req['headers']['Host']='sentinel-private.invalid'
                    if (p.get('networkId',p['requestId']) not in ('0','p0')):
                        if case not in ('burst','burst_cancel','observer35','passive','percent','percent_nopixel'):held.append(obj)
                        continue
                if m=='Network.responseReceived':
                    h=p['response'];h['url']=urls[h['url']]
                    if p['requestId']=='4':h['mimeType']='text/javascript'
                if cmd=='Runtime.evaluate' and visual_case=='burst_not_visible' and cp['expression']==VISIBLE:
                    r['result']['value']=False
                if cmd=='CSS.getPlatformFontsForNode' and visual_case in ('burst_no_font','burst_bad_font'):
                    r['fonts']=[{'isCustomFont':False,'glyphCount':1}] if visual_case=='burst_no_font' else [{'glyphCount':1}]
                if cmd=='Runtime.evaluate' and 'function sampleState' in cp['expression']:
                    r['result']['value']={'state':'ORIGINAL_CONTENT','error_status':None}
                if cmd=='Fetch.fulfillRequest' and cp['requestId']=='p0' and case.startswith('cache_'):
                    out.write(prior['encode'](obj))
                    ref,kind={
                        'cache_inline':('data:image/png;base64,AA==','Image'),
                        'cache_svg':('data:image/svg+xml,%3Csvg%2F%3E','Image'),
                        'cache_nuxt':('https://staging.hirameki.dev/_nuxt/not-published.js?private-value','Script'),
                        'cache_other':('https://private.invalid/undisclosed','Image'),
                        'cache_doc':(DOC,'Document')}[case]
                    n='synthetic-cache-id'
                    event=dict(requestId=n,frameId='top',loaderId='measured',documentURL=DOC,type=kind,
                               request=dict(url=ref,method='GET',headers={}))
                    for name,params in [('requestWillBeSent',event),('requestServedFromCache',{'requestId':n})]:
                        out.write(prior['encode']({'method':'Network.'+name,'params':params,'sessionId':'page-session'}))
                    for terminal in doc_terminals:out.write(prior['encode'](terminal))
                    doc_terminals.clear()
                    continue
                if cmd=='Fetch.fulfillRequest' and cp['requestId']=='p0':
                    for w in held:out.write(prior['encode'](w))
                    held.clear()
                out.write(prior['encode'](obj))
            return len(data)
        def flush(self):out.flush()
    with patch.object(sys,'stdin',types.SimpleNamespace(buffer=Reader())),patch.object(sys,'stdout',types.SimpleNamespace(buffer=Writer())):
        prior['scripted_peer']('MEASURE','ok')

def drive(wire,row,case):
    p=subprocess.Popen([sys.executable,'-I','-B',__file__,'--peer',case],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL,env={'PATH':str(Path(shutil.which('node')).parent)+':/usr/bin:/bin'},close_fds=True)
    try:
        w=wire(p,row,{});w.exercise();w.drain();assert w.ended()
    finally:
        p.stdin.close()
        try:p.wait(timeout=2)
        except subprocess.TimeoutExpired:p.kill();p.wait()
        p.stdout.close()

def controls():
    results={}
    from burst import native_gate
    def burst_exercise(row):
        row.update(binary=entry.BINARY,inside_boundary=True)
        drive(entry.service.Wire,row,'burst')
        row.update(unit_collected=True,root_removed=True,unit_exit='CLEAN',path_coverage='FIXTURE_SESSION_RECONCILED')
    with patch.object(entry.service,'exercise',burst_exercise):
        results['modeled_burst']=native_gate(entry.service,entry.BINARY,entry.service.receipt(),'OTHER_FETCH')
        assert results['modeled_burst']['pairedPrefetchViews']==1
        assert results['modeled_burst']['link']==dict(network='Other',fetch='Fetch',pauseMarked=True,responseType='Fetch')

    from burst import BurstMeasure
    row=entry.service.receipt()
    try:
        with patch.object(BurstMeasure,'witness','OTHER_FETCH'):drive(BurstMeasure,row,'burst_cancel')
    except Stop as e:assert str(e)=='CANCELLED',(e,row['producer'])
    else:raise AssertionError('cancellation')
    t=row['producer']
    assert t['brokerClosed'] and t['http']==1 and row['cdp_denied']==17 and t['unconfirmedDispositions']==0
    assert len([v for v in t['denials'] if v['phase']=='CLEANUP_DISPOSITION'])==17
    results['burst_cancel']=dict(closed=True,http=1,sent=row['cdp_denied'],unconfirmed=t['unconfirmedDispositions'])
    for case,want in [('positive','TRACE_BIND'),('missing','PY_NETWORK_ABSENT'),('foreign','NETWORK_OWNER'),('post','METHOD'),('duplicate','HEADER_DUPLICATE'),('authority','HEADER_AUTHORITY')]:
        with tempfile.TemporaryDirectory() as tmp:
            env={'RUNNER_TEMP':tmp,'GITHUB_RUN_ID':'101','GITHUB_JOB':'staging','GITHUB_SHA':'a'*40}
            with patch.dict(os.environ,env),patch.object(Measure,'broker_class',FixtureBroker):
                scope=entry.identity();directory=Path(tmp)/'pagebench-staging-101';directory.mkdir()
                for name,record in [('closed',{**scope,'inlineControl':'PERCENT_AND_RECT_RENDERED','pairWitness':'OTHER_FETCH'}),('jit',{**scope,'inlineControl':'PERCENT_AND_RECT_RENDERED','pairWitness':'OTHER_FETCH','issued':int(time.time()*1000)})]:
                    entry.private_write(directory/(name+'.json'),json.dumps(record).encode())
                def exercise(row):
                    row.update(binary=entry.BINARY,inside_boundary=True)
                    drive(entry.service.Wire,row,case)
                    row.update(unit_exit='CLEAN',unit_collected=True,root_removed=True)
                out=io.StringIO()
                with patch.object(entry.service,'admission',return_value=None),patch.object(entry.service,'exercise',exercise),patch.object(sys,'argv',['producer.py','--staging']),contextlib.redirect_stdout(out):
                    rc=entry.main()
                r=json.loads(out.getvalue())
                assert 'sentinel-private' not in out.getvalue() and r['pathCoverage']=='OBSERVED_ONLY'
                if case in ('duplicate','authority'):
                    assert r['network']['denials'][0]==dict(reason=want,phase='REFUSAL',pathRef='P001',publicPath='/ja/',route='DOCUMENT',type='Document')
                    assert r['dispositionsSent']==1
                assert rc==1 and r['status']==want and not (directory/'pagebench-cli-measurement-v2.json').exists(),(case,r)
                if case=='positive':
                    assert r['network']['http']==r['network']['ack']==r['network']['finished']==5 and r['network']['brokerClosed'] and r['network']['marked']==1,r
                else:assert r['network']['http']==0,r
                assert 'dummy' not in out.getvalue() and 'https:' not in out.getvalue()
                try:entry.use_once(directory,scope)
                except Stop as e:assert str(e)=='CONSUMED'
                else:raise AssertionError('replay')
                results[case]={'result':r['status'],'responses':r['network']['http'],'acks':r['network']['ack'],'terminals':r['network']['finished']}
    print(json.dumps({'passed':True,'mode':'MODELED_CDP_REAL_PIPES','cases':results},separators=(',',':')))
if __name__=='__main__':
    if sys.argv[1:2]==['--peer']:peer(sys.argv[2])
    else:controls()
