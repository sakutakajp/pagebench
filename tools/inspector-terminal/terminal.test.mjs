import assert from 'node:assert/strict';
import test from 'node:test';
import {terminalCheck} from './terminal.mjs';
const expected={type:'XHR',errorText:'net::ERR_BLOCKED_BY_CLIENT.Inspector',canceled:false,blockedReason:'inspector'};
test('exact intercept-specific tuple',()=>assert.doesNotThrow(()=>terminalCheck(expected)));
for(const [key,code,variants] of [
  ['type','TYPE',[undefined,'Fetch','Script']],
  ['errorText','ERROR',[undefined,'net::ERR_BLOCKED_BY_CLIENT','net::ERR_ABORTED','net::ERR_BLOCKED_BY_CLIENT.CSP']],
  ['canceled','CANCELED',[undefined,true,null,0]],
  ['blockedReason','BLOCKED',[undefined,'other','csp',null]],
  ['corsErrorStatus','CORS',[null,{},false]]
])for(const [idx,value] of variants.entries())test(code+' predicate '+idx,()=>{
  const params={...expected,[key]:value};if(value===undefined)delete params[key];
  assert.throws(()=>terminalCheck(params),{message:'TRACE_BIND_TERMINAL_'+code});
});
