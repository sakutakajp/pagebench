"""Private pipes and real offline joint auditor with modeled browser notifications."""
from pathlib import Path
import sys,json
from urllib.parse import quote
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from controls import entry,drive
from half_controls import receiver
from local_measure import LocalMeasure,PercentFixture,pixel_verdict
from stage_single import auditor
from measure import DOC
from svg_policy import passive_bytes,validate_source,Unsupported
from runtime import Stop
svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 2"><g fill="#318b4e"><rect width="2" height="2"/><path d="M0 0L1 1Z"/></g></svg>'
as_url=lambda body:'data:image/svg+xml,'+quote(body,safe='')
uri=as_url(svg);html=('<main><img src="'+uri+'"></main>').encode()
def controls():
    assert validate_source(html,uri)==svg.encode()
    def remote(value):return {'result':{'type':'object','value':value}}
    reply_cases=[(None,1,'EVAL_ENVELOPE'),({'result':{}},1,'EVAL_ENVELOPE'),
                 ({**remote(['MATCH']),'exceptionDetails':{}},1,'EVAL_EXCEPTION'),
                 (remote([]),1,'EVAL_COUNT'),(remote(['MATCH']),2,'EVAL_COUNT'),
                 (remote([1]),1,'EVAL_ENVELOPE'),(remote(['inert-private']),1,'EVAL_ENVELOPE'),
                 (remote(['MATCH','SELECTION']),2,'SELECTION'),(remote(['MATCH','MATCH']),2,'MATCH')]
    assert all(pixel_verdict(reply,count)==expected for reply,count,expected in reply_cases)
    rejects=[
        ('PERCENT_FORM',uri+'%0'),('PERCENT_FORM',uri+'#fragment'),
        ('DECLARATION_OR_ENTITY',as_url('<!DOCTYPE svg>'+svg)),
        ('DECLARATION_OR_ENTITY',as_url('<?neutral?>'+svg)),
        ('DECLARATION_OR_ENTITY',as_url(svg.replace('<g ','<g id="&amp;" '))),
        ('NAMESPACE',as_url(svg.replace('www.w3.org','example.invalid'))),
        ('XML',as_url(svg[:-1])),('ELEMENT',as_url(svg.replace('<g ','<title ').replace('</g>','</title>'))),
        ('ATTRIBUTE',as_url(svg.replace('<g ','<g style="" '))),
        ('ATTRIBUTE',as_url(svg.replace('<g ','<g href="" '))),
        ('ATTRIBUTE',as_url(svg.replace('<g ','<g onclick="" '))),
        ('PAINT',as_url(svg.replace('#318b4e','inherit'))),
        ('GEOMETRY',as_url(svg.replace('M0 0','M0,,,0'))),('GEOMETRY',as_url(svg.replace('height="2"','height="3000"'))),
        ('PATH_COMMAND',as_url(svg.replace('L1 1','A1 1'))),
        ('NESTING',as_url(svg.replace('width="2" height="2"/>','width="2" height="2"><g/></rect>'))),
        ('STRUCTURE_LIMIT',as_url(svg.replace('<rect','<g>'*6+'<rect').replace('</g>','</g>'*7)))]
    for why,u in rejects:
        try:passive_bytes(u)
        except Unsupported as exc:assert str(exc)==why,(why,str(exc))
        else:raise AssertionError(why)
    for why,doc in [('SOURCE_MISSING',b'<main></main>'),('AMBIGUOUS_SOURCE',html+html),
                    ('AMBIGUOUS_SOURCE',html.replace(b'<img ',b'<img srcset="" ')),
                    ('AMBIGUOUS_SOURCE',html.replace(b'<img ',b'<img src="" '))]:
        try:validate_source(doc,uri)
        except Unsupported as exc:assert str(exc)==why
        else:raise AssertionError(why)
    def state():
        w=receiver();w.__class__=LocalMeasure;w.local={}
        w.first_html=html;w.first_html_id='main'
        w.resources['main']=dict(type='Document',url=DOC,ack=True,handle='h0')
        return w
    start=dict(requestId='img',frameId='f',loaderId='l',documentURL=DOC,type='Image',request=dict(url=uri,method='GET',headers={}))
    marker=('Network.requestServedFromCache',{'requestId':'img'})
    response=('Network.responseReceived',dict(requestId='img',frameId='f',loaderId='l',type='Image',
              response={'url':uri,'status':200,'mimeType':'image/svg+xml','headers':{}}))
    terminal=('Network.loadingFinished',dict(requestId='img',encodedDataLength=0))
    S=('Network.requestWillBeSent',start)
    def event(w,evt,s='s'):w.stage_event(*evt,s)
    source_refusals=[
        ('AMBIGUOUS_SOURCE',html+html),('SOURCE_CONTEXT',b'<picture>'+html+b'</picture>'),
        ('AMBIGUOUS_SOURCE',html.replace(b'<img ',b'<img SRC="inert" ')),
        ('SOURCE_MISSING',html.replace(b'data:',b'data&amp;#58;'))]
    for why,document in source_refusals:
        w=state()
        w.first_html=document
        try:event(w,S)
        except Stop:
            assert w.tally['localFault']==dict(reason=why,known=False,stage=S[0])
        else:raise AssertionError(why)
        assert not w.local and not w.handles and not w.pending and not w.tally['pairMessagesWritten'] and not w.tally['ack']
    cases=json.loads(Path(__file__).with_name('local-header-cases.json').read_bytes())
    for case in cases:
        w=state(); req={'url':uri,'method':'GET',**case['request']}
        try:event(w,(S[0],{**start,'request':req}))
        except Stop:
            assert w.tally['localFault']==dict(reason=case['reason'],known=False,stage=S[0])
        else:assert case['reason'] is None and 'img' in w.local
        assert not w.tally['pairMessagesWritten'] and not w.tally['ack'] and not w.handles and not w.pending

    for seq in ([S,S],[S,terminal],[S,response],[S,marker,marker],[S,marker,terminal],
                [S,marker,(response[0],{**response[1],'response':{**response[1]['response'],'protocol':'http/1.1'}})],
                [S,marker,(response[0],{**response[1],'response':{**response[1]['response'],'headers':{'Content-Length':'0'}}})],
                [S,marker,response,response],[S,marker,response,terminal,terminal],
                [S,('Fetch.requestPaused',dict(networkId='img',requestId='p',request=start['request']))],
                [S,marker,(response[0],{**response[1],'frameId':'wrong'})],
                [S,marker,(response[0],{**response[1],'response':{**response[1]['response'],'fromDiskCache':True}})],
                [S,marker,(response[0],{**response[1],'response':{**response[1]['response'],'fromServiceWorker':True}})],
                [S,marker,response,terminal,('Network.requestWillBeSent',{**start,'requestId':'img2'})]):
        w=state()
        try:
            for evt in seq:event(w,evt)
        except Stop:pass
        else:raise AssertionError('local lifecycle')
        assert not w.tally['pairMessagesWritten'] and not w.tally['ack'] and set(w.resources)=={'main'}
    for fault in ('session','frame','loader','doc','main_ack','header','origin','budget'):
        w=state();p=dict(start)
        if fault=='frame':p['frameId']='wrong'
        if fault=='loader':p['loaderId']='wrong'
        if fault=='doc':p['documentURL']='unknown'
        if fault=='main_ack':w.resources['main']['ack']=False
        if fault=='origin':p['request']={**p['request'],'headers':{'Origin':'null'}}
        if fault=='header':p['request']={**p['request'],'headers':{'Cookie':'inert'}}
        if fault=='budget':w.resources.update({str(i):{} for i in range(399)})
        try:event(w,(S[0],p),'foreign' if fault=='session' else 's')
        except Stop:pass
        else:raise AssertionError(fault)
        assert not w.tally['pairMessagesWritten']
    w=state()
    for evt in (S,marker,response,terminal):event(w,evt)
    assert w.retired_local==1 and not w.waits and len(w.resources)==1 and w.half_bytes==0
    w.resources.update({str(i):{} for i in range(398)})
    try:event(w,('Network.resourceChangedPriority',dict(requestId='new',timestamp=1,newPriority='Low')))
    except Stop as e:assert str(e)=='REQUEST_TOTAL'
    else:raise AssertionError('retired observation lost from 400')
    row=entry.service.receipt()
    with patch('local_measure.auditor',lambda mode,p:auditor('--join',p)),patch.object(PercentFixture,'witness','OTHER_FETCH'):
        drive(PercentFixture,row,'percent')
    assert row['producer']['sourceForm']=='QUOTED_HTML_REF'
    assert row['producer']['joinedProof']==dict(local=1,network=18,starts=19,fixtureRGBA=True,actualLighthouse=False)
    assert row['finished']==row['acks']==18 and row['producer']['peak']==6 and row['producer']['marked']==1
    assert row['producer']['localHeaderView']=={'origin':'ABSENT','referer':'EMPTY_BY_POLICY'}
    assert row['shutdown']['eof'] and row['producer']['brokerClosed']
    incomplete=entry.service.receipt()
    with patch.object(PercentFixture,'witness','OTHER_FETCH'):
        try:drive(PercentFixture,incomplete,'percent')
        except Stop as exc:assert str(exc)=='TRACE_BIND',str(exc)
        else:raise AssertionError('incomplete trace approved by full Lighthouse entry')
    assert incomplete['producer']['localStep']=='FULL_AUDIT' and 'joinedProof' not in incomplete['producer']
    failed=entry.service.receipt()
    with patch('local_measure.auditor',side_effect=AssertionError('unexpected scoring')),patch.object(PercentFixture,'witness','OTHER_FETCH'):
        try:drive(PercentFixture,failed,'percent_nopixel')
        except Stop as exc:assert str(exc)=='LOCAL_RENDER'
        else:raise AssertionError('missing renderer accepted')
    assert 'joinedProof' not in failed['producer'] and failed['producer']['brokerClosed'] and failed['producer']['pixelResult']=='CENTER_RGBA'
    return dict(schema='MODELED_CDP_REAL_MEMORY_BROKER_AND_OFFLINE_JOIN',grammarRefusals=len(rejects),
                ambiguousSourceChecks=4,sourceRefusalsBeforeOps=len(source_refusals),sourceForm=row['producer']['sourceForm'],lifecycleRefusals=14,ownerAndBudgetRefusals=8,
                pixelEnvelopeCases=len(reply_cases),headerCases=len(cases),fullAuditOnModeledTrace='TRACE_BIND',observedStarts=19,localTerminals=1,networkAcks=18,networkTerminals=18,localBrokerOps=0,score=False)
if __name__=='__main__':print(json.dumps(controls()))
