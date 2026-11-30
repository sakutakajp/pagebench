import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtempSync,rmSync,mkdirSync,writeFileSync,copyFileSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {runBoundary,decodeFailure,projectProbe,beforeProbe} from './probe.mjs';
import {project} from './result.mjs';
import {PLANNED_REF} from './model.mjs';

const oldCwd=process.cwd();
const v='158.0.8127.36';
const pass='{"namespace":"LOOPBACK_ONLY"}\n';
const secret='private-test-value';
const unknown={last:'UNKNOWN',failure:'UNKNOWN'};
function exercise(marks,stdout,status){
  const t=mkdtempSync(join(tmpdir(),'pb-label-')),p=join(t,'tools','font-archive-closed');
  try{
    mkdirSync(p,{recursive:true});
    writeFileSync(join(p,'worker.py'),[
      'import os, sys', 'os.write(3,'+JSON.stringify(marks)+'.encode())',
      'os.write(1,'+JSON.stringify(stdout)+'.encode())','os.write(2,b"private-test-value")',
      'sys.exit('+String(status)+')'
    ].join('\n'));
    process.chdir(t);
    let receipt;
    const ok=runBoundary(v,t,process.execPath,x=>{receipt=x;});
    assert.ok(!JSON.stringify(receipt).includes(secret));return {ok,receipt};
  }finally{process.chdir(oldCwd);rmSync(t,{recursive:true,force:true});}
}
const cases=[
 ['original success', 'AFVH',pass,0,true,'INNER_REQUIREMENTS_VERIFIED','NONE'],
 ['old success without evidence', '',pass,0,true,'UNKNOWN','UNKNOWN'],
 ['malformed evidence leaves original success intact', 'out-of-order',pass,0,true,'UNKNOWN','UNKNOWN'],
 ['no child output', '','',1,false,'UNKNOWN','UNKNOWN'],
 ['verified file then handoff, no terminal evidence','AFVH','',1,false,'EXEC_ATTEMPTED','UNKNOWN'],
 ['file missing','AFM','',1,false,'TOOL_FILE_CHECK','TOOL_MISSING'],
 ['file lookup error','AFS','',1,false,'TOOL_FILE_CHECK','TOOL_STAT_FAILED'],
 ['owner rejected','AFO','',1,false,'TOOL_FILE_CHECK','TOOL_OWNER_REJECTED'],
 ['mode rejected','AFP','',1,false,'TOOL_FILE_CHECK','TOOL_MODE_REJECTED'],
 ['type rejected','AFT','',1,false,'TOOL_FILE_CHECK','TOOL_TYPE_REJECTED'],
 ['user rejected','AFU','',1,false,'TOOL_FILE_CHECK','HOST_UID_REJECTED'],
 ['exec returned error','AFVHX','',1,false,'EXEC_ATTEMPTED','EXEC_FAILED'],
 ['inner initial import failed','AFVH','INNER_BOOTSTRAP_FAILED\n',79,false,'INNER_NODE_REACHED','INNER_BOOTSTRAP_FAILED'],
 ['inner requirements failed','AFVH','INNER_REQUIREMENTS_FAILED\n',79,false,'INNER_REQUIREMENTS_CHECK','INNER_REQUIREMENTS_FAILED'],
 ['substitute label for positive proof','AFVH','INNER_REQUIREMENTS_FAILED\n',0,false,'UNKNOWN','UNKNOWN'],
 ['positive bytes with nonzero exit','AFVH',pass,1,false,'UNKNOWN','UNKNOWN'],
 ['positive bytes with extra member','AFVH','{"namespace":"LOOPBACK_ONLY","extra":true}',0,false,'UNKNOWN','UNKNOWN'],
 ['wrong marker order','AVFH','INNER_REQUIREMENTS_FAILED\n',79,false,'UNKNOWN','UNKNOWN'],
 ['secrets on diagnostic pipe',secret,'',1,false,'UNKNOWN','UNKNOWN'],
 ['unrecognized child output','AFVH',secret,79,false,'UNKNOWN','UNKNOWN'],
 ['incomplete failure frame','AFVH','INNER_REQUIRE',79,false,'UNKNOWN','UNKNOWN'],
 ['contradictory failed file and inner output','AFM','INNER_REQUIREMENTS_FAILED\n',79,false,'UNKNOWN','UNKNOWN']
];
for(const [name,marks,stdout,status,ok,last,failure] of cases)test(name,()=>{
  assert.deepEqual(exercise(marks,stdout,status),{ok,receipt:{last,failure}});
});
test('spawn failure before child and indeterminate termination',()=>{
 const r=spawnSync('/definitely-absent-pagebench-test-child',[],{stdio:['ignore','pipe','ignore','pipe']});
 assert.deepEqual(decodeFailure(r),{last:'PARENT_BEFORE_SPAWN',failure:'SPAWN_FAILED'});
 assert.deepEqual(decodeFailure({pid:123,status:null,signal:'SIGKILL',output:[null,'',null,'AFVH']}),unknown);
});
test('real boot reached but dynamic import missing',()=>{
 const t=mkdtempSync(join(tmpdir(),'pb-bootstrap-'));
 try {const p=join(t,'probe-bootstrap.mjs');copyFileSync(new URL('./probe-bootstrap.mjs',import.meta.url),p);
 const x=spawnSync(process.execPath,[p,'--boundary','net:[42]'],{env:{},encoding:'utf8'});
 assert.equal(x.status,79);assert.equal(x.stderr,'');assert.equal(x.stdout,'INNER_BOOTSTRAP_FAILED\n');
 }finally{rmSync(t,{recursive:true});}
});
test('real bootstrap and actual inner predicate reject missing environment without a browser',()=>{
 const p=fileURLToPath(new URL('./probe-bootstrap.mjs',import.meta.url));
 const x=spawnSync(process.execPath,[p,'--boundary','net:[42]'],{env:{},encoding:'utf8'});
 assert.equal(x.status,79);assert.equal(x.stderr,'');assert.equal(x.stdout,'INNER_REQUIREMENTS_FAILED\n');
});
test('scope-bound public readback, redaction, and rejection of arbitrary status combinations',()=>{
 const scope={sha:'a'.repeat(40),run:'123',ref:PLANNED_REF,attempt:1};
 const raw={scope,phase:'RUNNER_ISOLATION',package_status:'PLACED_VERIFIED',storage:'REMOVED',image:'20261122.23.1',copies:[]};
 for (const bad of [null,{last:secret,failure:'NONE'},{...beforeProbe(),raw:secret},{last:'TOOL_FILE_CHECK',failure:'EXEC_FAILED'}]){
   assert.deepEqual(project({...raw,probe:bad},scope).isolation_probe,unknown);
 }
 assert.equal(project({...raw,probe:beforeProbe()},{...scope,run:'124'}).phase,'EVIDENCE_UNCONFIRMED');
 assert.deepEqual(project(raw,scope).isolation_probe,unknown);
 assert.deepEqual(projectProbe(beforeProbe()),beforeProbe());
 const t=mkdtempSync(join(tmpdir(),'pb-publish-'));
 try{
   writeFileSync(join(t,'cft-private-status.json'),JSON.stringify({...raw,probe:{last:'TOOL_FILE_CHECK',failure:'TOOL_OWNER_REJECTED'},raw:secret}));
   const wf='.github/workflows/font-archive-closed-once-20261130.yml';
   const env={GITHUB_ACTIONS:'true',GITHUB_REPOSITORY:'sakutakajp/pagebench',GITHUB_REF:PLANNED_REF,GITHUB_RUN_ID:'123',GITHUB_EVENT_NAME:'push',GITHUB_RUN_ATTEMPT:'1',GITHUB_SHA:scope.sha,GITHUB_WORKFLOW_REF:'sakutakajp/pagebench/'+wf+'@'+PLANNED_REF,GITHUB_WORKFLOW_SHA:scope.sha};
   const p=spawnSync(process.execPath,[fileURLToPath(new URL('./entry.mjs',import.meta.url)),'--publish'],{cwd:t,env,encoding:'utf8'});
   assert.equal(p.status,0);assert.equal(p.stderr,'');assert.ok(!p.stdout.includes(secret));
   assert.equal(readFileSync(join(t,'cft-fixed.json'),'utf8'),p.stdout.trim());
   assert.equal(JSON.parse(p.stdout).isolation_probe.failure,'TOOL_OWNER_REJECTED');
 }finally{rmSync(t,{recursive:true});}
});
