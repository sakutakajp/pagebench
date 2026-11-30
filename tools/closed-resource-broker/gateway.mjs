import http from 'node:http';
import {FixtureGateway} from '../cdp-startup-diagnostic/fixture-gateway.mjs';
import {Broker} from './broker.mjs';
import {recordDenial} from '../native-trace-closed/private-denials.mjs';
import {recordSocketDenial} from '../prefetch-contract-closed/private-denials.mjs';
import {route} from './resources.mjs';

function bucket(key){
  return ({DOCUMENT:'FIXED_DOCUMENT',FONT:'FIXED_FONT',PREFETCH:'FIXED_PREFETCH'})[key]??'OTHER_REDACTED';
}
export function gatewayFor(source,write=(reason,key)=>recordDenial('CDP',
  ({BINDING:'BINDING',LIMIT:'LIMIT',POLICY:'FIXED_ROUTE',RESPONSE:'FIXTURE_POLICY'})[reason]??'UNKNOWN',bucket(key))){
  return class extends FixtureGateway {
    broker=new Broker(source,write);
    fetchPatterns(){return [{urlPattern:'*',requestStage:'Request'}];}
    async receive(raw){
      if(!this.stopping&&typeof raw==='string'&&raw.length<=1048576){
        let m;try{m=JSON.parse(raw);}catch{return super.receive(raw);}
        const s=this.sessions.get(this.primary);
        if(m.method==='Fetch.requestPaused'&&(!s?.ready||m.sessionId!==this.primary)){
          // Count every pause at the same admission point, even outside the owned target.
          try{await this.broker.pause(m.params??{},m.sessionId,null,null,()=>{throw Error('SCOPE');});}
          catch{this.fail('FIXTURE_STOP');}return;
        }
        try{
          if(m.method==='Network.requestWillBeSent')this.broker.start(m.params,m.sessionId,this.primary,s?.frame);
          if(['Network.responseReceived','Network.loadingFinished','Network.loadingFailed'].includes(m.method))
            this.broker.event(m.method,m.params,m.sessionId,this.primary);
        }catch{this.fail('FIXTURE_STOP');return;}
      }
      return super.receive(raw);
    }
    async request(e,s){
      try{await this.broker.pause(e,s,this.primary,this.sessions.get(this.primary)?.frame,p=>this.call('Fetch.fulfillRequest',p,s));}
      catch{try{if(!this.stopping&&typeof e.requestId==='string'&&s===this.primary)
        await this.call('Fetch.failRequest',{requestId:e.requestId,errorReason:'BlockedByClient'},s);}
        finally{this.fail('FIXTURE_STOP');}}
    }
    fail(code){this.broker?.stop(!this.stopping);return super.fail(code);}
    beginCleanup(){this.broker.stop();return super.beginCleanup();}
  };
}

// Browser-accessible endpoint. It holds neither a broker nor its IPC channel.
export async function noForward(record=recordSocketDenial){
  const counts={HTTP:0,CONNECT:0,UPGRADE:0,errors:0},sockets=new Set();
  const denied=(layer,q)=>{
    counts[layer]++;const reason={HTTP:'DISABLED',CONNECT:'TUNNEL_DENIED',UPGRADE:'UPGRADE_DENIED'}[layer];
    if(!record(layer,reason,layer==='CONNECT'?'MISSING':bucket(route(q.url)),q,'UNKNOWN'))counts.errors++;
  };
  const server=http.createServer({maxHeaderSize:8192},(q,r)=>{denied('HTTP',q);r.writeHead(403,{'Content-Length':0,'Connection':'close'});r.end();});
  for(const [event,layer] of [['connect','CONNECT'],['upgrade','UPGRADE']])
    server.on(event,(q,s)=>{denied(layer,q);s.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n');s.destroySoon();});
  server.on('connection',s=>{sockets.add(s);s.on('error',()=>{counts.errors++;});s.on('close',()=>sockets.delete(s));});
  server.on('clientError',(_,s)=>{counts.errors++;s.destroy();});
  await new Promise((ok,no)=>{server.once('error',no);server.listen(0,'127.0.0.1',ok);});
  return {counts,url:'http://127.0.0.1:'+server.address().port,async close(){
    const end=new Promise((ok,no)=>server.close(e=>e?no(e):ok()));for(const s of sockets)s.destroy();
    await end;if(counts.errors)throw Error('PROXY_CLEANUP');
  }};
}
