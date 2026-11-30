import test from 'node:test';
import assert from 'node:assert/strict';
import https from 'node:https';
import tls from 'node:tls';
import {execFileSync} from 'node:child_process';
import {mkdtemp,readFile,rm,chmod} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Operations,verifyPair,verifyMime} from './operations.mjs';
import {PinnedAgent,firstPublic,peerOK,readResponse,outgoing} from './https.mjs';
import {reconcile} from '../brokered-staging/reconcile.mjs';
import {TARGET} from '../staging-beacon-policy-v2/policy.mjs';
const owner={session:'page',frame:'top',loader:'loaded'},beacon='https://static.cloudflareinsights.com/beacon.min.js';
function pair(i,url=TARGET,type='Document',headers={}){
  const request={url,method:'GET',headers};
  return [{sessionId:'page',params:{requestId:'n'+i,loaderId:'loaded',frameId:'top',documentURL:TARGET,type,request}},
    {sessionId:'page',params:{requestId:'h'+i,networkId:'n'+i,frameId:'top',resourceType:type,request:structuredClone(request)}}];
}
test('both observed halves, DNS and authenticated connected peer',()=>{
  for(const change of [p=>p[1].sessionId='other',p=>delete p[1].params.networkId,p=>p[1].params.frameId='child',
    p=>p[0].params.loaderId='other',p=>p[0].params.request.postData='',p=>p[1].params.request.method='POST',
    p=>p[0].params.redirectResponse={},p=>p[1].params.redirectedRequestId='other',p=>p[1].params.request.headers.Cookie='dummy']){
    const p=pair(1);change(p);assert.throws(()=>verifyPair(...p,owner));
  }
  for(const u of [beacon+'?id=1',beacon+'/other',beacon.replace('https','http'),beacon.replace('.com','.com.invalid'),beacon.replace('.com','.com:444')]){
    assert.throws(()=>verifyPair(...pair(2,u,'Script'),owner));
  }
  assert.equal(verifyPair(...pair(3,beacon+'/v'+'a'.repeat(32)+'1'.repeat(13),'Script'),owner).kind,'STATIC');
  assert.throws(()=>verifyMime({url:beacon,type:'Script',kind:'STATIC'},'text/plain'));
  assert.equal(firstPublic([{family:4,address:'1.1.1.1'}]),'1.1.1.1');
  for(const address of ['127.0.0.1','10.1.2.3','169.254.169.254','192.0.2.1','::1'])assert.throws(()=>firstPublic([{family:4,address:'1.1.1.1'},{family:4,address}]));
  const host='staging.hirameki.dev',valid={authorized:true,remoteFamily:'IPv4',remotePort:443,remoteAddress:'1.1.1.1',getPeerCertificate:()=>({subjectaltname:'DNS:'+host})};
  assert(peerOK(valid,host,'1.1.1.1'));for(const x of [{authorized:false},{remotePort:8443},{remoteAddress:'1.1.1.2'},{remoteFamily:'IPv6'},{getPeerCertificate:()=>({subjectaltname:'DNS:other.invalid'})}])assert(!peerOK({...valid,...x},host,'1.1.1.1'));
});
test('400 charged reads, seventh simultaneous admission stops all active reads',async()=>{
  for(const mode of ['count','peak','second nav','foreign']){
    let read=0;const g=new Operations(owner,async(o,s)=>{read++;if(mode==='peak'&&o.type!=='Document'){
      await new Promise((resolve,reject)=>s.addEventListener('abort',()=>reject(Error('CANCELLED')),{once:true}));
    }return {}});
    await g.run(...pair(0));
    if(mode==='count'){for(let i=1;i<400;i++)await g.run(...pair(i,beacon,'Script'));await assert.rejects(g.run(...pair(400,beacon,'Script')),/LIMIT/);assert.equal(read,400);}
    if(mode==='peak'){const work=Promise.allSettled(Array.from({length:6},(_,i)=>g.run(...pair(i+1,beacon,'Script'))));
      await assert.rejects(g.run(...pair(7,beacon,'Script')),/LIMIT/);assert((await work).every(x=>x.status==='rejected'));assert.equal(g.peak,6);assert.equal(read,7);}
    if(mode==='second nav'){await assert.rejects(g.run(...pair(1)),/NAVIGATION/);assert.equal(read,1);}
    if(mode==='foreign'){const p=pair(1,beacon,'Script');p[1].sessionId='other';await assert.rejects(g.run(...p),/JS_PAUSE_SESSION/);assert.equal(read,1);}
    assert(g.stopped);assert.equal(g.active.size,0);
  }
});
test('real private TLS request, response, cancellation and no redirect follow',async t=>{
  const dir=await mkdtemp(join(tmpdir(),'pb-stage-test-')),sock=join(dir,'tls.sock'),crt=join(dir,'cert'),key=join(dir,'key');
  try{
    execFileSync('openssl',['req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=fixture','-addext','subjectAltName=DNS:staging.hirameki.dev','-keyout',key,'-out',crt],{stdio:'ignore',env:{PATH:'/usr/bin:/bin'}});
    const ca=await readFile(crt);let mode,received=0,seen;const body=Buffer.from('fixed document');
    const server=https.createServer({cert:ca,key:await readFile(key)},(q,r)=>{
      received++;seen=q.headers;
      if(mode==='cancel'){r.writeHead(200,{'content-type':'text/html','content-length':99});r.write('a');setImmediate(()=>r.destroy());return;}
      r.writeHead(mode==='redirect'?307:mode==='500'?500:200,{'content-type':'text/html','content-length':body.length,
        ...(mode==='redirect'?{location:'/unapproved'}:mode==='cookie'?{'set-cookie':'dummy'}:{})});r.end(body);
    });
    await new Promise((ok,no)=>server.once('error',no).listen(sock,ok));await chmod(sock,0o600);
    try{for(mode of ['ok','redirect','500','cookie','cancel','bad-cert','post-redirect'])await t.test(mode,async()=>{
      const start=received;
      const ops=new Operations(owner,(o,s,c)=>readResponse(o,s,c,{ua:'fixed',request:(options,cb)=>
        https.request({...options,agent:false,socketPath:sock,servername:'staging.hirameki.dev',ca:mode==='bad-cert'?[]:ca},cb)}));
      const p=pair(1,TARGET,'Document',{'X-Private-Header':'dummy',Accept:'*/*'});
      if(mode==='post-redirect'){p[0].params.request.method=p[1].params.request.method='POST';p[0].params.redirectResponse={};}
      if(mode==='ok'){
        const reply=await ops.run(...p);assert.equal(Buffer.from(reply.body,'base64').compare(body),0);
        assert.equal(seen['sec-purpose'],undefined);assert.equal(seen['user-agent'],'fixed');assert.equal(seen['accept-encoding'],'identity');assert(!('x-private-header' in seen));
      }else await assert.rejects(ops.run(...p));
      assert.equal(received-start,['bad-cert','post-redirect'].includes(mode)?0:1);ops.stop();
    });
    for(const scenario of ['verified','bad-peer','bad-name','private-answer'])await t.test('real agent '+scenario,async()=>{
      mode='ok';const start=received;let tlsAttempts=0;
      const agent=new PinnedAgent({
        resolveName:async(host,opts)=>{assert.equal(host,'staging.hirameki.dev');assert.equal(opts.family,4);return [{family:4,address:scenario==='private-answer'?'127.0.0.1':'1.1.1.1'}];},
        openTLS:(opts,ready)=>{
          tlsAttempts++;assert.equal(opts.host,'1.1.1.1');assert.equal(opts.port,443);assert(opts.rejectUnauthorized);
          // Real TLS over a private Unix socket; model *only* the peer IP/port readbacks.
          const s=tls.connect({path:sock,servername:scenario==='bad-name'?'other.invalid':opts.servername,
            rejectUnauthorized:opts.rejectUnauthorized,minVersion:opts.minVersion,ALPNProtocols:opts.ALPNProtocols,ca},ready);
          Object.defineProperties(s,{remoteFamily:{value:'IPv4'},remoteAddress:{value:scenario==='bad-peer'?'1.1.1.2':'1.1.1.1'},remotePort:{value:443}});return s;
        }
      });
      try{
        const ops=new Operations(owner,(o,s,c)=>readResponse(o,s,c,{ua:'fixed',agent}));
        if(scenario==='verified')assert.equal((await ops.run(...pair(0))).responseCode,200);
        else await assert.rejects(ops.run(...pair(0)));
        assert.equal(received-start,scenario==='verified'?1:0);assert.equal(tlsAttempts,scenario==='private-answer'?0:1);
      }finally{await agent.close();assert.equal(agent.peers.size,0);}
    });
    }finally{const done=new Promise(ok=>server.close(ok));server.closeAllConnections();await done;}
  }finally{await rm(dir,{recursive:true,force:true});}
});
test('closed header projection and gap or cancellation prevent reconciliation',()=>{
  assert(!outgoing({type:'Document',headers:{Accept:'dummy-secret'},startHeaders:{}},'fixed').accept.includes('dummy-secret'));
  assert.throws(()=>outgoing({startHeaders:{},headers:{Authorization:'dummy-secret'}},'fixed'),/CREDENTIAL/);
  const ops=[{network:'d',url:TARGET,method:'GET',type:'Document',bytes:20,mime:'text/html'},{network:'f',url:TARGET+'a.woff2',method:'GET',type:'Font',bytes:20,mime:'font/woff2'}];
  const log=ops.flatMap(o=>[{method:'Network.requestWillBeSent',params:{requestId:o.network,request:o,type:o.type,frameId:'top',loaderId:'loader'}},
    {method:'Network.responseReceived',params:{requestId:o.network,frameId:'top',loaderId:'loader',response:{status:200,url:o.url,mimeType:o.mime}}},
    {method:'Network.loadingFinished',params:{requestId:o.network,encodedDataLength:20}}]);
  assert.equal(reconcile(log,ops,'top','loader').complete_fonts,1);
  for(const bad of [log.slice(1),log.slice(0,-1),[...log,log.at(-1)],[...log,{method:'Network.loadingFailed',params:{requestId:'alien'}}]]){
    assert.throws(()=>reconcile(bad,ops,'top','loader'));
  }
});
