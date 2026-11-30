// Test process only. Execute only the pinned probe and the fixed private fixture argument.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {pathToFileURL} from 'node:url';

const template=readFileSync(new URL('./pixel-read.js',import.meta.url),'ascii').trim();
export const fixtureSvg='<svg xmlns="http://www.w3.org/2000/svg" width=\'16\' height="16" viewBox="0 0 16 16"><g><rect width="16" height="16" fill="#318b4e"/><rect x="4" y="4" width="8" height="8" fill="#2040c0"/></g></svg>';
export const fixtureUrl='data:image/svg+xml,'+encodeURIComponent(fixtureSvg);
export function expression(fixture){return template+'('+JSON.stringify([fixtureUrl])+','+JSON.stringify(fixture)+')';}

export function runCase(code,fixture,fault='',raster){
  assert.equal(code,expression(fixture));
  const calls=[];
  const bytes=new Uint8ClampedArray(raster??1024);
  if(!raster) for(let i=0;i<256;i++){
    const x=i%16,y=Math.floor(i/16);
    bytes.set(x>=4&&x<=11&&y>=4&&y<=11?[32,64,192,255]:[49,139,78,255],4*i);
  }
  if(fault==='alpha')bytes.fill(0);
  if(fault==='center')bytes[(8*16+8)*4]^=1;
  if(fault==='border')bytes[0]^=1;
  const image={
    getAttribute(name){assert.equal(name,'src');return fault==='src'?'':fixtureUrl;},
    currentSrc:fault==='selection'?'':fixtureUrl,complete:fault!=='incomplete',
    naturalWidth:fault==='natural'?0:16,naturalHeight:fault==='size'?2:16,
    checkVisibility(options){assert.equal(options.checkOpacity&&options.checkVisibilityCSS,true);return fault!=='hidden';},
    getBoundingClientRect(){return {width:fault==='layout'?0:16,height:16};}
  };
  const context={
    drawImage(...args){
      assert.equal(args[0],image);assert.deepEqual(args.slice(1),fixture?[0,0]:[0,0,16,16]);
      calls.push('DRAW');if(fault==='draw')throw Error();
    },
    getImageData(...args){
      assert.deepEqual(args,[0,0,16,16]);calls.push('READ');
      if(fault==='security'){const e=Error();e.name='SecurityError';throw e;}
      if(fault==='read')throw Error();
      return {data:fault==='length'?bytes.subarray(0,4):bytes};
    }
  };
  const canvas={getContext(name){assert.equal(name,'2d');assert.equal(this.width,16);assert.equal(this.height,16);
    return fault==='context'?null:context;}};
  Object.freeze(image);
  const document={images:fault==='limit'?{length:4097}:fault==='duplicate'?[image,image]:[image],
    createElement(tag){assert.equal(tag,'canvas');return canvas;}};
  const result=new vm.Script(code).runInNewContext({document},{timeout:1000});
  return {label:result[0],calls};
}
if(import.meta.url===pathToFileURL(process.argv[1]||'').href){
  const request=JSON.parse(readFileSync(0,'utf8'));
  assert(['percent','percent_nopixel'].includes(request.case));
  assert.equal(request.url,fixtureUrl);
  const value=runCase(request.expression,true,request.case==='percent'?'':'center').label;
  process.stdout.write(JSON.stringify([value]));
}
