"""No sockets. Exercise both real Python correlation branches with explicitly modeled CDP inputs."""
import json
from pathlib import Path
from types import SimpleNamespace
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import runner
from pair_scope import DICTIONARIES, FONTS, NOVEL, DeniedLabels, public


def check_page(index):
    sys.argv = ['runner.py', '--inspect-page', str(index)]
    if index == 205:
        assert runner.command_page(index, '--inspect-page')['index'] == index
    else:
        # Instantiate the real per-document class for a model, without a page lease or broker.
        assert subprocess.run(['/usr/bin/python3','-IB',str(HERE/'runner.py'),'--inspect-page',str(index)],
                              capture_output=True).returncode != 0
    cold = runner.native_module()
    doc = cold.DOC
    exact = next(u for u,label in FONTS.items() if label=='SERIF_SAMPLE') if index==205 else DICTIONARIES[doc]
    count = 0
    for left, right, marked in [('Fetch','XHR',False), ('Other','Fetch',True)]:
        for first_pause in (False,True):
            for variant in ('exact','query','other-page','encoded','head','missing-marker','foreign-frame','body','different-url','prior'):
                w = cold.ColdPage(SimpleNamespace(), cold.prior.service.receipt(), {})
                w.session='s';w.frame_key='f';w.loader='l';w.owner.granted=True
                w.trace_phase='ACTIVE';w.witness='OTHER_FETCH';w.navigation=doc
                w.resources['main']={'type':'Document','handle':'main'}
                sent=[]
                w.source=SimpleNamespace(bound=True,child=SimpleNamespace(poll=lambda:0),send=sent.append)
                url=exact
                if variant=='query':url+='?synthetic'
                if variant=='other-page':url=next(v for v in DICTIONARIES.values() if v!=exact)
                if variant=='encoded':url=url.replace('/','/%2F',1)
                a=dict(type=left,requestId='n',frameId='f',loaderId='l',documentURL=doc,
                       request=dict(method='GET',url=url,headers={'Purpose':'prefetch' if marked else 'normal'}))
                b=dict(resourceType=right,networkId='n',requestId='h',frameId='f',
                       request=dict(method='GET',url=url,headers={'Sec-Purpose':'prefetch'} if marked else {}))
                if variant=='missing-marker':b['request']['headers']={}
                if variant=='foreign-frame':b['frameId']='other'
                if variant=='head':
                    a['request']['method']=b['request']['method']='HEAD'
                if variant=='body':b['request']['hasPostData']=True
                if variant=='different-url':b['request']['url']+='?changed'
                if variant=='prior':w.tally['denials'].append(dict(reason='STOPPED',phase='CLEANUP_DISPOSITION'))
                sequence=[('Network.requestWillBeSent',a),('Fetch.requestPaused',b)]
                expected={'foreign-frame':'PY_FRAME','body':'METHOD','different-url':'PY_URL'}.get(variant,'PY_PAIR_SCOPE')
                if variant=='missing-marker' and marked:expected='PY_MARKER'
                try:
                    for method,event in (reversed(sequence) if first_pause else sequence):
                        w.stage_event(method,event,'s')
                except cold.Stop as exc:
                    assert str(exc)==expected,(index,variant,str(exc),expected)
                else:
                    raise AssertionError('missing original refusal')
                assert w.cut and not sent
                rows=runner.public_denials(w.tally,index,{expected,'STOPPED'})
                e=rows[-1].get('pairScope')
                if expected=='PY_PAIR_SCOPE' and variant!='prior':
                    assert e==dict(side='START' if first_pause else 'PAUSE',hasQuery=variant=='query',
                        contentUrl=False,ownedPair=True,bodylessGet=variant!='head',networkType=left,fetchType=right,
                        networkSecPurpose='ABSENT',fetchSecPurpose='PREFETCH' if marked else 'ABSENT',
                        networkPurpose='PREFETCH' if marked else 'OTHER',fetchPurpose='ABSENT',
                        branch='CONTENT_QUERY_SCOPE' if left=='Fetch' else 'MARKED_NUXT_SCOPE',
                        candidate=('SERIF_SAMPLE' if index==205 else 'PAGE_DICTIONARY_EXACT') if url==exact else 'OTHER'),(variant,e)
                    assert public(dict(e,candidate=url)) is None and public(dict(e,raw='synthetic')) is None
                    w.tally['denials'].append(dict(w.tally['denials'][0],reason='STOPPED',phase='CLEANUP_DISPOSITION'))
                    out=runner.public_denials(w.tally,index,{expected,'STOPPED'})
                    assert out[0]['pairScope']==e and 'pairScope' not in out[1]
                else:
                    assert e is None
                assert doc not in json.dumps(rows) and 'synthetic' not in json.dumps(rows)
                count+=1
    if index == 205:
        labels = DeniedLabels(NOVEL)
        assert len(FONTS)==8
        for url, name in FONTS.items():
            item=labels.label(url)
            assert item['candidate']==name and labels.label(url)==item
            for other in (url+'?',url+'?private',url+'#',url.replace('.dev','.dev:443'),url.lower()):
                v=labels.label(other)
                assert v['candidate']=='OTHER' and v['pathRef']!=item['pathRef']
            assert DeniedLabels(next(iter(DICTIONARIES))).label(url)['candidate']=='OTHER'
        assert DeniedLabels(NOVEL).label(exact)['pathRef']=='P001'
        assert labels.label(None)['pathRef']=='UNKNOWN'
        rows=[]
        for n in range(400):
            raw=dict(reason='STOPPED',type='XHR',route='STAGING_FONT',
                     **labels.label('opaque-'+str(n)),phase='CLEANUP_DISPOSITION')
            rows.extend((raw,dict(raw,phase='REVOKED_OBSERVATION')))
        rows.insert(0,dict(rows[0],phase='REFUSAL',reason='PY_PAIR_SCOPE'))
        clean=runner.public_denials(dict(denials=rows),index,{'STOPPED','PY_PAIR_SCOPE'})
        packed=runner.denial_ledger(clean)
        assert len(packed['paths'])==400 and len(packed['events'])==801
        assert [packed['classes'][j][0] for _,j in packed['events'][:3]]==['REFUSAL','CLEANUP','REVOKED']
        assert len(runner.data(packed))<30000 and 'opaque' not in json.dumps(packed)
        assert sum(1 for r in clean if r['phase']=='REFUSAL')==1
    print('MODELED',index,count,'denials; zero pair writes')


if __name__=='__main__':
    if len(sys.argv)==2 and sys.argv[1] in ('1','4','205'):
        check_page(int(sys.argv[1]))
    else:
        for index in ('1','4','205'):
            subprocess.run(['/usr/bin/python3','-IB',__file__,index],check=True)
