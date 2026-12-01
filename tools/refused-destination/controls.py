"""Compare the exact candidate and parent with inert CDP events."""
from pathlib import Path
import importlib.util
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import launch
from destination import DestinationPage, RUM, destination_class
from half_controls import receiver
from method_evidence import START, PAUSE
from runtime import Stop
from sequence import RepeatedPage


# The Slot 89 helper imports the shared closed peer by its top-level name.
import controls as closed_peer
assert Path(closed_peer.__file__).resolve() == HERE.parent/'quoted-source'/'controls.py'

spec = importlib.util.spec_from_file_location('parent_method_controls', HERE.parent/'method-evidence'/'controls.py')
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)


def compare(side, verb, fields, url, expected=None, **kwargs):
    prev, facts, state = old.receive(RepeatedPage, side, verb, fields, url=url, **kwargs)
    new, enriched, after = old.receive(DestinationPage, side, verb, fields, url=url, **kwargs)
    assert prev == new and state == after
    if expected is not None:
        assert new == 'METHOD' and enriched.pop('documentedDestination') == expected
    assert facts == enriched
    if enriched:
        assert 'https:' not in json.dumps(enriched) and old.SECRET not in json.dumps(enriched)
    return new, enriched


def run():
    tail = old.SECRET
    samples = [(RUM, 'RUM'), (RUM+'/', 'RUM_SLASH'), (RUM+'?', 'RUM_QUERY'),
               (RUM+'/?', 'RUM_SLASH_QUERY'), (RUM+'?a=%2F&b='+tail, 'RUM_QUERY'),
               (RUM+'/?a=b/c?d', 'RUM_SLASH_QUERY')]
    other = [RUM+'#', RUM+'?a=b#x', RUM+'?bad%0', RUM+'?'+chr(10), RUM+'?x=ü', RUM+'?x=\\',
             RUM.upper(), RUM.replace('/rum','/%72um'), RUM.replace('/rum','/./rum'), RUM+'//',
             RUM+'-extra', RUM+'/else', RUM.replace('https:', 'http:'), RUM.replace('.dev/', '.dev:443/'),
             RUM.replace('staging.', 'www.'), RUM.replace('staging.', 'user@staging.'), old.OTHER,
             'https://cloudflareinsights.com/cdn-cgi/rum']
    samples += [(u,'OTHER') for u in other]
    assert destination_class(None)=='OTHER' and destination_class(RUM+'?'+'q'*8192)=='OTHER'
    edge=RUM+'?'+'q'*(8192-len(RUM)-1)
    assert destination_class(edge)=='RUM_QUERY'
    for url,label in samples:
        for side in (START,PAUSE):
            compare(side, 'POST', {'hasPostData':True,'postData':tail,'postDataEntries':[tail]}, url, label)
    for side in (START,PAUSE):
        assert compare(side,'GET',{'postData':''},RUM,'RUM')[1]['reason']=='BODY_SIGNAL_ONLY'
        assert compare(side,'POST',{},RUM,frame='different')[0]=='PY_FRAME'
        assert compare(side,'POST',{},RUM,sender='different')[0]=='NETWORK_OWNER'
        assert compare(side,'POST',{},RUM,prior=True)[1] is None
        assert compare(side,'GET',{},old.KNOWN)[0]=='RETURN'
    beacon='https://static.cloudflareinsights.com/beacon.min.js'
    def stack(w,p):
        p['initiator']={'type':'script','stack':{'callFrames':[{'url':beacon,'functionName':tail}]}}
        w.resources['known']=dict(method='GET',type='Script',pauseType='Script',url=beacon,
            ack=True,response=True,finished=True,handle='prior')
        w.broker_replies.add('prior')
        w.closed_dispatch.add('prior')
    for url,label in [(RUM,'RUM'),(old.OTHER,'OTHER')]:
        facts=compare(START,'POST',{},url,label,enrich=stack)[1]
        assert facts['directScriptMatch']=='MATCHED_DELIVERED_BEACON'
    w=receiver();w.__class__=DestinationPage
    w.source.pop=lambda:{'error':'METHOD'}
    try:w.process_broker()
    except Stop as exc:assert exc.args==('METHOD',)
    else:raise AssertionError('missing broker refusal')
    assert w.tally['firstMethod']==dict(site='BROKER_REPLY',side='UNKNOWN',method='UNKNOWN',reason='UNKNOWN')
    return dict(halfComparisons=2*len(samples),otherGuardOrBodyCases=10,scriptControls=2,
                brokerUnknown=True,allAdditionalReads=0)


if __name__=='__main__':
    print(json.dumps({'passed':True,'checks':run()}))
