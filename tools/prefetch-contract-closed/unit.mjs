import {spawnSync} from 'node:child_process';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {check,counts,fixedWrite,git,suites,unitNames,versions} from './protocol.mjs';
const name=process.argv[2];let tmp;
try{
  check(process.argv.length===3&&unitNames.includes(name)&&process.version===versions[name]);
  const sha=git('rev-parse','HEAD');check(sha===process.env.GITHUB_SHA);
  tmp=mkdtempSync(join(tmpdir(),'pb-prefetch-contract-units-'));
  const proof={version:process.version,sha,groups:{},passed:true};
  for(const [label,files] of Object.entries(suites)){
    const p=spawnSync(process.execPath,['--unhandled-rejections=strict','--test-concurrency=1',
      '--test-reporter=tap','--test',...files],{env:{PATH:'/usr/bin:/bin',HOME:tmp,TMPDIR:tmp,LANG:'C.UTF-8'},
      encoding:'utf8',timeout:90000,maxBuffer:1048576});
    const end=Object.fromEntries([...(p.stdout??'').matchAll(/^# (tests|pass|fail|skipped|cancelled|todo) (\d+)$/gm)]
      .map(m=>[m[1],Number(m[2])]));
    const ok=p.status===0&&!p.error&&!p.stderr&&end.tests===counts[label]&&end.pass===counts[label]&&counts[label]>0&&
      ['fail','skipped','cancelled','todo'].every(k=>end[k]===0);
    proof.groups[label]=ok?end.pass:0;proof.passed&&=ok;
  }
  fixedWrite('prefetch-contract-'+name+'.json',proof);console.log(JSON.stringify(proof));check(proof.passed);
}catch{process.exitCode=1;}finally{if(tmp)rmSync(tmp,{recursive:true,force:true});}
