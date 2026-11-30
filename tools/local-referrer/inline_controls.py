"""Inert source/ownership tests and real producer code with a modeled browser peer."""
from pathlib import Path
import json
import sys
from urllib.parse import quote_from_bytes
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from controls import entry,drive
from cache_controls import entry_case
from half_controls import receiver
from passive_fixture import PassiveFixture
from inline_image import FIXTURE_URL as URL,PIXELS,classify,fixture_source,representation
from runtime import Stop
from measure import DOC

def checks():
    def html(u):return ('<img src="'+u+'">').encode()
    doc=html(URL)
    assert fixture_source(doc,URL)
    assert not fixture_source(doc,URL+'x')
    for loc,text in [('OTHER_ATTRIBUTE','<span title="{}"></span>'),('STYLE_TEXT','<style>/* {} */</style>'),
                     ('SCRIPT_TEXT','<script type="text/plain">{}</script>'),('TEXT','<p>{}</p>'),
                     ('LITERAL_ELSEWHERE','<!-- {} -->'),('STYLE_ATTRIBUTE','<span style="{}"></span>')]:
        fact=classify(text.format(URL).encode(),URL)
        assert fact['location']==loc and not fixture_source(text.format(URL).encode(),URL)
    assert classify(doc+b'<p>'+URL.encode()+b'</p>',URL)['location']=='MULTIPLE_CONTEXTS'
    assert classify(html('data:image/svg+xml,'+quote_from_bytes(PIXELS,safe='')),URL)['imgEquivalent']=='ALTERNATE_SPELLING'
    for u in ('data:image/svg+xml,%GG','data:image/svg+xml;base64,QQ','data:text/plain,hello',
              'data:image/svg+xml;OTHER,neutral','data:image/svg+xml,%3Csvg%2F%3E','data:image/svg+xml,placeholder#part'):
        assert not fixture_source(html(u),u)
    for body in (b'\xff',b'0'*262145,None):assert classify(body,URL)['location']=='UNASSESSED'
    # Unknown/inert alternative structures never enter the closed acceptance lane.
    for edit in (b'<title>inert</title>',b'<g/>',b'<metadata/>',b'<desc/>',b'<!--neutral-->'):
        import base64
        u='data:image/svg+xml;base64,'+base64.b64encode(PIXELS.replace(b'</svg>',edit+b'</svg>')).decode()
        assert classify(html(u),u)['body']=='OTHER_UNVERIFIED' and not fixture_source(html(u),u)
    def setup():
        w=receiver();w.__class__=PassiveFixture;w.first_html=doc
        start=dict(requestId='local',frameId='f',loaderId='l',documentURL=DOC,type='Image',
                   request=dict(url=URL,method='GET',headers={}))
        return w,start
    def stop(f):
        try:f()
        except Stop:return
        raise AssertionError('required stop')
    for update in ({'frameId':'other'},{'loaderId':'other'},{'documentURL':'about:blank'},{'type':'Document'}):
        w,start=setup();stop(lambda:w.stage_event('Network.requestWillBeSent',{**start,**update},'s'))
        assert w.tally['pairMessagesWritten']==0
    for label in ('pause','duplicate','disk','worker','wrong_response','early_terminal','foreign','extra','no_doc','pause_first'):
        w,start=setup()
        if label=='no_doc':w.first_html=b'<html></html>'
        if label not in ('no_doc','pause_first'):w.stage_event('Network.requestWillBeSent',start,'s')
        method='Network.responseReceived'
        response=dict(url=URL,mimeType='image/svg+xml',status=200)
        p=dict(requestId='local',frameId='f',loaderId='l',type='Image',response=response)
        if label in ('pause','pause_first'):method='Fetch.requestPaused';p=dict(networkId='local',requestId='p',request=start['request'])
        if label in ('duplicate','no_doc'):method='Network.requestWillBeSent';p=start
        if label=='disk':response['fromDiskCache']=True
        if label=='worker':response['fromServiceWorker']=True
        if label=='wrong_response':response['url']=URL+'x'
        if label=='early_terminal':method='Network.loadingFinished'
        if label=='extra':p['hasExtraInfo']=True
        stop(lambda:w.stage_event(method,p,'other' if label=='foreign' else 's'))
        assert w.tally['pairMessagesWritten']==0 and not w.resources
    row=entry.service.receipt()
    with patch.object(PassiveFixture,'witness','OTHER_FETCH'):drive(PassiveFixture,row,'passive')
    local=row['producer']['localObservation']
    assert local['starts']==local['cacheMarkers']==local['responses']==local['terminals']==1 and local['pixels']=='MATCH'
    assert row['reads']==row['acks']==row['finished']==18 and row['pauses']==18
    denied=entry_case('cache_svg','DATA','SVG_DECLARED','Image','NONE')
    return dict(mode='MODELED_CDP_REAL_PRIVATE_BROKER',privateNetworkOps=row['reads'],local=local,
                scopedAndInertControls=True,liveEntryStillRefuses=denied['status'])
if __name__=='__main__':print(json.dumps(checks()))
