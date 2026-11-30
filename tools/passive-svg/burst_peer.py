"""Test peer for eager parser and both CDP fulfillment ACK/terminal orders."""
import base64
from stage_config import DOC

class BurstPeer:
    def __init__(self,emit,wide=False):
        self.wide=wide
        self.emit=emit
        origin='https://staging.hirameki.dev'
        self.resources=[(DOC,'Document','text/html'),(origin+'/_nuxt/burst.css','Stylesheet','text/css')]
        self.resources += [(origin+'/_nuxt/burst-'+str(i)+'.js','Script','text/javascript') for i in range(25 if wide else 8)]
        self.resources += [('https://image.hirameki.dev/burst-'+str(i)+'.svg','Image','image/svg+xml') for i in range(6)]
        self.resources += [(origin+'/_nuxt/burst.woff2','Font','font/woff2'),(origin+'/_nuxt/future.js','Fetch','text/javascript')]
        self.doc_tail=None
    def event(self,method,p):
        self.emit({'method':method,'params':p,'sessionId':'page-session'})
    def fulfill(self,c):
        h=c['params']['requestId'];i=int(h[1:]);url,kind,mime=self.resources[i]
        size=len(base64.b64decode(c['params']['body'],validate=True))
        terminal=lambda:self.event('Network.loadingFinished',{'requestId':str(i),'encodedDataLength':size})
        ack=lambda:self.emit({'id':c['id'],'sessionId':c['sessionId'],'result':{}})
        self.event('Network.responseReceived',dict(requestId=str(i),frameId='top',loaderId='measured',type=kind,
                response={'url':url,'status':200,'mimeType':mime}))
        if i==0:
            ack();self.doc_tail=terminal
            for j,(u,k,_) in enumerate(self.resources[1:],1):
                if self.wide:
                    self.event('Network.resourceChangedPriority',{'requestId':str(j),'timestamp':1,'newPriority':'High'})
                if j%3==0:self.event('Network.requestWillBeSentExtraInfo',{'requestId':str(j),'headers':{}})
                req={'url':u,'method':'GET','headers':{'Sec-Purpose':'prefetch'} if k=='Fetch' else {}}
                start=('Network.requestWillBeSent',dict(requestId=str(j),type='Other' if k=='Fetch' else k,request=req,frameId='top',loaderId='measured',documentURL=DOC))
                if self.wide:
                    start[1]['timestamp']=2;req['initialPriority']='High'
                pause=('Fetch.requestPaused',dict(requestId='p'+str(j),networkId=str(j),resourceType=k,frameId='top',request=req))
                for method,p in ((pause,start) if j%2 else (start,pause)):self.event(method,p)
        else:
            if self.doc_tail:self.doc_tail();self.doc_tail=None
            if i%2:terminal();ack()
            else:ack();terminal()
