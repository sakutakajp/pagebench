"""One fully closed notice fixture on the signed, isolated Chrome service."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from local_closed import admit_child
from pixels import rgba

CASES = ('absent','closed','open','child','pseudo','no_pointer_fill','closed_shadow',
         'missing_input','missing_char_count','missing_word_count')
SHOT = {'format':'png','fromSurface':True,'captureBeyondViewport':False}
LABELS = {'OWNED_BLANK','FIXTURE_JS','PROFILE','FONT','CLOSED_STYLE','PIXEL_COMPARISON',
          'FIELD_COMPARISON','HIT_COMPARISON','RASTER_VARIANCE','CLEANUP','BOUNDARY',
          'TARGET','FRAME','CDP_COMMAND','PIPE_TIMEOUT','PROBE_NETWORK','UNIT_CLEANUP',
          'UNIT_OR_BROWSER_EXIT','PNG_SIZE','PNG_HEADER','PNG_DECODE','PIXEL_VIEWPORT'}

def check(ok, reason):
    if not ok:
        raise ValueError(reason)

def result(case, facts, pixels, baseline):
    same = pixels == baseline
    fields = not case.startswith('missing_')
    check(facts['viewport'] == [412,823,1.75], 'PROFILE')
    check(same == (case in ('absent','closed')), 'PIXEL_COMPARISON')
    check(facts['fields'] is fields, 'FIELD_COMPARISON')
    check(facts['hits'] is fields, 'HIT_COMPARISON')
    if case == 'closed':
        for name in ('shell','inner'):
            box = facts[name]
            check(box['background']=='rgba(0, 0, 0, 0)' and box['backgroundImage']=='none'
                  and box['pointerEvents']=='none' and box['opacity']=='1', 'CLOSED_STYLE')
        check(facts['shell']['box']==[0,0,412,823] and facts['card']['display']=='none'
              and not facts['generated'], 'CLOSED_STYLE')
    return 'PIXELS_EQUAL' if same else 'PIXELS_DIFFERENT'

def run():
    admit_child()
    sys.path.insert(0, str(Path.cwd()/'tools/sitemap-series'))
    import native_closed
    from retire import Probe
    from protocol import Wire
    from signed_runtime import configure
    producer = native_closed.producer
    configure(producer)
    service = producer.service
    service.HERE = Path.cwd()/'tools/sitemap-series'
    html = (HERE/'fixture.html').read_text()
    mutation = (HERE/'cases.js').read_text().strip()
    inspect = (HERE/'inspect.js').read_text().strip()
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
    rows = []
    failures = []
    active = ['sandbox']
    class Notice(Probe):
        taking = False
        captures = 0

        def owned(self):
            return (self.r['inside_boundary'] and self.r['page_bound'] and self.owner.granted
                    and not self.owner.closing and self.close_phase is None and self.navigation is None
                    and self.session == self.owner.session and self.source is None)

        def send(self, method, params, session=None):
            if method in ('CSS.disable','DOM.disable'):
                check(self.owned() and session==self.session and params=={}
                      and self.captures==len(CASES)+1, 'OWNED_BLANK')
                return Wire.send(self,method,params,session)
            if method == 'Page.captureScreenshot':
                check(self.taking and self.owned() and session==self.session and params==SHOT
                      and self.captures < len(CASES)+1,'OWNED_BLANK')
                self.captures += 1
                return Wire.send(self,method,params,session)
            return super().send(method,params,session)

        def capture(self):
            check(self.frame_read('about:blank')==(self.frame_key,self.initial_loader),'OWNED_BLANK')
            self.taking = True
            try:
                return rgba(self.call('Page.captureScreenshot',SHOT,self.session)['data'])
            finally:
                self.taking = False

        def navigate(self, url):
            check(url=='chrome://sandbox/' and self.owned() and self.captures==0, 'OWNED_BLANK')
            self.call('Emulation.setDeviceMetricsOverride',dict(width=412,height=823,
                      deviceScaleFactor=1.75,mobile=True),self.session)
            self.call('DOM.enable',session=self.session)
            self.call('CSS.enable',session=self.session)
            baseline = None
            for case in CASES:
                active[0] = case
                check(self.evaluate(install) is True, 'FIXTURE_JS')
                self.evaluate(mutation+'('+json.dumps(case)+')')
                settled = self.call('Runtime.evaluate', dict(expression=
                    '(async()=>{await document.fonts.ready;await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));return document.visibilityState==="visible"})()',
                    awaitPromise=True,returnByValue=True),self.session)
                check('exceptionDetails' not in settled and settled['result'].get('value') is True,'FIXTURE_JS')
                facts = self.evaluate(inspect)
                root = self.call('DOM.getDocument',{'depth':0},self.session)['root']['nodeId']
                title = self.call('DOM.querySelector',{'nodeId':root,'selector':'h1'},self.session)['nodeId']
                fonts = self.call('CSS.getPlatformFontsForNode',{'nodeId':title},self.session)['fonts']
                check(any(f.get('postScriptName')=='NotoSansJP-Regular' and f.get('glyphCount',0)>0 for f in fonts),'FONT')
                pixels = self.capture()
                if baseline is None:
                    baseline = pixels
                    check(self.capture()==baseline and len(set(baseline))>4,'RASTER_VARIANCE')
                try:
                    result(case,facts,pixels,baseline)
                except ValueError as exc:
                    failures.append(str(exc))
                rows.append(case)
                print('NOTICE200 CASE',case.upper(),'PIXELS_EQUAL' if pixels==baseline else 'PIXELS_DIFFERENT',
                      'FIELDS_PRESENT' if facts['fields'] else 'FIELDS_MISSING',
                      'HIT_PASS' if facts['hits'] else 'HIT_REJECT',flush=True)
            self.call('CSS.disable',session=self.session)
            self.call('DOM.disable',session=self.session)
            active[0] = 'retirement'
            return super().navigate(url)

    for role, wire in (('SANDBOX',Probe),('NOTICE',Notice)):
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
            print('NOTICE200 RETIRE',role,
                  'UNIT_CLEAN' if row['unit_exit']=='CLEAN' else 'UNIT_UNCONFIRMED',
                  'UNIT_COLLECTED' if row['unit_collected'] else 'UNIT_UNCOLLECTED',
                  'ROOT_REMOVED' if row['root_removed'] else 'ROOT_UNCONFIRMED',flush=True)
            print('NOTICE200 PHASE',active[0].upper(),flush=True)
    check(tuple(rows)==CASES,'PIXEL_COMPARISON')
    if failures:
        raise ValueError(failures[0])
    print('NOTICE200 CLOSED PASS 10',flush=True)

if __name__=='__main__':
    if sys.argv[1:] != ['--closed']:
        sys.exit(2)
    try:
        run()
    except Exception as exc:
        reason=str(exc)
        print('NOTICE200 STOP',reason if reason in LABELS else 'UNCONFIRMED',flush=True)
        sys.exit(1)
