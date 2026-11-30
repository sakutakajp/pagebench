import assert from 'node:assert/strict';
import test from 'node:test';
import {expression,runCase} from './pixel-peer.mjs';

test('real V8 executes the exact existing-image probe in both modes',()=>{
  for(const fixture of [false,true]){
    const expr=expression(fixture);
    const cases=[['','MATCH'],['src','SOURCE_MISSING'],['duplicate','SOURCE_AMBIGUOUS'],['limit','DOM_LIMIT'],
      ['selection','SELECTION'],['incomplete','INCOMPLETE'],['natural','INTRINSIC_SIZE'],['size',fixture?'FIXTURE_SIZE':'MATCH'],
      ['hidden','VISIBILITY'],['layout','LAYOUT'],['context','CANVAS_CONTEXT'],['draw','DRAW_FAILED'],
      ['read','READ_FAILED'],['security','READ_SECURITY'],['length','SAMPLE_SIZE'],['alpha','NO_ALPHA'],
      ['center',fixture?'CENTER_RGBA':'MATCH'],['border',fixture?'BORDER_RGBA':'MATCH']];
    for(const [input,label] of cases){
      const actual=runCase(expr,fixture,input);assert.equal(actual.label,label,input);
      if(label==='MATCH') assert.deepEqual(actual.calls,['DRAW','READ']);
    }
  }
});
