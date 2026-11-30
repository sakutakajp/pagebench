import test from 'node:test';
import assert from 'node:assert/strict';
import {admit,ref,project} from './ci.mjs';
test('exact new push only',()=>{
  const sha='a'.repeat(40),env={GITHUB_REPOSITORY:'sakutakajp/pagebench',GITHUB_ACTIONS:'true',GITHUB_REF:ref,
    GITHUB_EVENT_NAME:'push',GITHUB_RUN_ATTEMPT:'1',PB_HOSTED:'github-hosted',RUNNER_OS:'Linux',RUNNER_ARCH:'X64',GITHUB_RUN_ID:'12',GITHUB_SHA:sha};
  const event={created:true,deleted:false,forced:false,before:'0'.repeat(40),ref,repository:{full_name:env.GITHUB_REPOSITORY},head_commit:{id:sha,message:'diagnostic: exercise uniform closed HTTP broker once (20261130)'},after:sha};
  admit(env,event);for(const changes of [{GITHUB_REF:'main'},{GITHUB_TOKEN:'fixture'},{GITHUB_RUN_ATTEMPT:'2'},{PB_HOSTED:'self-hosted'}])assert.throws(()=>admit({...env,...changes},event));
  for(const changes of [{forced:true},{created:false},{deleted:true},{after:'other'}])assert.throws(()=>admit(env,{...event,...changes}));
});
test('missing binary is distinct from a renderer score; arbitrary strings never enter public output',()=>{
  const base={profile:'CLOSED_BROKER_MOBILE_PROVIDED_V1',stage:'BINARY',scoreAdopted:false,passed:false,chrome:'untrusted-string',raw:'untrusted-string'};
  const r=project(base);assert.equal(r.metrics,null);assert(!r.closedPassed);assert(!JSON.stringify(r).includes('untrusted-string'));
  assert.throws(()=>project({...base,passed:true}));assert.throws(()=>project({...base,scoreAdopted:true}));
});
