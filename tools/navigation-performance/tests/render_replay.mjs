// Synthetic DOM and layout returns exercise control flow only. No browser, site, or user content.
import assert from 'node:assert/strict';
import {runInNewContext} from 'node:vm';
import {readFileSync} from 'node:fs';
import {expression,route} from '../profile.mjs';
import {selectPage} from '../../sitemap-series/target.mjs';
const page=selectPage(196),spec=route(page);
const original=process.argv[2] ? readFileSync(process.argv[2],'utf8') : expression(page);
function context(mode){
  const rect=(top)=>({left:10,top,right:120,bottom:top+30,width:110,height:30});
  const main={id:'main-content',contains:()=>true},panel={closest:()=>true};
  const el=(top)=>({isConnected:true,parentElement:null,getBoundingClientRect:()=>rect(top),closest:()=>null,
    contains:()=>false,checkVisibility:()=>true,scrollLeft:0,scrollTop:0,clientLeft:0,clientTop:0});
  const heading=Object.assign(el(10),{innerText:spec.heading,textContent:spec.heading});
  const area=Object.assign(el(60),{closest:s=>s.startsWith('div.')?panel:null,rows:spec.rows,
    value:'',defaultValue:'',textContent:'',placeholder:spec.placeholder});
  const result=Object.assign(el(130),{textContent:spec.initial[0]});
  const all=[heading,area,result];
  let textEl=null;
  const doc={URL:spec.url,documentElement:{lang:'ja'},visibilityState:'visible',
    fonts:Object.assign(new Set(),{status:'loaded'}),querySelector:()=>null,
    querySelectorAll:s=>s==='main'?[main]:s==='h1'?[heading]:s==='*'?all:[area],
    createTreeWalker:e=>{let next=true;return {nextNode(){if(!next)return null;next=false;return {parentElement:e,textContent:'x'};}};},
    createRange:()=>({selectNodeContents:n=>{textEl=n.parentElement;},getClientRects:()=>[textEl.getBoundingClientRect()]}),
    elementFromPoint:(_,y)=>all.find(e=>y>=e.getBoundingClientRect().top&&y<e.getBoundingClientRect().bottom)};
  main.querySelectorAll=()=>[area];panel.querySelectorAll=()=>[result];
  const win={document:doc,NodeFilter:{SHOW_TEXT:4},innerWidth:412,innerHeight:823,devicePixelRatio:1.75,
    scrollX:0,scrollY:0,visualViewport:{scale:1,offsetTop:0,offsetLeft:0,width:412,height:823},
    getComputedStyle:()=>({opacity:'1',filter:'none',clipPath:'none',maskImage:'none',mixBlendMode:'normal',transform:'none',
      color:'rgb(0,0,0)',webkitTextFillColor:'rgb(0,0,0)',content:'none',paddingLeft:'2px',paddingTop:'2px',lineHeight:'16px'})};
  win.top=win;
  if(mode==='identity')doc.documentElement.lang='en';
  if(mode==='blank')doc.querySelectorAll=()=>[];
  if(mode==='error')doc.querySelector=()=>true;
  if(mode==='value')area.value='private sentinel';
  if(mode==='initial')result.textContent='';
  if(mode==='viewport')win.innerWidth=300;
  if(mode==='hidden')area.checkVisibility=()=>false;
  if(mode==='bounds')result.getBoundingClientRect=()=>rect(820);
  if(mode==='overlay')all.push(el(10));
  if(mode==='hit')doc.elementFromPoint=()=>null;
  if(mode==='fontSize')Object.defineProperty(doc.fonts,'size',{value:1025});
  if(mode==='heading')heading.innerText='private sentinel';
  if(mode==='documentThrow')main.querySelectorAll=()=>{throw Error('private sentinel');};
  if(mode==='viewportThrow')win.getComputedStyle=()=>{throw Error('private sentinel');};
  return {window:win,document:doc};
}
const expected={good:null,identity:'DOCUMENT_IDENTITY',blank:'DOCUMENT_UNIQUE',error:'DOCUMENT_ERROR_SHELL',
  value:'DOCUMENT_INPUT_PRESENT',initial:'DOCUMENT_INITIAL',viewport:'VIEWPORT_MOBILE',hidden:'VIEWPORT_VISIBLE',
  bounds:'VIEWPORT_BOUNDS_RESULT',overlay:'VIEWPORT_OVERLAP',hit:'VIEWPORT_HIT',fontSize:'HEADING_FONTS',heading:'HEADING_TEXT',
  documentThrow:'DOCUMENT_EXCEPTION',viewportThrow:'VIEWPORT_EXCEPTION'};
for(const [mode,label] of Object.entries(expected)){
  const run=source=>JSON.parse(JSON.stringify(runInNewContext(source,context(mode))));
  const before=run(original),quiet=run(expression(page)),explained=run(expression(page,true));
  assert.deepEqual(quiet,before,mode);
  if(label){
    assert.deepEqual(before,{state:'REJECT'},mode);
    assert.deepEqual(explained,{state:'REJECT',reason:label},mode);
  }else{
    assert.equal(before.navigationView.functional,'NOT_VERIFIED_LIVE');
    assert.deepEqual(explained,before);
  }
}
console.log(Object.keys(expected).length+' paired isolated-world expression replays passed');
