import test from 'node:test';
import assert from 'node:assert/strict';
import {grantMatches} from './owner.mjs';
const env={PB_RUN:'12',PB_HEAD:'a'.repeat(40),PB_JOB:'staging'};
const valid={run:env.PB_RUN,head:env.PB_HEAD,job:env.PB_JOB,closed:true,moduleWitness:'DYNAMIC_LITERAL_LOADED',attempt:1,pairWitness:'OTHER_FETCH',
  binary:'08d5a3fba3197010b28113da201bd31a49b4439619dbf558f8040e4015c787bb'};
test('private grant and independently supplied run envelope must agree',()=>{
  assert.equal(grantMatches(valid,env),true);
  for(const key of Object.keys(valid)){
    const bad={...valid};delete bad[key];assert.equal(grantMatches(bad,env),false);
  }
  for(const mismatch of [{closed:false},{attempt:2},{job:'other'},{head:'b'.repeat(40)},{head:'x'},{run:'13'},
    {run:12},{run:'00'},{binary:'0'.repeat(64)},{pairWitness:'STRICT'},{extra:true}]){
    assert.equal(grantMatches({...valid,...mismatch},env),false);
  }
  for(const key of Object.keys(env))assert.equal(grantMatches(valid,{...env,[key]:''}),false);
});
