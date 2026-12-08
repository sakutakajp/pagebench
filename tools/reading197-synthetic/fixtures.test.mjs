import test from 'node:test';
import assert from 'node:assert/strict';
import {prepare, sequence, takeResponse, verdict} from './fixtures.mjs';

test('only the fixed 196 controls precede the single 197 visible case', () => {
  assert.deepEqual(sequence, ['visible','inertCopy','blank','error','obscured','nonempty','unpainted']
    .map(name => [196,name]).concat([[197,'visible']]));
  assert.throws(() => prepare(197, 'footer'));
  for (const [index, name] of sequence) {
    const {spec, read, files} = prepare(index, name);
    assert.equal(new URL(spec.url).origin, 'https://pagebench-fixture.invalid');
    assert.equal(files.size, 2);
    assert.ok(read.includes(JSON.stringify(spec.url)));
    assert.doesNotThrow(() => new Function('return '+read));
  }
});

test('stop on other origins, methods, types, frames, missing IDs and duplicate reads', () => {
  const {spec, files} = prepare(197, 'visible');
  const event = {request:{url:spec.url, method:'GET'}, frameId:'f', networkId:'n', resourceType:'Document'};
  for (const other of [
    {...event, request:{...event.request, url:'https://other.invalid/'}},
    {...event, request:{...event.request, method:'POST'}}, {...event, resourceType:'Image'},
    {...event, frameId:'other'}, {...event, networkId:''},
  ]) assert.throws(() => takeResponse(files, other, 'f'), /SCOPE/);
  assert.equal(files.size, 2);
  assert.equal(takeResponse(files, event, 'f')[0], 'Document');
  assert.throws(() => takeResponse(files, event, 'f'), /SCOPE/);
});

test('197 visible reports the fixed missing-navigation reason only after the DOM read', () => {
  const {spec} = prepare(197, 'visible');
  const packet = {trace:{traceEvents:[]}, frame:'f', loader:'l'};
  const reading = {state:'READ',documentURL:spec.url,pilot197:{state:'READ'}};
  assert.equal(verdict(197,'visible',spec,packet,reading), 'FRAME_UNCONFIRMED NAV_MISSING');
  assert.equal(verdict(197,'visible',spec,packet,{...reading,state:'REJECT'}), 'DOM_UNCONFIRMED');
});
