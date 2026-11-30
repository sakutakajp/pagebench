"""Run modeled cache notifications through the real public entry and memory-only broker."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from controls import DOC,FixtureBroker,Measure,drive,entry
from half_controls import receiver
from runtime import Stop

def entry_case(name,domain,route,kind,prior):
    with tempfile.TemporaryDirectory() as temp:
        env=dict(PATH=os.environ['PATH'],LANG='C',RUNNER_TEMP=temp,GITHUB_RUN_ID='101',GITHUB_JOB='staging',GITHUB_SHA='a'*40)
        def exercise(row):drive(entry.service.Wire,row,name)
        with patch.dict(os.environ,env,clear=True),patch.object(Measure,'broker_class',FixtureBroker):
            scope=entry.identity();directory=Path(temp)/'pagebench-staging-101';directory.mkdir()
            for f,record in [('closed',{**scope,'inlineControl':'PERCENT_AND_RECT_RENDERED','pairWitness':'OTHER_FETCH'}),
                             ('jit',{**scope,'inlineControl':'PERCENT_AND_RECT_RENDERED','pairWitness':'OTHER_FETCH','issued':int(time.time()*1000)})]:
                entry.private_write(directory/(f+'.json'),json.dumps(record).encode())
            out=io.StringIO()
            with patch.object(entry.service,'admission',return_value=None),patch.object(entry.service,'exercise',exercise),patch.object(sys,'argv',['producer.py','--staging']),contextlib.redirect_stdout(out):
                code=entry.main()
            r=json.loads(out.getvalue());t=r['network']
            if name=='cache_svg':
                assert code==1 and r['status']=='LOCAL_OBSERVATION' and t['localFault']['reason']=='NAMESPACE'
                assert t['pairMessagesWritten']==t['http']==t['ack']==1 and t['finished']==0
                assert not (directory/'pagebench-cli-measurement-v2.json').exists()
                assert 'data:image' not in out.getvalue() and 'synthetic-cache-id' not in out.getvalue()
                return dict(status=r['status'],report=False)
            assert 'observationFault' in t,(name,r['status'],t.get('stage'))
            obs=t['observationFault'];fact=obs['cacheStart']
            assert code==1 and r['status']=='NETWORK_GAP' and obs['branch']=='CACHE_WITHOUT_BROKER_PROOF'
            assert obs['idState']=='PENDING' and obs['ownedSession'] and obs['hasStart'] and not obs['hasPause']
            assert (fact['destination'],fact['route'],fact['resourceType'],fact['priorExact'])==(domain,route,kind,prior),(fact,prior)
            assert fact['start']=='OWNED_NETWORK_START' and fact['bodySource']=='UNVERIFIED'
            assert t['pairMessagesWritten']==t['http']==t['ack']==1 and not t['finished'] and t['brokerClosed'],(name,t['pairMessagesWritten'],t['http'],t['ack'],t['finished'])
            assert r['pathCoverage']=='OBSERVED_ONLY' and t['denials'][0]['pathRef']=='UNKNOWN'
            assert not (directory/'pagebench-cli-measurement-v2.json').exists()
            assert not any(k in out.getvalue() for k in ('synthetic-cache-id','private-value','not-published','private.invalid','data:image','AA==','https:'))
            return dict(status=r['status'],fact=fact,cachePairWrites=0,cacheReplies=0,cacheTerminals=0,report=False)

def state_controls():
    from measure import safe_route
    from cache_facts import pending_start_facts
    n='new';url='https://image.hirameki.dev/secret-path.png?private=value'
    start=dict(requestId=n,frameId='f',loaderId='l',documentURL=DOC,type='Image',request={'url':url,'method':'GET'})
    old=dict(url=url,method='GET',type='Image',handle='old')
    def facts(rows,replies=(),s=start):
        return pending_start_facts(n,'f','l',{n:{'start':s}},rows,replies,safe_route)
    for state,row,replies in [('PAIRED_ONLY',old,()),('BROKER_REPLY',old,('old',)),
            ('FULFILL_ACK',dict(old,ack=True),('old',)),('COMPLETED',dict(old,ack=True,response=True,finished=True),('old',))]:
        f=facts({'another':row},replies)
        assert f['priorExact']==state and f['bodySource']=='UNVERIFIED'
    assert facts({'a':old,'b':old})['priorExact']=='MULTIPLE'
    for row in (dict(old,method='HEAD'),dict(old,url=url+'x'),dict(old,type='Font')):
        assert facts({'other':row})['priorExact']=='NONE'
    assert facts({n:old})['priorExact']=='NONE'
    waits={n:{'start':start}}
    for key,frame,count in [('other1','foreign','NONE'),('other2','f','ONE'),('other3','f','MULTIPLE')]:
        waits[key]={'start':dict(start,requestId=key,frameId=frame)}
        obs=pending_start_facts(n,'f','l',waits,{},set(),safe_route)
        assert obs['otherPendingStarts']==count and obs['priorExact']=='NONE'
    for change in ({'requestId':'other'},{'frameId':'other'},{'loaderId':'other'},{'documentURL':'other'}):
        f=facts({'other':old},s=dict(start,**change));assert f['start']=='OWNER_CONFLICT' and f['priorExact']=='UNASSESSED'
    for url,dest,route in [('data:image/svg+xml,<svg/>','DATA','SVG_DECLARED'),('data:text/html,private','DATA','OTHER_DATA'),
                     ('data:image/png;base64,nonsense','DATA','RASTER_DECLARED'),
                     ('blob:https://staging.hirameki.dev/private','OTHER_LOCAL_SCHEME','UNKNOWN'),
                     ('https://user:private@staging.hirameki.dev/','OTHER_HTTPS','UNKNOWN'),
                     ('https://staging.hirameki.dev:444/private','OTHER_HTTPS','UNKNOWN'),
                     ('https://staging.hirameki.dev.attacker.invalid/private','OTHER_HTTPS','UNKNOWN')]:
        f=facts({},s=dict(start,request={'url':url,'method':'GET'}))
        assert (f['destination'],f['route'],f['bodySource'])==(dest,route,'UNVERIFIED')
    for name,session,nid in [('foreign','foreign',n),('missing','s',None),('stale','s','unknown')]:
        w=receiver();w.waits[n]={'start':start,'born':time.monotonic()}
        try:w.stage_event('Network.requestServedFromCache',{'requestId':nid,'request':{'url':DOC},'type':'Document'},session)
        except Stop:pass
        else:raise AssertionError(name)
        o=w.tally['observationFault']
        if name=='foreign':assert 'cacheStart' not in o
        else:assert o['cacheStart']['start']=='ABSENT'
        assert w.cut and not w.tally['pairMessagesWritten'] and w.tally['denials'][0]['pathRef']=='UNKNOWN'
    return True

if __name__=='__main__':
    cases={name:entry_case('cache_'+name,*args) for name,args in {
        'inline':('DATA','RASTER_DECLARED','Image','NONE'),
        'nuxt':('STAGING','STAGING_NUXT_ASSET','Script','NONE'),
        'other':('OTHER_HTTPS','UNKNOWN','Image','NONE'),
        'doc':('STAGING','DOCUMENT','Document','FULFILL_ACK')}.items()}
    print(json.dumps(dict(mode='MODELED_CDP_PUBLIC_ENTRY_REAL_PRIVATE_BROKER',cases=cases,stateControls=state_controls())))
