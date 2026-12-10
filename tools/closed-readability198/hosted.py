"""One isolated fixed-Chrome unit and fresh browser per synthetic case. No live entry."""
import hashlib
import json
import os
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from local_closed import admit_child,create,event
from policy import canonical
from source import CANDIDATE,TREE
CASES=('REFERENCE','MARGIN','COVER','POINTER_NONE','MISSING','FRAME','NUXT')
def check(ok,reason):
    if not ok:raise ValueError(reason)

def run():
    admit_child()
    root=Path.cwd()/'tools/sitemap-series'
    sys.path[:0]=[str(root/'readability'),str(root)]
    from private_crop import Hold,capture_params,read_closed,compare,verify_pending_closed
    import native_closed
    from retire import Probe
    from protocol import Wire
    from signed_runtime import configure
    producer=native_closed.producer
    configure(producer)
    service=producer.service
    service.HERE=root
    html=(HERE/'fixture.html').read_text()
    fixture=(HERE/'fixture.js').read_text().strip()
    source=(root/'readability/entry.mjs').read_text()
    guard=source.split('function pageReady',1)[1].split('export function prepare',1)[0].strip()
    guard='(function pageReady'+guard+')(document,"about:blank",window)'
    reference={}
    rows={}
    install = """
    (() => {
      const d = new DOMParser().parseFromString(DOCUMENT, 'text/html');
      if (!document.doctype) document.insertBefore(document.implementation.createDocumentType('html','',''),document.documentElement);
      document.documentElement.lang = 'ja';
      document.head.replaceChildren(...Array.from(d.head.children, x => document.importNode(x,true)));
      document.body.replaceChildren(...Array.from(d.body.children, x => document.importNode(x,true)));
      return location.href === 'about:blank' && document.querySelectorAll('iframe,img,script,link,object,embed,[src],[href]').length === 0;
    })()
    """.replace('DOCUMENT',json.dumps(html))

    class Glyph(Probe):
        permitted=()
        captures=0
        finished=False

        def owned(self):
            return (self.r['inside_boundary'] and self.r['page_bound'] and self.owner.granted
                    and not self.owner.closing and self.close_phase is None and self.navigation is None
                    and self.session==self.owner.session and self.source is None)

        def send(self,method,params,session=None):
            if method in ('CSS.disable','DOM.disable'):
                check(self.finished and self.owned() and session==self.session and params=={},'OWNED_BLANK')
                return Wire.send(self,method,params,session)
            if method=='Page.captureScreenshot':
                check(self.owned() and session==self.session and self.captures<12 and
                      len(self.permitted)==6 and params==self.permitted[self.captures%6],'CAPTURE_BOUND')
                self.captures+=1
                return Wire.send(self,method,params,session)
            return super().send(method,params,session)

        def anchor(self):
            frame=self.frame_read('about:blank')
            check(frame==(self.frame_key,self.initial_loader),'OWNED_BLANK')
            v=self.evaluate('[innerWidth,innerHeight,devicePixelRatio,visualViewport.scale,scrollX,scrollY]')
            return ('about:blank',*v,*frame)

        def navigate(self,url):
            check(url=='chrome://sandbox/' and self.owned() and self.captures==0,'OWNED_BLANK')
            self.call('Emulation.setDeviceMetricsOverride',dict(width=412,height=823,deviceScaleFactor=1.75,mobile=True),self.session)
            self.call('DOM.enable',session=self.session)
            self.call('CSS.enable',session=self.session)
            check(self.evaluate(install) is True,'FIXTURE')
            def observe(mutate=False):
                return {'state':'PENDING_PRIVATE_CROPS','row':self.evaluate('('+fixture+')('+json.dumps(role)+','+json.dumps(mutate)+')')}
            observe(True)
            result=self.call('Runtime.evaluate',dict(expression='(async()=>{await document.fonts.ready;await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));return document.visibilityState==="visible"})()',awaitPromise=True,returnByValue=True),self.session)
            check(result.get('result',{}).get('value') is True,'SETTLE')
            n=self.call('DOM.getDocument',{'depth':0},self.session)['root']['nodeId']
            n=self.call('DOM.querySelector',{'nodeId':n,'selector':'p>span'},self.session)['nodeId']
            fonts=self.call('CSS.getPlatformFontsForNode',{'nodeId':n},self.session)['fonts']
            check(any(f.get('postScriptName')=='NotoSansJP-Regular' and f.get('glyphCount',0)>0 for f in fonts),'FONT')
            row=observe()['row']
            self.permitted=[capture_params(v['box']) for v in row]
            send=lambda method,params:self.call(method,params,self.session)
            current=self.anchor()
            check(current[:7]==('about:blank',412,823,1.75,1,0,0),'PROFILE')
            try:
                if not self.evaluate(guard):raise Hold('HELD_DOCUMENT')
                if role=='REFERENCE':
                    a=read_closed(send,self.anchor,row)
                    b=read_closed(send,self.anchor,row)
                    verdict=compare(a,a,b,row,row)
                    reference.update(images=a,row=row,anchor=current)
                elif role=='FRAME':
                    # Supply the real retired frame identity, then the actual new frame.
                    # The crop reader must reject this stale binding before any capture.
                    stale=reference['anchor']
                    check(stale[7:]!=current[7:],'FRAME_CONTROL')
                    frames=iter([stale])
                    verdict=verify_pending_closed(observe,send,lambda:next(frames,current),reference['images'],reference['row'])
                else:
                    verdict=verify_pending_closed(observe,send,self.anchor,reference['images'],reference['row'])
            except Hold as exc:
                verdict=str(exc)
            expected={'REFERENCE':'CLOSED_READABLE','MARGIN':'CLOSED_READABLE','COVER':'MISSING_STROKE',
                      'POINTER_NONE':'MISSING_STROKE','MISSING':'REGIONS','FRAME':'BINDING','NUXT':'HELD_DOCUMENT'}
            allowed=set(expected.values())|{'PALETTE','STROKE_SHAPE','EXTRA_PAINT','CONTACT_ON_INK','UNSTABLE','GLYPH_UNCONFIRMED','PNG_PROFILE'}
            print('GLYPH198 CASE',role,verdict if verdict in allowed else 'HELD',self.captures,flush=True)
            # Removing a whole glyph also removes its antialiased edge before its first solid stroke.
            correct=verdict==expected[role] or role in ('COVER','POINTER_NONE') and verdict=='STROKE_SHAPE'
            correct=correct and self.captures==(0 if role in ('MISSING','FRAME','NUXT') else 12)
            rows[role]={'result':verdict if verdict in allowed else 'HELD','crops':self.captures,'matched':correct}
            self.finished=True
            self.call('CSS.disable',session=self.session)
            self.call('DOM.disable',session=self.session)
            return super().navigate(url)

    for role in ('SANDBOX',*CASES):
        wire=Probe if role=='SANDBOX' else Glyph
        row = service.receipt()
        service.Wire = wire
        try:
            service.exercise(row)
            terminal = row['shutdown']
            check(row['chrome']=='Chrome/158.0.8127.107' and row['inside_boundary'] and row['renderer_sandbox']
                  and row['clean_protocol'] and row['unit_exit']=='CLEAN' and row['unit_collected']
                  and row['root_removed'] and not any(row['paths'].values()) and row['pauses']==0
                  and all(terminal[k] for k in ('disposeAck','contextsEmpty','inventoryEmpty','rootSelf','ack','eof')),
                  'CLEANUP')
        finally:
            print('GLYPH198 RETIRE',role,
                  'UNIT_CLEAN' if row['unit_exit']=='CLEAN' else 'UNIT_UNCONFIRMED',
                  'UNIT_COLLECTED' if row['unit_collected'] else 'UNIT_UNCOLLECTED',
                  'ROOT_REMOVED' if row['root_removed'] else 'ROOT_UNCONFIRMED',flush=True)


        if role!='SANDBOX':check(rows[role]['matched'],'CASE_VERDICT')
    check(tuple(rows)==CASES,'CASES')
    head,run_id=event(os.environ)
    summary=dict(candidate=CANDIDATE,tree=TREE,head=head,run=run_id,attempt=1,cases=rows,retired=8,
                 chrome='158.0.8127.107',viewport=[412,823,1.75],closed=True)
    create(Path(os.environ['RUNNER_TEMP'])/'closed-readability-198-summary.json',summary)
    print('GLYPH198 SUMMARY',hashlib.sha256(canonical(summary)).hexdigest(),flush=True)
if __name__=='__main__':
    try:run()
    except Exception as exc:
        reason=str(exc)
        print('GLYPH198 STOP',reason if reason in {'CASE_VERDICT','OWNED_BLANK','CAPTURE_BOUND','FRAME_CONTROL','FIXTURE','SETTLE','FONT','CLEANUP','PROFILE','PIPE_TIMEOUT','UNIT_CLEANUP','PNG_PROFILE','CDP_COMMAND','BOUNDARY'} else 'UNCONFIRMED',flush=True)
        sys.exit(1)
