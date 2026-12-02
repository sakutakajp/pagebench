import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,mkdir,writeFile,access,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {jit,failureLabel} from './jit.mjs';
test('one exact metadata GET, dummy credential only, closed/JIT/scope binding',async t=>{
 const labels = {
   empty:'RUN_EMPTY', conflict:'RUN_TOTAL', duplicate:'RUN_TOTAL', 'missing-row':'RUN_LENGTH',
   'two-rows':'RUN_LENGTH', 'null-row':'RUN_REPOSITORY', repository:'RUN_REPOSITORY',
   fork:'RUN_HEAD_REPOSITORY', 'wrong-sha':'RUN_SHA', id:'RUN_ID', attempt:'RUN_ATTEMPT',
   event:'RUN_EVENT', 'wrong-branch':'RUN_BRANCH', path:'RUN_PATH', terminal:'RUN_STATUS',
   hostile:'JIT_STOP',
 };
 const positives = ['ok','qualified','branch-qualified','string-id','array-like'];
 for(const mode of [...positives,...Object.keys(labels),'missing-physical','other-series','other-index','wrong-product','wrong-binary','wrong-profile','old-series','rect-only','slot93','missing-inline','old-witness','no-witness','no-token','no-closed','403','429','oversize','attempt-two','other-job']){
  await t.test(mode,async()=>{
   const tmp=await mkdtemp(join(tmpdir(),'pb74-jit-')),repo='sakutakajp/pagebench',sha='a'.repeat(40),run='123',branch='diag/sitemap-nav-charcount-render-evidence-once-20261202';
   const env={RUNNER_TEMP:tmp,GITHUB_REPOSITORY:repo,GITHUB_ACTIONS:'true',GITHUB_EVENT_NAME:'push',GITHUB_REF:'refs/heads/'+branch,
    GITHUB_JOB:mode==='other-job'?'wrong':'staging',GITHUB_RUN_ATTEMPT:mode==='attempt-two'?'2':'1',GITHUB_SHA:sha,GITHUB_RUN_ID:run};
   if(mode!=='no-token')env.GITHUB_TOKEN='dummy';
   const dir=join(tmp,'pagebench-navigation-render-v1-'+run);await mkdir(dir);
   if(mode!=='no-closed')await writeFile(join(dir,'closed.json'),JSON.stringify({navigationSeries:mode==='other-series'?'OLD':'STAGING_BROKERED_MOBILE_NAVIGATION_RENDER_ONLY_V1',physical:mode==='missing-physical'?undefined:'CLOSED_196_V1',index:mode==='other-index'?197:196,profile:mode==='wrong-profile'?'legacy':'STAGING_BROKERED_MOBILE_SITEMAP_STABLE_107_V2',product:mode==='wrong-product'?'other':'Chrome/158.0.8127.107',binary:mode==='wrong-binary'?'0'.repeat(64):'bc039eee5ef2b9e0314c9c3b04732d3aa8aef033869601542dceb96af71c87f5',head:sha,run,attempt:1,job:'staging',closed:true,inlineControl:mode==='old-series'?'CLOSED_DEFAULT_WORLD_BEACON_BYTES_RUM_FAILED':mode==='rect-only'?'PRIVATE_RECT_RENDERED':mode==='slot93'?'PERCENT_AND_RECT_RENDERED':mode==='missing-inline'?undefined:'CLOSED_JA_FONT_ROLES_AND_ENDPOINT',pairWitness:mode==='old-witness'?'PREFETCH_FETCH':mode==='no-witness'?undefined:'OTHER_FETCH'}));
   let calls=0;
   try{
    const task=jit(env,async(url,o)=>{
      calls++;assert.equal(url,'https://api.github.com/repos/'+repo+'/actions/runs?head_sha='+sha+'&event=push&per_page=100');
      assert.equal(o.method,'GET');assert.equal(o.redirect,'error');assert.equal(o.headers.Authorization,'Bearer dummy');assert(!('GITHUB_TOKEN'in env));
      const w={id:123,repository:{full_name:repo},head_repository:{full_name:repo},event:'push',head_sha:mode==='wrong-sha'?'b'.repeat(40):sha,run_attempt:1,
       head_branch:mode==='wrong-branch'?'wrong':branch,path:'.github/workflows/sitemap-bound-pilot-once-20261201.yml',status:'in_progress'};
      if(mode==='hostile')throw Error('RUN_STATUS');
      if(mode==='qualified')w.path+='@refs/heads/'+branch;
      if(mode==='branch-qualified')w.path+='@'+branch;
      if(mode==='string-id')w.id=run;
      if(mode==='repository')w.repository={full_name:'elsewhere'};
      if(mode==='fork')w.head_repository={full_name:'elsewhere'};
      if(mode==='id')w.id=456;
      if(mode==='attempt')w.run_attempt=2;
      if(mode==='event')w.event='workflow_dispatch';
      if(mode==='path')w.path+='@refs/heads/main';
      if(mode==='terminal')w.status='completed';
      let rows=[w],total=1;
      if(mode==='empty'||mode==='missing-row')rows=[];
      if(mode==='conflict'||mode==='empty')total=0;
      if(mode==='duplicate'||mode==='two-rows')rows=[w,w];
      if(mode==='duplicate')total=2;
      if(mode==='null-row')rows=[null];
      if(mode==='array-like')rows={0:w,length:1};
      const data=JSON.stringify({total_count:total,workflow_runs:rows});
      return {url,redirected:false,ok:!['403','429'].includes(mode),status:['403','429'].includes(mode)?Number(mode):200,
       headers:new Headers({'content-length':mode==='oversize'?'262145':String(data.length)}),body:[Buffer.from(data)]};
    });
    if(positives.includes(mode)){await task;await access(join(dir,'jit.json'));}
    else {await assert.rejects(task,e=>!(mode in labels)||failureLabel(e)===labels[mode]);await assert.rejects(access(join(dir,'jit.json')));}
    assert.equal(calls,['missing-physical','other-series','other-index','wrong-product','wrong-binary','wrong-profile','old-series','rect-only','slot93','missing-inline','old-witness','no-witness','no-token','no-closed','attempt-two','other-job'].includes(mode)?0:1);
    assert(!('GITHUB_TOKEN'in env));
   }finally{await rm(tmp,{recursive:true,force:true});}
  });
 }
});
