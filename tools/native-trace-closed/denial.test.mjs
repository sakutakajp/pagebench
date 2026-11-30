import test from 'node:test';
import assert from 'node:assert/strict';
import {appendFileSync,chmodSync,existsSync,lstatSync,mkdtempSync,readFileSync,readdirSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import http from 'node:http';
import net from 'node:net';
import {fixture} from './fixtures.mjs';
import {openPrefetchReceiver,expectedPrefetchDenials} from './prefetch.mjs';
import {openPrivateDenials,recordDenial,validDenialReceipt} from './private-denials.mjs';
import {install,snapshot} from '../connect-postflush-closed/net-guard.mjs';
import {DOCUMENT,FONT} from '../font-ab-closed/config.mjs';
import {asset,html} from '../font-ab-closed/fixture.mjs';
install();
const zero={HTTP:0,CONNECT:0,UPGRADE:0,CDP:0};
const temp=()=>mkdtempSync(join(tmpdir(),'pb-private-'));
const cleanup=home=>rmSync(home,{recursive:true,force:true});
const sentinel='LEAK_CLOSED_SENTINEL';
const newModule=key=>import('./private-denials.mjs?private_test='+key);

function request(receiver,path,method='GET',headers={}){
  return new Promise((ok,bad)=>{
    const q=http.request(receiver.url,{path,method,headers:{Host:'127.0.0.1:47500',...headers},agent:false},r=>{
      const bytes=[];r.on('data',x=>bytes.push(x));r.once('error',bad);r.once('end',()=>ok({status:r.statusCode,bytes:Buffer.concat(bytes)}));
    });
    q.once('error',bad);q.setTimeout(2000,()=>q.destroy(Error('TIMEOUT')));q.end();
  });
}
function handshake(receiver,method){
  return new Promise((ok,bad)=>{
    const s=net.createConnection({host:'127.0.0.1',port:Number(new URL(receiver.url).port)});
    let text='';s.once('connect',()=>{
      const line=method==='CONNECT'?'CONNECT '+sentinel+':443':('GET /'+sentinel+'?private='+sentinel);
      const headers= method==='CONNECT'?'':'\r\nConnection: Upgrade\r\nUpgrade: test';
      s.write(line+' HTTP/1.1\r\nHost: '+sentinel+headers+'\r\n\r\n');
    });
    s.setEncoding('utf8');s.on('data',x=>text+=x);s.once('error',bad);s.once('end',()=>ok(text.startsWith('HTTP/1.1 403')));
    s.setTimeout(2000,()=>s.destroy(Error('TIMEOUT')));
  });
}
test('both real fixed receivers record every denial on the actual socket route and only fixed rows reach disk',async()=>{
  const home=temp();
  let font,prefetch;
  try{
    const journal=openPrivateDenials(home);
    assert.throws(()=>openPrivateDenials(home));
    font=await fixture('B_PRELOAD_CSS');prefetch=await openPrefetchReceiver();
    assert.equal((await request(font,DOCUMENT)).bytes.toString(),html('B_PRELOAD_CSS'));
    assert.deepEqual((await request(font,FONT)).bytes,await asset());
    const pd=await request(prefetch,DOCUMENT);
    assert.equal(pd.status,200);assert.match(pd.bytes.toString(),/<link rel="prefetch"/);
    const pi=await request(prefetch,'http://127.0.0.1:47500/closed-prefetch.txt','GET',{'Sec-Purpose':'prefetch'});
    assert.equal(pi.status,200);assert.equal(prefetch.stats().marked_get,1);
    for(const receiver of [font,prefetch]){
      assert.equal((await request(receiver,'/'+sentinel+'?'+sentinel,'POST')).status,403);
      assert.equal(await handshake(receiver,'CONNECT'),true);assert.equal(await handshake(receiver,'UPGRADE'),true);
    }
    // Secret marker in a late header is still a denial. Never persist that value.
    const headers=Object.fromEntries(Array.from({length:34},(_,n)=>['X-Test-'+n,'1']));
    headers.Authorization=sentinel;
    assert.equal((await request(font,FONT,'GET',headers)).status,403);
    assert(recordDenial('CDP','BINDING','FIXED_FONT'));
    await font.close();await prefetch.close();const f=font.snapshot(),p=prefetch.stats();
    assert.equal(f.open_sockets+p.open,0);assert.equal(f.upstream_connections,0);
    const path=join(home,'closed-denials.fixed');
    assert.deepEqual(readdirSync(home),['closed-denials.fixed']);assert.equal(lstatSync(path).mode&0o7777,0o600);
    const raw=readFileSync(path,'utf8');assert(!raw.includes(sentinel));assert(!/[/:?#]/.test(raw));
    assert.deepEqual(raw.trimEnd().split('\n').map(line=>JSON.parse(line)),[
      [1,'HTTP','METHOD','OTHER_REDACTED'],[2,'CONNECT','TUNNEL_DENIED','MISSING'],[3,'UPGRADE','UPGRADE_DENIED','OTHER_REDACTED'],
      [4,'HTTP','METHOD','OTHER_REDACTED'],[5,'CONNECT','TUNNEL_DENIED','MISSING'],[6,'UPGRADE','UPGRADE_DENIED','OTHER_REDACTED'],
      [7,'HTTP','CREDENTIAL','FIXED_FONT'],[8,'CDP','BINDING','FIXED_FONT']]);
    const expected=expectedPrefetchDenials({http:p,budget:{coverage:'COMPLETE',denials:1}});
    expected.HTTP+=f.denied_font+f.denied_other;expected.CONNECT+=f.connect_denied;expected.UPGRADE+=f.upgrade_denied;
    const r=journal.finish(expected);
    assert.deepEqual(r,{status:'COMPLETE',events:8,http:3,connect:2,upgrade:2,cdp:1,removed:true});
    assert(validDenialReceipt(r));assert(!existsSync(path));assert.equal(recordDenial('CDP','UNKNOWN','MISSING'),false);
    assert.equal(journal.receipt().status,'INCOMPLETE');assert(!existsSync(path));assert.equal(snapshot().dns_attempts,0);
  }finally{await font?.close();await prefetch?.close();cleanup(home);}
});
test('malformed sensitive input cannot enter storage; unreadable, changed or unmatched rows fail completeness',async()=>{
  for(const variant of ['RAW','TAMPER','MODE','MISMATCH','MISSING','OVERFLOW']){
    const home=temp(),mod=await newModule(variant);
    try{
      const journal=mod.openPrivateDenials(home), path=join(home,'closed-denials.fixed');
      assert(mod.recordDenial('HTTP','ROUTE','OTHER_REDACTED'));
      if(variant==='RAW'){assert(!mod.recordDenial('HTTP',sentinel,'OTHER_REDACTED'));assert(!readFileSync(path,'utf8').includes(sentinel));}
      if(variant==='TAMPER')appendFileSync(path,'x');
      if(variant==='MODE')chmodSync(path,0o644);
      if(variant==='MISSING')rmSync(path);
      if(variant==='OVERFLOW'){for(let n=1;n<2048;n++)assert(mod.recordDenial('HTTP','ROUTE','OTHER_REDACTED'));
        assert(!mod.recordDenial('HTTP','ROUTE','OTHER_REDACTED'));}
      const r=journal.finish({...zero,HTTP:variant==='MISMATCH'?7:variant==='OVERFLOW'?2048:1});
      assert(mod.validDenialReceipt(r));assert.equal(r.status,'INCOMPLETE');
    }finally{cleanup(home);}
  }
});
test('insecure root and preexisting file never adopted or overwritten',async()=>{
  const home=temp(),mod=await newModule('SCOPE');
  try{
    chmodSync(home,0o755);assert.throws(()=>mod.openPrivateDenials(home));chmodSync(home,0o700);
    const path=join(home,'closed-denials.fixed');writeFileSync(path,'preexisting',{mode:0o600});
    assert.throws(()=>mod.openPrivateDenials(home));assert.equal(readFileSync(path,'utf8'),'preexisting');
    assert(!mod.validDenialReceipt({status:'COMPLETE',events:0,http:0,connect:0,upgrade:0,cdp:0,removed:false}));
  }finally{cleanup(home);}
});
