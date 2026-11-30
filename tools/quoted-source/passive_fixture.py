"""Only the closed memory transport instantiates this reader. No live grant or scorer."""
from inline_image import FIXTURE_URL, PIXELS, fixture_source
from burst import BurstMeasure, MemoryBroker
from measure import DOC, SENSITIVE
from local_headers import local_projection
from owned import ident
from authority import require

# Read existing rendered pixels. No image construction, src assignment, load(), fetch or DOM insertion.
RENDER = """(()=>{const a=document.querySelectorAll('img#pb-inline');if(a.length!==1)return false;
const i=a[0],r=i.getBoundingClientRect();if(!i.complete||i.naturalWidth!==2||i.naturalHeight!==2||
!i.checkVisibility()||r.width<2||r.height<2||i.currentSrc!==i.getAttribute('src')||i.currentSrc!=='FIXED_FIXTURE_URI')return false;
const c=document.createElement('canvas');c.width=c.height=2;const x=c.getContext('2d');x.drawImage(i,0,0);
return Array.from(x.getImageData(0,0,2,2).data).every((v,k)=>v===[49,139,78,255][k%4])})()"""

class PassiveMemory(MemoryBroker):
    args=('--inline-fixture',)

class PassiveFixture(BurstMeasure):
    broker_class=PassiveMemory
    local_id=None
    local_marker=False
    local_response=False
    local_terminal=False
    local_length=0

    def stage_event(self,m,p,s):
        n=p.get('networkId' if m=='Fetch.requestPaused' else 'requestId')
        url=(p.get('request') or {}).get('url')
        if self.local_id and m in ('Network.requestWillBeSent','Fetch.requestPaused') and n not in self.resources and n not in self.waits and n!=self.local_id:
            # Keep counting the finished local start after its temporary wait is removed.
            if len(self.resources)+len(self.waits)+int(self.local_terminal)>=400:
                self.deny('REQUEST_TOTAL',s,p,p.get('type'))
        if not ((self.local_id is not None and self.local_id==n) or url==FIXTURE_URL):
            return super().stage_event(m,p,s)
        self.tally['fixtureProgress']=dict(event=m.split('.')[-1] if m in (
            'Network.requestWillBeSent','Network.responseReceived','Network.dataReceived','Network.loadingFinished',
            'Network.requestServedFromCache','Fetch.requestPaused') else 'OTHER',
            hasStart=self.local_id is not None,hasCache=self.local_marker,hasResponse=self.local_response,
            hasTerminal=self.local_terminal)
        def check(ok):
            if not ok:self.deny('LOCAL_FIXTURE',s,{},'Image')
        check(self.trace_phase=='ACTIVE' and self.navigation==DOC and self.source is not None
              and self.owner.granted and not self.owner.closing and not self.cut and s==self.session and ident(n))
        if m=='Network.requestWillBeSent':
            check(self.local_id is None and n not in self.waits and n not in self.resources and
                  len(self.resources)+len(self.waits)<400 and p.get('type')=='Image' and
                  p.get('request',{}).get('method')=='GET' and fixture_source(getattr(self,'first_html',None),url))
            # Reuse complete START validation (owner/frame/loader/headers/redirect/limits).
            # No other half is present, so this cannot call the broker.
            super().stage_event(m,p,s)
            try:
                self.tally['constantHeaderView']=local_projection(p['request'])
            except ValueError as exc:
                # The inherited constant control is observational and has no live authority.
                self.tally['constantHeaderView']={'rejection':str(exc)}
            self.local_id=n
            return
        check(self.local_id==n and not self.local_terminal)
        if m=='Network.requestServedFromCache':
            check(not self.local_marker and not self.local_response)
            self.local_marker=True
        elif m=='Network.responseReceived':
            r=p.get('response') or {}
            check(not self.local_response and r.get('url')==FIXTURE_URL and r.get('mimeType')=='image/svg+xml'
                  and r.get('status')==200 and p.get('type')=='Image' and p.get('frameId')==self.frame_key
                  and p.get('loaderId')==self.loader and not p.get('hasExtraInfo')
                  and isinstance(r.get('headers',{}),dict)
                  and not ({k.lower() for k in r.get('headers',{})} & (SENSITIVE|{'set-cookie','www-authenticate','proxy-authenticate','location'}))
                  and not any(r.get(k) for k in ('fromDiskCache','fromServiceWorker','fromPrefetchCache','remoteIPAddress')))
            self.local_response=True
        elif m=='Network.dataReceived':
            d=p.get('dataLength')
            check(self.local_response and type(d) is int and 0<=d and self.local_length+d<=len(PIXELS))
            self.local_length+=d
        elif m=='Network.loadingFinished':
            check(self.local_response and type(p.get('encodedDataLength')) in (int,float) and
                  0<=p['encodedDataLength']<=len(FIXTURE_URL) and n in self.waits)
            self.half_bytes-=self.waits.pop(n)['bytes'];self.local_terminal=True
        else:check(False)

    def collect(self):
        super().collect()
        # Existing log retains each original local packet with the browser's own ID. It is private.
        packets=[e['method'] for e in self.log if e['params'].get('requestId')==self.local_id]
        self.tally['fixtureProgress']=dict(event='RENDER_CHECK',hasStart=self.local_id is not None,
            hasCache=self.local_marker,hasResponse=self.local_response,hasTerminal=self.local_terminal)
        require(self.local_terminal and self.local_response and packets.count('Network.requestWillBeSent')==1
                and packets.count('Network.responseReceived')==packets.count('Network.loadingFinished')==1
                and packets.count('Network.requestServedFromCache')==int(self.local_marker)
                and self.local_id not in self.resources and self.local_id not in self.handle_ids.values()
                and self.frame_read(DOC)==(self.frame_key,self.loader) and self.evaluate(RENDER.replace('FIXED_FIXTURE_URI',FIXTURE_URL)) is True,'LOCAL_FIXTURE')
        self.tally['localObservation']=dict(starts=1,cacheMarkers=int(self.local_marker),responses=1,terminals=1,
            source='FIRST_HTML_EXACT_FIXTURE_BYTES',pixels='MATCH',brokerOperations=0,dispositions=0)
