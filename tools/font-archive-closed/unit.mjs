import {spawnSync} from 'node:child_process';
import {writeFileSync} from 'node:fs';
import {check,extraReceipt,git,DIR} from './admit.mjs';
try {
  const label=process.argv[2],version=label==='node24'?'v24.19.0':label==='node22'?'v22.19.0':null;
  check(process.version===version && process.argv.length===3);
  const sha=git('rev-parse','HEAD');
  const options={env:{PATH:'/usr/bin:/bin',LANG:'C'},encoding:'utf8',maxBuffer:1<<20,timeout:30000};
  const n=spawnSync(process.execPath,['--unhandled-rejections=strict','--test-reporter=tap','--test',
    DIR+'/model.test.mjs',DIR+'/entry.test.mjs',DIR+'/probe.test.mjs'],options);
  check(n.status===0 && !n.stderr && /^# tests 62$/m.test(n.stdout) && /^# pass 62$/m.test(n.stdout) &&
    ['fail','cancelled','skipped','todo'].every(k=>new RegExp('^# '+k+' 0$','m').test(n.stdout)));
  const p=spawnSync('/usr/bin/python3',['-IB',DIR+'/test_distribution.py'],options);
  check(p.status===0 && /Ran 5 tests in /.test(p.stderr) && /\nOK\s*$/.test(p.stderr) && !p.stdout);
  const probe=spawnSync('/usr/bin/python3',['-IB',DIR+'/probe-python.test.py'],options);
  check(probe.status===0 && /Ran 6 tests in /.test(probe.stderr) && /\nOK\s*$/.test(probe.stderr) && !probe.stdout);
  const setup=spawnSync('/usr/bin/python3',['-IB',DIR+'/test_setup.py'],options);
  check(setup.status===0 && /Ran 9 tests in /.test(setup.stderr) && /\nOK\s*$/.test(setup.stderr) && !setup.stdout);
  writeFileSync('cft-units-'+version+'.json',JSON.stringify(extraReceipt(version,sha)),{flag:'wx',mode:0o600});
}catch{process.exitCode=1;}

