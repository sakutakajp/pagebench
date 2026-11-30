const test=require('node:test');
const assert=require('node:assert/strict');
const {prove,reify}=require('./html-source.cjs');
const {parse}=require('./vendor/parse5');
const body=Buffer.from("<svg xmlns='http://www.w3.org/2000/svg' width='2' height='2'><rect width='2' height='2'/></svg>");
const url='data:image/svg+xml,'+encodeURIComponent(body.toString());
const quoted=url.replaceAll("'","&#39;");
const img=value=>'<img src="'+value+'">';
const run=text=>prove(text,url,body);
test('independent raw quoted attribute and HTML tree agree once',()=>{
 for(const code of ['&#39;','&#039;','&#x27;','&#X27;','&apos;']){
   const value=url.replaceAll("'",code);
   assert.equal(run('<!DOCTYPE html><main><IMG title="a > b" SrC \t=\n"'+value+'"></main>'),'QUOTED_HTML_REF');
   assert.equal(run("<img SRC='"+value+"'/>"),'QUOTED_HTML_REF');
 }
 assert.equal(run(img(url)),'QUOTED_LITERAL');
 for(const [s,expect] of [['&amp;apos;','&apos;'],['&#x26;#39;','&#39;'],['&quot;','"'],['&gt;','>']])assert.equal(reify(s).value,expect);
});
test('ambiguous or inadmissible attributes, inert contexts and alternatives never establish an owner',()=>{
 const alt=url.replaceAll('%3C','%3c');
 const b64='data:image/svg+xml;base64,'+body.toString('base64');
 const doc=img(quoted);
 for(const text of [
   '<img src='+quoted+'>','<img src="'+quoted+'" sRc="inert">','<img src="inert" SRC="'+quoted+'">',
   '<img srcset="inert" src="'+quoted+'">','<picture><source srcset="inert">'+doc+'</picture>',
   '<template>'+doc+'</template>','<noscript>'+doc+'</noscript>','<textarea>'+doc+'</textarea>',
   '<script type="text/plain">'+doc+'</script>','<!--'+doc+'-->','<div inert>'+doc+'</div>','<svg><foreignObject>'+doc+'</foreignObject></svg>',
   '<img data-src="'+quoted+'">','<image src="'+quoted+'">',doc+doc,doc+img(alt),doc+img(b64),
   doc+'<!--'+img(alt)+'-->',doc+'<template>'+img(b64)+'</template>',doc+'<i title="'+quoted+'"></i>',
   doc+'<link rel=preload href="'+quoted+'">',img(quoted.replaceAll('&#39;','&amp;#39;')),
   img(quoted.replaceAll('&#39;','&#39')),img(quoted.replaceAll('&#39;','&#x0;')),
   img(quoted.replaceAll('&#39;','&bogus;')),img(url+'#x'),doc+img(' '+url+' '),doc+'<span>'+quoted.replace('data:', 'data&colon;')+'</span>'
 ])assert.throws(()=>run(text),/^(Error: (SOURCE_TOKEN|SOURCE_CONTEXT|SOURCE_MISSING|SOURCE_REFERENCE|AMBIGUOUS_SOURCE|HTML_PARSE))$/);
 for(const val of ['&amp','&amp=','&ampz','&#0;','&#127;','&#99999999;','&notit;','&bogus;','&']){
   assert.throws(()=>reify(val),/SOURCE_REFERENCE/);
 }
});
test('pinned attribute-state tokenizer retains ambiguous ampersand before ASCII alnum or equals',()=>{
 function val(v){const t=parse('<img src="'+v+'">');return t.childNodes[0].childNodes[1].childNodes[0].attrs[0].value;}
 assert.equal(val('&ampx'),'&ampx');assert.equal(val('&amp=1'),'&amp=1');assert.equal(val('&amp;amp;'),'&amp;');
});
