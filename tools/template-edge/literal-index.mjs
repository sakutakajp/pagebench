// Private process. Parse the received source as data, without evaluating it or resolving imports.
import {readFileSync, writeFileSync} from 'node:fs';
import {deflateRawSync} from 'node:zlib';
import {createRequire} from 'node:module';
const locked = createRequire(new URL('../lighthouse-once/package.json', import.meta.url));
const {parseSync} = locked('oxc-parser');
const literalPath = /^(?:\.\/|\/_nuxt\/)([A-Za-z0-9_-][A-Za-z0-9._-]{0,159}\.js)$/;
const storage = 4 * 1024 * 1024;
const wire = 32 * 1024;
function index(bytes) {
  const text = new TextDecoder('utf-8', {fatal:true}).decode(bytes);
  const result = parseSync('parent.mjs', text, {sourceType:'module'});
  if (result.errors.length) return Buffer.from('PARSER');
  const names = new Set();
  let cost = 1;
  for (const item of result.module.dynamicImports) {
    const {start, end} = item.moduleRequest;
    if (end - start > 175 || item.end - item.start !== end - start + 8) continue;
    const argument = text.slice(start, end);
    if (argument.at(-1) !== argument[0]) continue;
    const quoted = argument[0] === "'" || argument[0] === '"';
    // For template syntax, only the observed dot-relative spelling is eligible.
    // The ASCII basename check below excludes escapes, substitutions and raw line breaks.
    const plainTemplate = argument[0] === '`' && argument.startsWith('`./');
    if (!quoted && !plainTemplate) continue;
    const match = literalPath.exec(argument.slice(1, -1));
    if (!match || text.slice(item.start, item.end) !== 'import(' + argument + ')') continue;
    const name = match[1];
    if (names.has(name)) continue;
    cost += name.length + 1;
    if (cost > storage) return Buffer.from('STORAGE');
    names.add(name);
  }
  if (!names.size) return Buffer.from('NO_EDGE');
  const dictionary = '\n' + [...names].sort().join('\n') + '\n';
  const packed = deflateRawSync(dictionary);
  if (packed.length + 1 > wire) return Buffer.from('INDEX_OUTPUT');
  return Buffer.concat([Buffer.from([0]), packed]);
}
let packet = Buffer.from('INPUT');
try {
  const bytes = readFileSync(0);
  if (bytes.length && bytes.length <= 8 * 1024 * 1024) packet = index(bytes);
} catch { /* No raw source or parser errors leave this process. */ }
writeFileSync(1, packet);
