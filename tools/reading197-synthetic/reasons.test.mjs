import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import test from 'node:test';
import {selectPage} from '../sitemap-series/target.mjs';
import {route} from '../navigation-performance/ordinary-profile.mjs';
import {finalEvidence} from '../navigation-performance/reading197.mjs';
import {closedFinalEvidence} from './reasons.mjs';

const spec = route(selectPage(197));
const jpeg = createRequire(new URL('../lighthouse-once/package.json', import.meta.url))('jpeg-js');
const crops = [[24,20,160,44], [32,68,120,88], [32,172,110,192], [32,208,120,228]];
const field = [48,116,164,144];
function snapshot(width, height, boxes) {
  const data = Buffer.alloc(width * height * 4, 255);
  for (const [l,t,r,b] of boxes) {
    for (let y = Math.ceil(t * height / 823); y < Math.floor(b * height / 823); y++) {
      for (let x = Math.ceil(l * width / 412); x < Math.floor(r * width / 412); x++) {
        if ((x+y)%8 < 4) data.fill(32, 4*(y*width+x), 4*(y*width+x)+3);
      }
    }
  }
  return jpeg.encode({width, height, data}, 85).data.toString('base64');
}
const good = snapshot(206, 412, crops);
const blank = snapshot(206, 412, []);
const covered = snapshot(206, 412, [...crops, field]);
const tooSmall = snapshot(80, 160, []);
function packet() {
  return {frame:'f', loader:'l', existingDocument:{pilot197:{state:'READ', field:[...field],
    view:{state:'READ', functional:'NOT_VERIFIED_LIVE', marker:spec.marker, crops:structuredClone(crops)}}},
    trace:{traceEvents:[
      {name:'navigationStart', ts:1, args:{frame:'f', data:{navigationId:'l', documentLoaderURL:spec.url}}},
      {name:'firstContentfulPaint', ts:2, args:{frame:'f'}},
      {name:'Screenshot', ts:3, pid:1, tid:2, cat:'disabled-by-default-devtools.screenshot',
        args:{source_id:1, snapshot:good}},
    ]}};
}
const cases = [
  ['normal', 'DOM_AND_LAST_FRAME_CHECKS_PASSED', () => {}],
  ['DOM rejected', 'DOM_UNCONFIRMED', (p,e,s,r) => { r.state = 'REJECT'; }],
  ['last blank after good', 'LAST_FRAME_REJECTED', (p,e,s) => {
    e.push({...s, ts:4, args:{...s.args, snapshot:blank}});
  }],
  ['last field covered after good', 'LAST_FRAME_REJECTED', (p,e,s) => {
    e.push({...s, ts:4, args:{...s.args, snapshot:covered}});
  }],
];
for (const [code, mutate] of [
  ['TRACE_EVENTS', p => { p.trace = {}; }],
  ['NAV_MISSING', p => { p.loader = 'wrong'; }],
  ['NAV_COUNT', (p,e) => { e.push({...e[0]}); }],
  ['NAV_TIME', (p,e) => { delete e[0].ts; }],
  ['NAV_REPLACED', (p,e) => { e.push({name:'navigationStart', ts:2, args:{frame:'f'}}); }],
  ['VIEW_CROPS', (p,e,s,r) => { r.view.marker = 'untrusted'; }],
  ['NO_SCREENSHOT', (p,e) => { e.pop(); }],
  ['SCREENSHOT_METADATA', (p,e,s) => { delete s.args.source_id; }],
  ['STREAM_ID', (p,e,s) => { delete s.tid; }],
  ['STREAM_CHANGED', (p,e,s) => { e.push({...s, ts:4, tid:3}); }],
  ['FCP_WINDOW', (p,e) => { e[1].ts = 5; }],
  ['LATE_RENDER', (p,e) => { e.push({name:'Paint', ts:5, args:{frame:'f'}}); }],
  ['SNAPSHOT_MISSING', (p,e,s) => { s.args.snapshot = ''; }],
  ['SNAPSHOT_SIZE', (p,e,s) => { s.args.snapshot = 'A'.repeat(2*1024*1024+1); }],
  ['SNAPSHOT_ENCODING', (p,e,s) => { s.args.snapshot = '!'; }],
  ['JPEG_DECODE', (p,e,s) => { s.args.snapshot = 'AAAA'; }],
  ['IMAGE_GEOMETRY', (p,e,s) => { s.args.snapshot = tooSmall; }],
  ['CROP_FORMAT', (p,e,s,r) => { r.view.crops[1] = ['untrusted']; }],
  ['CROP_BOUNDS', (p,e,s,r) => { r.view.crops[1][0] = -1; }],
  ['CROP_PIXELS', (p,e,s,r) => { r.view.crops[1] = [1,1,1.1,1.1]; }],
  ['FIELD_GEOMETRY', (p,e,s,r) => { r.field = [1,1,2,2]; }],
]) cases.push([code, 'FRAME_UNCONFIRMED '+code, mutate]);

cases.push(['first of two faults', 'FRAME_UNCONFIRMED FCP_WINDOW', (p,e,s) => {
  e[1].ts = 5;
  s.args.snapshot = 'marker-that-must-never-escape';
}]);
for (const [name, expected, mutate] of cases) {
  test(name, () => {
    const p = packet(), events = p.trace.traceEvents;
    mutate(p, events, events[2], p.existingDocument.pilot197);
    assert.equal(finalEvidence(p, spec), expected.split(' ')[0]);
    assert.equal(closedFinalEvidence(p, spec), expected);
  });
}
