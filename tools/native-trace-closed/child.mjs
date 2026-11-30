// The parent creates an empty HOME for exactly one closed child process.
import {lstatSync} from 'node:fs';
import {join} from 'node:path';
import {check,fixedWrite} from './protocol.mjs';
import {openPrivateDenials} from './private-denials.mjs';
import {install,snapshot} from '../connect-postflush-closed/net-guard.mjs';
try{
  const phase=process.argv[2], keys=['PATH','LANG','TMPDIR','HOME','CHROME_PATH'];
  check(process.argv.length===3 && ['PREFETCH','FONT'].includes(phase) &&
    Object.keys(process.env).every(k=>keys.includes(k)) &&
    keys.every(k=>typeof process.env[k]==='string') && process.env.TMPDIR===process.env.HOME &&
    process.env.CHROME_PATH==='/opt/google/chrome/chrome' && process.getuid()>0);
  const home=lstatSync(process.env.HOME);
  check(home.isDirectory()&&home.uid===process.getuid()&&(home.mode&0o777)===0o700);
  install();
  const journal=openPrivateDenials(process.env.HOME);
  let result,expected;
  if(phase==='PREFETCH'){
    const {runPrefetch,validPrefetch,expectedPrefetchDenials}=await import('./prefetch.mjs');
    result=await runPrefetch();check(validPrefetch(result));expected=expectedPrefetchDenials(result);
  }else{
    const {runNative,validNative,expectedNativeDenials}=await import('./native.mjs');
    result=await runNative();check(validNative(result));expected=expectedNativeDenials(result);
  }
  const n=snapshot();check(n.installed&&n.blocked_connects===0&&n.dns_attempts===0);
  journal.finish(expected);
  fixedWrite(join(process.env.HOME,'receipt.json'),{cell:result,denials:journal.receipt()});
}catch{process.exitCode=1;}
