// Exercise the isolated-world source, including ranges over individual DOM characters.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {join} from 'node:path'
import test from 'node:test'
import {runInNewContext} from 'node:vm'

const [before, after]=process.argv.slice(2)
const load=(root,name)=>readFileSync(join(root,'tools/sitemap-series',name),'utf8')
const scripts=[before,after].map(root=>'(function()'+load(root,'witness.mjs').split('export function readExistingHeading()')[1]+')()')
const cards=JSON.parse(load(before,'review/179-cards.json'))
const origin='https://staging.hirameki.dev'
const rect=(left,top,right,bottom)=>({left,top,right,bottom,height:bottom-top,width:right-left})
function fixture(reverse,fault) {
  const order=reverse?[cards[1],cards[0],cards[3],cards[2]]:cards
  const title=order[0].title
  const perLine=fault==='fits'?Math.ceil(title.length/3):9
  const box=rect(15,150,205,fault==='two-visible'?198:fault==='short-box'?219:222)
  const letters=Array.from(title,(_,i)=>{
    const line=Math.floor(i/perLine), left=16+(i%perLine)*14, top=152+line*24
    return rect(left,top,left+14,top+20)
  })
  let rows=Array.from({length:Math.ceil(title.length/perLine)},(_,i)=>{
    const first=letters[i*perLine], last=letters[Math.min((i+1)*perLine,letters.length)-1]
    return rect(first.left,first.top,last.right,last.bottom)
  })
  if(fault==='no-rows')rows=[]
  if(fault==='gap')rows.splice(1,1)
  if(fault==='out-of-order')rows.reverse()
  if(fault==='partial-third')rows[2]=rect(16,202,100,223)
  if(fault==='partial-tail')rows[3]=rect(16,221,100,244)
  if(fault==='clip-left')rows[3]=rect(14,224,90,244)
  if(fault==='clip-right')rows[0]=rect(16,152,206,172)
  if(fault==='clip-top')rows[0]=rect(16,149,135,169)
  if(fault==='overlap')rows[1]=rect(16,171,140,197)
  if(fault==='character-overlap')letters[3]=letters[2]
  if(fault==='character-order')letters.reverse()
  if(fault==='character-row-missing')for(let j=9;j<18;j++)letters[j]=rect(16,228,30,248)
  if(fault==='tail-off-side')letters[letters.length-1]=rect(208,226,220,246)
  if(fault==='partial-character')letters[27]=rect(16,220,30,240)
  const hidden=fault==='image-overlay'
  const css={webkitLineClamp:'3',webkitBoxOrient:'vertical',display:'flow-root',writingMode:'horizontal-tb',
    direction:'ltr',overflowX:'hidden',overflowY:'hidden',clipPath:'none',transform:'none',maskImage:'none',lineHeight:'24px'}
  const wrongStyles={noclamp:{webkitLineClamp:'none'},lines2:{webkitLineClamp:'2'},horizontal:{webkitBoxOrient:'horizontal'},
    scroll:{overflowY:'scroll'},badheight:{lineHeight:'normal'},clip:{clipPath:'inset(2px)'},mask:{maskImage:'linear-gradient(black,transparent)'},
    sideways:{writingMode:'vertical-rl'},moved:{transform:'scale(0.5)'},display:{display:'block'}}
  Object.assign(css,wrongStyles[fault]||{})
  const parent={tagName:'H3',getBoundingClientRect:()=>fault==='ancestor-clip'?rect(15,150,205,180):box,
    clientLeft:0,clientTop:0,clientWidth:190,clientHeight:fault==='ancestor-clip'?30:72}
  const props={isConnected:true,checkVisibility:()=>true,closest:()=>null,
    getClientRects:()=>[box],getBoundingClientRect:()=>box}
  const titles=[],images=[]
  const articles=order.map((c,i)=>{
    const text={nodeType:3,textContent:c.title}
    const span={tagName:'SPAN',childNodes:[],matches:()=>fault!=='wrong-span'}
    const a={...props,parentElement:parent,classList:{contains:()=>fault!=='wrong-class'},children:[span],
      firstElementChild:span,childNodes:[span,text],innerText:!i && fault==='dom-title'?'changed':c.title,
      getAttribute:()=>'/ja/random/'+c.slug+'/', contains:e=>e===a||e===span}
    if(fault==='extra-child')a.children.push({})
    const time={...props,innerText:c.createDate,getAttribute:()=>c.createDate}
    const link={getAttribute:k=>k==='href'?a.getAttribute():a.innerText,contains:e=>e===img}
    const img={...props,parentElement:link,complete:fault!=='image-pending',naturalWidth:1200,naturalHeight:500,
      currentSrc:origin+c.image,getAttribute:k=>k==='src'?c.image:'lazy',getBoundingClientRect:()=>rect(15,20,205,100)}
    titles.push(a);images.push(img)
    return {...props,querySelectorAll:s=>({'a':[a,link],'time':[time],'h3 > a':[a],'a[aria-label] > img':[img]})[s]}
  })
  const main={querySelectorAll:()=>articles}, h={...props,innerText:'ランダム',closest:()=>main}
  const d={URL:origin+'/ja/random/',visibilityState:'visible',documentElement:{lang:'ja'},
    fonts:Object.assign(new Set(),{status:fault==='font'?'loading':'loaded'}),
    querySelectorAll:s=>s==='h1'?[h]:[main],
    createRange:()=>{let start=null;return {
      selectNodeContents:()=>{start=null},setStart:(_,at)=>{start=at},setEnd:()=>{},
      getClientRects:()=>start===null?rows:fault==='missing-character' && start===4?[]:[letters[start]]}},
    elementFromPoint(x,y) {
      if(y<100)return hidden?{}:images[0]
      if(y>=box.bottom || (fault==='covered-second' && y>=174 && y<198) ||
        (fault==='covered-third' && y>=198) || (fault==='covered-letter' && x<30))return {}
      return titles[0].firstElementChild
    }}
  return {document:d,location:{origin},innerWidth:412,innerHeight:823,
    getComputedStyle:el=>el===parent?{...css,overflowX:'visible',overflowY:fault==='ancestor-clip'?'hidden':'visible'}:css}
}
for(const reverse of [false,true]){
  const label=reverse?'random-number':'janken'
  for(const fault of ['clamped','fits','no-rows','gap','out-of-order','short-box','two-visible','partial-third','partial-tail',
    'clip-left','clip-right','clip-top','overlap','character-overlap','character-order','character-row-missing','tail-off-side',
    'partial-character','missing-character','covered-second','covered-third','covered-letter','ancestor-clip','noclamp','lines2',
    'horizontal','scroll','badheight','clip','mask','sideways','moved','display','wrong-span','wrong-class','extra-child','dom-title',
    'image-overlay','image-pending','font']){
    test(label+' '+fault,()=>{
      const [prior,now]=scripts.map(s=>JSON.parse(JSON.stringify(runInNewContext(s,fixture(reverse,fault)))))
      if(fault==='clamped'){
        assert.equal(prior.reason,'FIRST_TITLE_CLAMP_GEOMETRY')
        assert.equal(now.state,'READ')
        assert.equal(now.directory[0][0],cards[reverse?1:0].title)
      } else if(fault==='fits'){
        assert.equal(now.state,'READ');assert.deepEqual(now,prior)
      } else {
        assert.notEqual(now.state,'READ')
        if(fault.startsWith('covered-'))assert.equal(now.reason,'FIRST_TITLE_HIT')
      }
    })
  }
}
