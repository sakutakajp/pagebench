"""Compare Slot 88 and the selected staging receiver with identical inert inputs."""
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
import launch
from controls import drive, FixtureBroker
from half_controls import receiver
from history_page import HistoryPage
from method_evidence import MethodPage, START, PAUSE
from runtime import Stop

SECRET='private-control-value'
OTHER='https://staging.hirameki.dev/'+SECRET+'?'+SECRET
KNOWN='https://staging.hirameki.dev/ja/'
NO_METHOD=object()

def receive(cls, side, verb, fields, *, url=OTHER, frame='f', sender='s', prior=False, enrich=None):
    w=receiver();w.__class__=cls;w.local={};w.r['page_bound']=True;w.tally['stage']='NAVIGATION'
    writes=[]
    w.send=lambda m,p,s:writes.append((m,p,s))
    if prior:w.tally['denials'].append({'phase':'REFUSAL','reason':'OTHER'})
    req=dict(headers={},url=url,**fields)
    if verb is not NO_METHOD:req['method']=verb
    p=dict(frameId=frame,request=req)
    if side==START:p.update(requestId='n',type='XHR',loaderId='l',documentURL=w.navigation)
    else:p.update(requestId='handle',networkId='n',resourceType='XHR')
    if enrich:enrich(w,p)
    try:
        w.event(side,p,sender);status='RETURN'
    except Stop as exc:status=str(exc)
    except KeyError:status='KEY_ERROR'
    facts=w.tally.pop('firstMethod',None)
    # Holds on an incomplete allowed half too. Never inspect a body or header value.
    assert w.tally['pairMessagesWritten']==w.tally['http']==w.tally['ack']==0
    return status,facts,(w.tally,w.r['paths'],w.r['cdp_denied'],w.cut,writes,len(w.waits),len(w.log))

def cases():
    rows=[
        ('POST',{},'VERB_ONLY','POST'),('get',{},'VERB_ONLY','OTHER'),
        ('',{},'VERB_ONLY','UNKNOWN'),(None,{},'VERB_ONLY','UNKNOWN'),
        ({}, {},'VERB_ONLY','UNKNOWN'),(SECRET,{},'VERB_ONLY','OTHER'),
        ('GET',{'postData':''},'BODY_SIGNAL_ONLY','GET'),
        ('HEAD',{'postDataEntries':[]},'BODY_SIGNAL_ONLY','HEAD'),
        ('GET',{'hasPostData':True},'BODY_SIGNAL_ONLY','GET'),
        ('POST',{'hasPostData':False,'postData':SECRET},'VERB_AND_BODY_SIGNAL','POST'),
        ('OPTIONS',{'postDataEntries':[SECRET]},'VERB_AND_BODY_SIGNAL','OPTIONS'),
        ('PATCH',{'hasPostData':None},'VERB_ONLY','PATCH'),
        ('GET',{'hasPostData':SECRET},'BODY_SIGNAL_ONLY','GET'),
        ('DELETE',{'hasPostData':False,'postDataEntries':None},'VERB_AND_BODY_SIGNAL','DELETE'),
        ('PUT',{'hasPostData':[]},'VERB_ONLY','PUT'),('TRACE',{},'VERB_ONLY','TRACE'),
        ('CONNECT',{},'VERB_ONLY','CONNECT')]
    for side in (START,PAUSE):
        for verb,fields,why,enum in rows:
            old,empty,state=receive(HistoryPage,side,verb,fields)
            new,facts,now=receive(MethodPage,side,verb,fields)
            assert old==new=='METHOD' and state==now and empty is None
            assert facts['reason']==why and facts['method']==enum and facts['side']==('START' if side==START else 'PAUSE')
            assert facts['sender']==facts['frame']=='EXPECTED' and facts['loaderField']==('EXPECTED' if side==START else 'ABSENT')
            assert facts['pageBound'] and facts['granted'] and not facts['closing']
            assert facts['postDataKey']==('postData' in fields) and facts['postDataEntriesKey']==('postDataEntries' in fields)
            flag=fields.get('hasPostData')
            assert facts['hasPostData']==('ABSENT' if 'hasPostData' not in fields else 'TRUE' if flag is True else 'FALSE'
                if flag is False else 'NONBOOL_TRUTHY' if flag else 'NONBOOL_FALSY')
            assert SECRET not in json.dumps(facts) and 'https:' not in json.dumps(facts)
            assert state[2]==(1 if side==PAUSE else 0)
        for verb,kw,expected in [('GET',{},'RETURN'),('HEAD',{},'RETURN'),(NO_METHOD,{},'KEY_ERROR'),
                ('POST',{'frame':'different'},'PY_FRAME'),('POST',{'sender':'different'},'NETWORK_OWNER'),
                ('POST',{'prior':True},'METHOD')]:
            old,empty,state=receive(HistoryPage,side,verb,{},url=KNOWN,**kw)
            new,facts,now=receive(MethodPage,side,verb,{},url=KNOWN,**kw)
            assert old==new==expected and empty is facts is None and now==state
    # Synthetic prior delivery, without issuing any request. The receiver reads only finite facts.
    sources=[
        ('https://static.cloudflareinsights.com/beacon.min.js','ok',START,'MATCHED_DELIVERED_BEACON'),
        ('https://staging.hirameki.dev/_nuxt/entry.js','ok',START,'MATCHED_DELIVERED_NUXT_SCRIPT'),
        ('https://staging.hirameki.dev/_nuxt/entry.js','not-finished',START,'UNCONFIRMED'),
        ('https://staging.hirameki.dev/_nuxt/entry.js','duplicate',START,'UNCONFIRMED'),
        ('https://staging.hirameki.dev/_nuxt/entry.js','different',START,'UNCONFIRMED'),
        ('https://staging.hirameki.dev/_nuxt/entry.js','no-reply',START,'UNCONFIRMED'),
        ('https://staging.hirameki.dev/_nuxt/entry.js','ok',PAUSE,'UNOBSERVED')]
    for url,case,side,want in sources:
        def enrich(w,p):
            p['initiator']={'type':'script','stack':{'callFrames':[{'url':url if case!='different' else url+'?'+SECRET,'functionName':SECRET}]}}
            row=dict(url=url,type='Script',pauseType='Script',handle='h0',method='GET',ack=True,
                     response=True,finished=case!='not-finished')
            w.resources['known']=row
            if case=='duplicate':w.resources['also']=row.copy()
            if case!='no-reply':w.broker_replies.add('h0')
            w.closed_dispatch.add('h0')
        facts=receive(MethodPage,side,'POST',{},enrich=enrich)[1]
        assert facts['directScriptMatch']==want and SECRET not in json.dumps(facts)
    w=receiver();w.__class__=MethodPage
    w.source.pop=lambda:{'error':'METHOD'}
    try:w.process_broker()
    except Stop as e:assert e.args==('METHOD',)
    else:raise AssertionError('broker stop')
    assert w.tally['firstMethod']==dict(site='BROKER_REPLY',side='UNKNOWN',method='UNKNOWN',reason='UNKNOWN')
    return dict(envelopeComparisons=len(rows)*2,unchangedOtherAndFirstOnly=12,scriptAttributionControls=len(sources),brokerUnknown=True)

