"""Modeled fixture receipts through the actual producer bundle and on-disk gate."""
import contextlib,io,json,os,sys,tempfile
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
import producer as app
from runtime import Stop

def basic(result):
    physical=dict(binary=app.BINARY,chrome='Chrome/158.0.8127.36',inside_boundary=True,page_bound=True,
                  clean_protocol=True,unit_collected=True,root_removed=True,unit_exit='CLEAN',
                  shutdown={'eof':True},paths={'missing':0})
    result['probe']=dict(physical,reads=0,renderer_sandbox=True)
    result['measurement']=dict(physical,reads=5,acks=5,finished=5,terminals=5,pauses=5,
        headerProjection={'pairs':5,'marked':1},trace_closed=True,trace_bytes=123,marked=1,
        custom_font=True,source_closed=True,source_removed=True,
        prefetchViews={'network':'Other','fetch':'Fetch','pauseMarked':True})
    result['fixture']=dict(version='13.6.0',fixtureScore=.3,
        metrics=dict.fromkeys(('first-contentful-paint','largest-contentful-paint','speed-index','total-blocking-time','cumulative-layout-shift'),1),
        transferBytes=dict.fromkeys(('DOCUMENT','STYLE','SCRIPT','FONT','PREFETCH'),10),
        profile='CLOSED_BROKER_MOBILE_SIMULATED',rttMs=300,throughputKbps=800,cpuSlowdownMultiplier=6,traceFrameMatched=True)

def run(canonical):
    scenarios=[
        ('all_pass','PASS',3),('visual','QUEUE_VISUAL',3),('visual_then_audit','TRACE_BIND',3),
        ('visual_then_pixel','LOCAL_FIXTURE',2),('visual_then_foreign','FOREIGN',2),
        ('visual_and_exit','BURST_PROOF',1),('visual_and_dispose','BURST_PROOF',1),
        ('visual_and_missing','BURST_PROOF',1),('visual_and_denied','BURST_PROOF',1),
        ('visual_and_replaced','UNIT_CLEANUP',1),('unproven_visual','BURST_PROOF',1),
        ('unknown_fault','UNKNOWN',1),('prefetch_absent','BURST_PREFETCH_PROOF',1),
        ('count_missing','BURST_PROOF',1),('trace_missing','BURST_PROOF',1),
        ('audit_missing','LOCAL_COMPLETION',3),('pixel_missing','LOCAL_RENDER',3),('plain_form','LOCAL_COMPLETION',3)]
    outcomes={}
    for case,want,count in scenarios:
        calls=[]
        def exercise(r):
            calls.append(1)
            r.update(deepcopy(canonical))
            t=r['producer']
            if len(calls)==1:
                if case.startswith('visual') or case=='unproven_visual':
                    r['custom_font']=False;t['queueVisual']['custom_font']=False
                if case=='unproven_visual':del t['queueVisual']
                if case=='visual_and_exit':r['unit_exit']='OTHER'
                if case=='visual_and_dispose':r['shutdown']['disposeAck']=False
                if case=='visual_and_missing':del r['root_removed']
                if case=='visual_and_denied':r['cdp_denied']=1
                if case=='visual_and_replaced':
                    try:raise Stop('FOREIGN')
                    finally:raise Stop('UNIT_CLEANUP')
                if case=='unknown_fault':raise ValueError('private-model-value')
                if case=='prefetch_absent':t['burstLink']['pauseMarked']=False
                if case=='count_missing':del t['http']
                if case=='trace_missing':del r['trace_closed']
            if len(calls)==2:
                if case=='visual_then_foreign':raise Stop('FOREIGN')
                t['localObservation']=dict(starts=1,cacheMarkers=1,responses=1,terminals=1,
                    source='FIRST_HTML_EXACT_FIXTURE_BYTES',pixels='FAIL' if case=='visual_then_pixel' else 'MATCH',
                    brokerOperations=0,dispositions=0)
            if len(calls)==3:
                if case=='visual_then_audit':raise Stop('TRACE_BIND')
                t['sourceForm']='QUOTED_LITERAL' if case=='plain_form' else 'QUOTED_HTML_REF'
                t['pixelResult']='MATCH' if case!='pixel_missing' else None
                t['localHeaderView']={'origin':'ABSENT','referer':'EMPTY_BY_POLICY'}
                t['joinedProof']=dict(local=1,network=18,starts=19,fixtureRGBA=True,actualLighthouse=case!='audit_missing')
        with tempfile.TemporaryDirectory() as tmp:
            env=dict(PATH=os.environ['PATH'],RUNNER_TEMP=tmp,GITHUB_RUN_ID='111',GITHUB_JOB='staging',GITHUB_SHA='a'*40)
            out=io.StringIO()
            with patch.dict(os.environ,env,clear=True),patch.object(sys,'argv',['producer.py','--closed']),patch.object(app.service,'admission',return_value=None),patch.object(app.closed.collector,'collect',basic),patch.object(app.service,'exercise',exercise),contextlib.redirect_stdout(out):
                code=app.main()
            assert 'private-model-value' not in out.getvalue()
            v=json.loads(out.getvalue())
            assert (v['status'],len(calls))==(want,count),(case,v['status'],len(calls))
            passed=case=='all_pass'
            d=Path(tmp)/'pagebench-staging-111'
            assert (code==0)==passed and (d/'closed.json').exists()==passed
            assert sorted(x.name for x in d.iterdir())==(['closed.json'] if passed else [])
            if case.startswith('visual_then') or case=='visual':
                assert v['firstClosedFault']=={'phase':'CLOSED_QUEUE','status':'QUEUE_VISUAL'}
            if case=='visual_and_replaced':
                assert v['closedFixtures']['CLOSED_QUEUE']['faultChainOuterFirst']==['UNIT_CLEANUP','FOREIGN']
            if case=='visual':
                assert v['closedProof']['percentPixels']=='NATIVE_SIZE_TWO_COLORS_MATCH'
            outcomes[case]=dict(status=want,subsequentFixtures=count-1,grantFile=passed)
    return outcomes
