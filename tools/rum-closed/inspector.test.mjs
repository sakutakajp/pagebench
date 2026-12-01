import test from 'node:test';
import assert from 'node:assert/strict';
import {Session} from 'node:inspector/promises';
import {createContext, Script} from 'node:vm';
test('in-process V8 inspector enumerates prior script and retrieves identical Unicode source',async()=>{
 const session=new Session();session.connect();
 const filename='https://static.cloudflareinsights.com/beacon.min.js';
 const code="globalThis.fixtureText = 'テスト🌱';\n";
 const realm=createContext({}, {name:'private fixture', origin:'https://staging.hirameki.dev'});
 new Script(code,{filename}).runInContext(realm);
 const ctx=[],parsed=[];
 session.on('Runtime.executionContextCreated',({params:{context}})=>{if(context.name==='private fixture')ctx.push(context);});
 session.on('Debugger.scriptParsed',({params})=>{if(params.url===filename)parsed.push(params);});
 try {
  await session.post('Runtime.enable');await session.post('Debugger.enable',{maxScriptsCacheSize:2097152});
  assert.equal(parsed.length,1);assert.equal(ctx.length,1);
  const [p]=parsed;assert.equal(p.executionContextId,ctx[0].id);assert.equal(p.embedderName,filename);
  assert.equal(p.scriptLanguage,'JavaScript');assert.equal(p.hasSourceURL??false,false);assert.equal(p.length,code.length);
  const {scriptSource}=await session.post('Debugger.getScriptSource',{scriptId:p.scriptId});
  assert.ok(Buffer.from(scriptSource).equals(Buffer.from(code)));
  assert.ok(Buffer.byteLength(code)>code.length);
  await session.post('Debugger.disable');await session.post('Runtime.disable');
 }finally{session.disconnect();}
});
