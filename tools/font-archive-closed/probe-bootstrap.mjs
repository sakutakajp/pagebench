// Only the empty-mount, no-Chrome probe invokes this file. No raw exception output.
let failure='INNER_BOOTSTRAP_FAILED';
try {
  if(process.argv.length!==4 || process.argv[2]!=='--boundary')throw Error();
  const {boundary}=await import('./inner.mjs');
  failure='INNER_REQUIREMENTS_FAILED';
  boundary(process.argv[3]);
  console.log(JSON.stringify({namespace:'LOOPBACK_ONLY'}));
} catch {
  console.log(failure);
  process.exitCode=79;
}