def modeled(cls,case):
    prod=launch.producer
    env=dict(PATH=os.environ['PATH'],LANG='C',GITHUB_RUN_ID='123',GITHUB_SHA='a'*40,GITHUB_JOB='staging')
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{**env,'RUNNER_TEMP':tmp},clear=True):
        scope=prod.identity();directory=Path(tmp)/'pagebench-staging-123';directory.mkdir()
        for name,extra in [('closed',{}),('jit',dict(issued=int(time.time()*1000)))]:
            prod.private_write(directory/(name+'.json'),json.dumps({**scope,'inlineControl':'PERCENT_AND_RECT_RENDERED',
                'pairWitness':'OTHER_FETCH',**extra}).encode())
        def exercise(row):
            selected=prod.service.Wire
            def wire(*args):
                w=selected(*args);assert type(w) is cls
                w.broker_class=FixtureBroker
                return w
            row.update(binary=prod.BINARY,inside_boundary=True)
            try:drive(wire,row,case)
            finally:row.update(unit_exit='CLEAN',unit_collected=True,root_removed=True)  # modeled OS
        out=io.StringIO()
        with patch.object(prod.service,'admission'),patch.object(prod.service,'exercise',exercise),patch.object(prod,'LocalMeasure',cls),patch.object(sys,'argv',['launch.py','--staging']),contextlib.redirect_stdout(out):
            code=launch.main() if cls is MethodPage else prod.main()
        assert code==1 and (directory/'consumed').is_file() and not (directory/'pagebench-cli-measurement-v2.json').exists()
        safe=json.loads(out.getvalue())
        assert SECRET not in out.getvalue() and 'https:' not in out.getvalue()
        safe['network'].pop('brokerWaitUs');safe['network'].pop('queueWaitUs',None)
        return safe

def main():
    report=cases()
    for case,want,n in [('post','METHOD',0),('positive','TRACE_BIND',5)]:
        old=modeled(HistoryPage,case);new=modeled(MethodPage,case);facts=new['network'].pop('firstMethod',None)
        assert old==new and new['network']['brokerClosed'] and new['status']==want
        assert new['network']['http']==new['network']['ack']==new['network']['finished']==n
        assert (facts is None) if n else (facts['side']=='PAUSE' and facts['method']=='POST' and facts['reason']=='VERB_ONLY')
        report[case]=dict(status=want,dispositionsWritten=new['dispositionsSent'],brokerClosed=True,
                          httpAckFinished=n,artifact=False,methodEvidence=facts)
    print(json.dumps(dict(passed=True,tests=report)))
if __name__=='__main__':main()
