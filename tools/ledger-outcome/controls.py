"""Modeled browser halves and genuine collector validation. No upstream."""
from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace
import json,sys
from hashlib import sha256
sys.path.insert(0,str(Path(__file__).resolve().parent))
import launch
from module_page import ModulePage, ModuleMessages, ModuleLive, START, PAUSE, BASE, DOC, POLICY
from half_controls import receiver
from runtime import Stop

class Sink:
    def send(self,v):
        self.messages.append(v)

class Capture(ModuleMessages,Sink):
    def __init__(self):
        self.bound=False
        self.messages=[]
        self.child=SimpleNamespace(poll=lambda:0)

def request(w,n,url,kind,reference,order,case=None):
    common=dict(method='GET',url=url,headers={} if reference is None else {'Referer':reference},referrerPolicy=POLICY)
    a=dict(request=deepcopy(common),frameId='f',loaderId='l',requestId=n,documentURL=DOC,type=kind)
    b=dict(request=deepcopy(common),frameId='f',networkId=n,requestId=n+'H',resourceType=kind)
    a['initiator']={'type':'script','stack':{'callFrames':[{'url':reference}]}}
    if case=='missing_issuer':del a['initiator']
    if case=='issuer_conflict':a['initiator']['url']=DOC
    if case=='wrong_top':a['initiator']['stack']['callFrames'][0]['url']=BASE+'other.js'
    if case=='wrong_policy':b['request']['referrerPolicy']='origin'
    if case=='mismatch':b['request']['headers']['Referer']=BASE+'other.js'
    if case=='frame':b['frameId']='other'
    if case=='loader':a['loaderId']='other'
    if case=='redirect':a['redirectResponse']={}
    if case=='body':b['request']['hasPostData']=True
    if case=='foreign':session='other'
    else:session='s'
    if case=='child_class':a['type']=b['resourceType']='XHR'
    for side in order:w.stage_event(START if side=='n' else PAUSE,a if side=='n' else b,session)
    return a,b

def check(case,order):
    w=receiver()
    w.__class__=ModulePage
    w.local={};w.source=Capture();w.tally['stage']='NAVIGATION'
    request(w,'d',DOC,'Document',None,order)
    w.r['page_bound']=True
    a=w.owner;a.page='page';a.context='context';a.session='s';a.rows={'page':'page'}
    a.attached={'page':'s'};a.created={'page'};a.urls={DOC}
    w.navigate_sent=True;w.initial_loader='blank';w.command_binding=w.frame_binding=w.document_identity()
    w.first_html_id='d';w.first_html=b'fixed'
    w.resources['d'].update(mime='text/html',bytes=5,documentBodyDigest=sha256(w.first_html).hexdigest(),
                            ack=True,response=True,finished=True)
    w.closed_dispatch.add('dH');w.broker_replies.add('dH');w.release('d')
    parent=BASE+'parent.js'; child=BASE+'child.js'
    request(w,'p',parent,'Script',DOC,order)
    r=w.resources['p'];r.update(mime='text/javascript',bytes=35,ack=True,response=True,finished=True)
    w.closed_dispatch.add('pH');w.broker_replies.add('pH')
    if case=='no_reply':w.broker_replies.clear()
    if case=='no_disposition':w.closed_dispatch.clear()
    if case in ('ack','response','finished'):r[case]=False
    if case=='parent_type':r['pauseType']='Fetch'
    if case=='parent_mime':r['mime']='text/plain'
    if case=='parent_owner':r['pairFacts']['sameOwner']=True;r['pairFacts']['sessionOwned']=False
    if case=='parent_handle':w.handle_ids['pH']='other'
    if case=='duplicate':request(w,'p2',parent,'Script',DOC,order)
    if case=='query':parent += '?q=1'
    if case=='fragment':parent += '#f'
    if case=='other_origin':parent='https://example.invalid/_nuxt/parent.js'
    if case=='wrong_path':parent='https://staging.hirameki.dev/parent.js'
    if case=='pending_parent':request(w,'other',parent,'Script',DOC,'n')
    if case=='old_document':w.frame_recommitted=True
    if case=='doc_ack':w.resources['d']['ack']=False
    if case=='doc_bytes':w.first_html=b'other'
    if case=='detached':w.owner.detached.add('other')
    if case=='shutdown':w.cut=True
    if case!='active' and r['ack'] and r['finished']:w.release('p')
    try:request(w,'c',child,'Script',parent,order,case)
    except Stop:
        assert case in ('foreign','frame','loader','redirect','body','shutdown','detached')
    claims=[m for m in w.source.messages if m.get('module')]
    assert bool(claims)==(case=='ok'),(case,order)
    if claims:
        assert len(claims)==1 and claims[0]['module']=={'network':'p','handle':'pH'}
        assert any(m.get('op')=='release' and m.get('completedScript') is True for m in w.source.messages)
    return len(claims)

if __name__=='__main__':
    cases='ok missing_issuer issuer_conflict wrong_top wrong_policy mismatch frame loader redirect body foreign child_class no_reply no_disposition ack response finished parent_type parent_mime parent_owner parent_handle duplicate query fragment other_origin wrong_path shutdown active pending_parent old_document doc_ack doc_bytes detached'.split()
    count=sum(check(case,order) for order in ('nf','fn') for case in cases)
    print(json.dumps(dict(passed=True,mode='MODELED_CDP_NO_SOURCE',acceptedOrders=count,
                          noGrant=len(cases)*2-count)))
