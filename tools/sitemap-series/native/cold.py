"""Construct the same isolated service/controller using a per-process exact document."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from campaign import HERE, PILOT, checked, binding
from stage_config import DOC, INDEX

# Historical class resolution is an explicit dependency; only the campaign stage_config,
# accounting, notice and local-header modules take precedence over the frozen baseline.
TOOLS=HERE.parent
sys.path[:0]=[str(HERE/'native'),str(TOOLS/'loading-lifetime'),str(TOOLS/'ja-font-roles'),
              str(TOOLS/'template-edge'),str(TOOLS/'inspector-terminal'),str(TOOLS/'rum-closed'),
              str(TOOLS/'quoted-source')]
sys.path.extend(str(TOOLS/p) for p in ('ledger-outcome','module-parent'))
sys.path.insert(2,str(TOOLS/'private-root-canary'))
import protocol
sys.path.pop(2)
import local_headers
import closed_producer as prior
from campaign import install_launch_check
install_launch_check(prior.service)
sys.path.insert(0,str(HERE/"native"))
sys.path.extend(str(TOOLS/p) for p in ('foreign-event','same-document','method-evidence','repeated-history','refused-destination','unit-outcome','referrer-evidence'))
from notice import DisposeNotice,confirm_notice
from rum import RumEvents
from accounting import CountedLocal,CountedRetirement
from module_page import ModulePage,ModuleLive
from authority import require
from owned import ident
from runtime import Stop
from protocol import Wire

def audit_artifacts(art):
    payload=json.dumps(art,allow_nan=False,separators=(',',':')).encode()
    require(0<len(payload)<=40*1024*1024,'TRACE_LIMIT')
    p=subprocess.run([shutil.which('node'),str(HERE/'native/audit_cli.mjs'),str(INDEX)],input=payload,
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env={'PATH':'/usr/bin:/bin','LANG':'C'},cwd='/',timeout=50,close_fds=True)
    require(0<len(p.stdout)<8192,'AUDITOR')
    value=json.loads(p.stdout)
    if p.returncode:raise Stop(value.get('fault','AUDITOR'))
    return value

class ScopedBroker(ModuleLive):
    grant=None
    sealed=False
    def __init__(self):
        g=self.grant
        require(g and g['index']==INDEX and g['head']==os.environ.get('GITHUB_SHA') and g['job']=='staging','JIT')
        r,w=os.pipe()
        with os.fdopen(w,'wb') as fd:fd.write(json.dumps(g,separators=(',',':')).encode())
        try:
            self.child=subprocess.Popen([shutil.which('node'),str(HERE/'broker.mjs')],stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,close_fds=True,pass_fds=(r,),cwd='/',
                env={'PATH':'/usr/bin:/bin','LANG':'C','PB_GRANT_FD':str(r),'PB_RUN':g['run'],'PB_HEAD':g['head']})
        finally:os.close(r)
        self.buf=bytearray();self.bound=False
    def send(self,packet):
        if packet['op']=='pair':
            from campaign import LOGO_CSS
            a=packet['start']; b=packet['pause']
            if a['params']['request']['url']==LOGO_CSS:
                main=self.page.resources.get(getattr(self.page,'first_html_id',None),{})
                require(INDEX==1 and a['sessionId']==b['sessionId']==b['startSessionId']==self.page.session
                        and a['params']['documentURL']==DOC and a['params']['loaderId']==self.page.loader
                        and a['params']['frameId']==b['params']['frameId']==self.page.frame_key
                        and a['params']['requestId']==b['params']['networkId']
                        and a['params']['type']==b['params']['resourceType']=='Stylesheet'
                        and a['params']['request']['method']==b['params']['request']['method']=='GET'
                        and b['params']['request']['url']==LOGO_CSS,'SCOPE')
                require(main.get('ack') is True and main.get('handle') in self.page.broker_replies
                        and getattr(self.page,'first_html',None),'STYLE_DOCUMENT')
                require(not hasattr(self.page,'logo_pause'),'REPLAY')
                self.page.logo_pause=b
            elif a['params']['request']['url'].startswith('https://fonts.gstatic.com/'):
                css = getattr(self.page, 'logo_pause', None)
                left, right = a['params'], b['params']
                require(INDEX == 1 and css and self.page.owner.granted and not self.page.owner.closing
                        and not self.page.cut and self.page.trace_phase == 'ACTIVE'
                        and a['sessionId'] == b['sessionId'] == b['startSessionId'] == self.page.session
                        and left['documentURL'] == DOC and left['loaderId'] == self.page.loader
                        and left['frameId'] == right['frameId'] == self.page.frame_key
                        and left['requestId'] == right['networkId'] and left['type'] == right['resourceType'] == 'Font'
                        and left['request']['url'] == right['request']['url']
                        and left['request']['method'] == right['request']['method'] == 'GET', 'SCOPE')
                rec = self.page.resources.get(css['params']['networkId'], {})
                require(rec.get('url') == LOGO_CSS and rec.get('handle') == css['params']['requestId']
                        and rec.get('mime') == 'text/css' and rec.get('ack') and rec.get('response')
                        and rec.get('finished') and rec['handle'] in self.page.broker_replies
                        and rec['handle'] in self.page.closed_dispatch and rec['network'] not in self.page.active,
                        'STYLE_DOCUMENT')
                require(not hasattr(self.page, 'logo_font_pause'), 'REPLAY')
                self.page.logo_font_pause = b
        return super().send(packet)

    def pop(self):
        p=super().pop()
        if 'error' not in p and ident(p.get('handle')):
            for field, limit, mime in [('logo_pause', 65536, 'text/css'), ('logo_font_pause', 262144, 'font/woff2')]:
                pause = getattr(self.page, field, None)
                if pause and p['handle'] == pause['params']['requestId']:
                    require(p.get('responseCode') == 200 and p.get('mime') == mime
                            and type(p.get('bytes')) is int and 0 < p['bytes'] <= limit
                            and isinstance(p.get('body'), str) and len(p['body']) == 4*((p['bytes']+2)//3)
                            and not hasattr(self.page, field+'_body'), 'BROKER_BIND')
                    setattr(self.page, field+'_body', p['body'])
        self.font_fault=None
        f=p.get('refusedFont')
        if (p.get('error')=='ORIGIN' and ident(p.get('handle')) and isinstance(f,dict)
                and set(f)=={'match','released'} and f['match'] in ('NO_CSS_REPLY','CSS_UNRECOGNIZED','DECLARED_WOFF2','NOT_DECLARED')
                and type(f['released']) is bool):
            self.font_fault=(p['handle'],f)
        if p.get('error')=='REDIRECT' and 'redirect' in p and hasattr(self,'page'):
            red=p['redirect']
            require(red.get('source')==INDEX and red.get('measured') is False and red.get('status') in (301,302,303,307,308) and
                red.get('relation') in ('SELF','SAME_ORIGIN_MEMBER','UNPROVEN','OUTSIDE_EXACT_PLAN','OFF_ORIGIN') and
                (red.get('destination') is None or type(red['destination']) is int and 0<=red['destination']<213),'REDIRECT')
            self.page.tally['redirect']=red
        return p

class ColdPage(DisposeNotice,RumEvents,CountedRetirement,ModulePage,CountedLocal):
    broker_class=ScopedBroker
    def deny(self, reason, session, event, kind=None):
        # Classify only the actual first refusal emitted by the inherited gate.
        first = not self.tally['denials']
        try:
            return super().deny(reason, session, event, kind)
        finally:
            rows = self.tally['denials']
            if (first and len(rows) == 1 and INDEX == 1 and session == self.session
                    and reason == 'ORIGIN' and kind == 'Stylesheet'
                    and rows[0].get('phase') == 'REFUSAL' and rows[0].get('route') == 'OTHER_ORIGIN'):
                from campaign import refused_style,LOGO_CSS
                request = event.get('request') if isinstance(event, dict) else None
                url = request.get('url') if isinstance(request, dict) else None
                rows[0]['destinationClass'] = refused_style(url)
                if rows[0]['destinationClass']=='HTTPS_GOOGLE_FONTS_API_CSS2':
                    rows[0]['logoRequest']='FROZEN_EXACT' if url==LOGO_CSS else 'DIFFERENT_SPELLING'

            if (first and len(rows)==1 and INDEX==1 and session==self.session and reason=='ORIGIN'
                    and kind=='Font' and rows[0].get('phase')=='REFUSAL' and rows[0].get('route')=='OTHER_ORIGIN'):
                fault=getattr(self.source,'font_fault',None)
                if fault:
                    rec=self.resources.get(self.handle_ids.get(fault[0]),{})
                    if rec.get('type')=='Font' and rec.get('url')==event.get('request',{}).get('url'):
                        rows[0]['fontEvidence']=fault[1]

    def refused(self):
        return int(self.rum is not None)
    def rum_ok(self):
        if self.rum is not None:return super().rum_ok()
        return (self.rumWire=={'events':[]} and self.r['paths']==dict(fixed=0,redacted=0,missing=0) and
                self.r['cdp_denied']==0 and not self.refusal_complete and len(self.resources)+len(self.local)<=400)
    def read_presentation(self):
        require(self.trace_phase=='SEALED' and self.owner.granted and not self.cut and not self.owner.closing and
                self.frame_read(DOC)==(self.frame_key,self.loader),'FRAME')
        self.owner.prove(self.call,DOC)
        self.snapshot_owner=dict(page=self.owner.page,context=self.owner.context,session=self.session,frame=self.frame_key,loader=self.loader)
        require(all(ident(x) for x in self.snapshot_owner.values()),'FRAME')
        cmd=Wire.send(self,'Page.createIsolatedWorld',{'frameId':self.frame_key,'worldName':'PagebenchSitemapWitness'},self.session)
        while (answer:=self.pump(cmd,self.session)) is None:pass
        ctx=answer.get('executionContextId');require(type(ctx) is int and ctx>0,'FRAME')
        script=(HERE/'witness.mjs').read_text().split('export function readExistingHeading()',1)[1]
        v=self.call('Runtime.evaluate',{'contextId':ctx,'expression':'(function()'+script+')()','timeout':2000,
            'returnByValue':True,'allowUnsafeEvalBlockedByCSP':False},self.session)
        require('exceptionDetails' not in v,'RENDER_WITNESS')
        self.presentation=v.get('result',{}).get('value',{})
        require(self.presentation.get('state')=='READ' and self.presentation.get('documentURL')==DOC,'RENDER_WITNESS')
        root=self.call('DOM.getDocument',{'depth':0},self.session)['root']['nodeId']
        node=self.call('DOM.querySelector',{'nodeId':root,'selector':'h1'},self.session)['nodeId']
        require(type(node) is int and node>0,'RENDER_WITNESS')
        self.heading_glyphs=self.call('CSS.getPlatformFontsForNode',{'nodeId':node},self.session)['fonts']
        require(isinstance(self.heading_glyphs,list) and 0<len(self.heading_glyphs)<=32 and
                any(type(f.get('glyphCount')) is int and f['glyphCount']>0 for f in self.heading_glyphs),'RENDER_GLYPHS')
        if INDEX==1:
            # The full measured trace has been sealed and the broker has closed.
            expr="""(() => {
              const rows=document.querySelectorAll('.i18n-logo-text');
              if(rows.length!==1)return false;
              const n=rows[0], box=n.getBoundingClientRect(), style=getComputedStyle(n);
              return n.isConnected && document.visibilityState==='visible' && box.width>0 && box.height>0 &&
                n.checkVisibility({opacityProperty:true,visibilityProperty:true}) &&
                n.innerText.trim()==='HIRAMEKI.DEV' && style.fontWeight==='800';
            })()"""
            proof=self.call('Runtime.evaluate',{'contextId':ctx,'expression':expr,'timeout':2000,'returnByValue':True,
                'allowUnsafeEvalBlockedByCSP':False},self.session)
            require('exceptionDetails' not in proof and proof.get('result',{}).get('value') is True,'RENDER_WITNESS')
            logo=self.call('DOM.querySelector',{'nodeId':root,'selector':'.i18n-logo-text'},self.session).get('nodeId')
            require(type(logo) is int and logo>0,'RENDER_GLYPHS')
            self.logo_glyphs=self.call('CSS.getPlatformFontsForNode',{'nodeId':logo},self.session).get('fonts')
            require(isinstance(self.logo_glyphs,list) and 0<len(self.logo_glyphs)<=32,'RENDER_GLYPHS')
        if INDEX==3:
            from font_roles import verify_render
            require(verify_render(self,root,node) is True,'FONT_ROLE')
        require(self.frame_read(DOC)==(self.frame_key,self.loader),'FRAME')
        self.r['campaignGlyphs']=True;self.tally['pageContent']='ORIGINAL_VISIBLE';self.tally['presentationState']='BOUND_HEADING_GLYPHS'
        return True,True
