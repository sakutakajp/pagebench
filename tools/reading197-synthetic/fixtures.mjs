// Fixed in-memory responses. No caller can choose an origin, page or request body.
import {cases, content} from '../navigation-performance/fixture.mjs';
import {fixture} from '../navigation-performance/ordinary-document.mjs';
import {expression, route, checkPaint} from '../navigation-performance/profile.mjs';
import {route as ordinaryRoute} from '../navigation-performance/ordinary-profile.mjs';
import {expression197, finalEvidence} from '../navigation-performance/reading197.mjs';
import {selectPage} from '../sitemap-series/target.mjs';
import {closedFinalEvidence} from './reasons.mjs';

export const sequence = [...cases.map(name => [196, name]), [197, 'visible']];
const origin = 'https://pagebench-fixture.invalid';
const details = new Set(('TRACE_EVENTS NAV_MISSING NAV_COUNT NAV_TIME NAV_REPLACED VIEW_CROPS ' +
  'NO_SCREENSHOT SCREENSHOT_METADATA STREAM_ID STREAM_CHANGED FCP_WINDOW LATE_RENDER SNAPSHOT_MISSING ' +
  'SNAPSHOT_SIZE SNAPSHOT_ENCODING JPEG_DECODE IMAGE_GEOMETRY CROP_FORMAT CROP_BOUNDS CROP_PIXELS ' +
  'FIELD_GEOMETRY FINAL_FRAME UNKNOWN').split(' '));

export function prepare(index, name) {
  if (!sequence.some(([i, n]) => i === index && n === name)) throw Error('CASE');
  const ordinary = index === 197;
  const page = selectPage(index);
  const source = (ordinary ? ordinaryRoute : route)(page);
  const spec = {...source, url: origin + new URL(source.url).pathname};
  const code = (ordinary ? expression197 : expression)(page);
  const from = JSON.stringify(source.url);
  if (code.split(from).length !== 2) throw Error('EXPRESSION');
  const read = code.replace(from, JSON.stringify(spec.url));
  const {html, script} = ordinary ? fixture(spec, name) : content(name);
  const files = new Map([
    [spec.url, ['Document', 'text/html; charset=utf-8', html]],
    [origin + '/_nuxt/fixture.js', ['Script', 'text/javascript', script]],
  ]);
  return {spec, read, files};
}

export function verdict(index, name, spec, packet, reading) {
  if (index === 197) {
    if (reading?.state !== 'READ' || reading.documentURL !== spec.url) return 'DOM_UNCONFIRMED';
    const input = {...packet, existingDocument: reading};
    const baseline = finalEvidence(input, spec);
    const detail = closedFinalEvidence(input, spec);
    if (baseline !== detail.split(' ')[0]) return 'VERDICT_MISMATCH';
    if (baseline === 'FRAME_UNCONFIRMED' && details.has(detail.slice('FRAME_UNCONFIRMED '.length))) return detail;
    if (baseline === 'DOM_AND_LAST_FRAME_CHECKS_PASSED') return 'PASS';
    return ['LAST_FRAME_REJECTED', 'DOM_UNCONFIRMED'].includes(baseline) ? baseline : 'UNKNOWN';
  }
  if (!['visible', 'inertCopy', 'unpainted'].includes(name)) {
    return reading?.state === 'REJECT' && Object.keys(reading).length === 1 ? 'PASS' : 'EXPECTED_REJECTION';
  }
  if (reading?.state !== 'READ' || reading.documentURL !== spec.url) return 'DOM_UNCONFIRMED';
  try {
    checkPaint(packet.trace, packet.frame, packet.loader, spec, reading.navigationView);
    return name === 'unpainted' ? 'EXPECTED_REJECTION' : 'PASS';
  } catch (err) {
    return name === 'unpainted' && err.message === 'NAV_CONTRAST' ? 'PASS' : 'PAINT';
  }
}

export function takeResponse(files, event, frame) {
  const file = files.get(event.request.url);
  if (!file || event.request.method !== 'GET' || file[0] !== event.resourceType ||
      event.frameId !== frame || !event.networkId) throw Error('SCOPE');
  files.delete(event.request.url);
  return file;
}
