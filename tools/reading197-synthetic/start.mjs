// Emit a fixed marker before loading the worker's npm dependencies.
import {writeSync} from 'node:fs';
writeSync(1, 'SYNTHETIC NODE_ENTRY\n');
try {
  const {run} = await import('./physical.mjs');
  await run();
} catch {
  writeSync(1, 'SYNTHETIC STOP WORKER_INIT\n');
  process.exitCode = 1;
}
