export function pureTests(api){
  let n=0;
  function ok(v){if(!v)throw Error('TEST');n++;}
  function reject(f,reason){try{f();}catch(e){ok(e.message===reason);return;}throw Error('EXPECTED_REJECTION');}
  const paths=['text-length/genkou-youshi','text-length/word-counter','text-length/remaining-characters','text/hiragana-katakana','text/latin-alphabet'];
  for(const [pos,index] of api.order.entries()){
    const url='https://staging.hirameki.dev/ja/'+paths[pos]+'/';
    const spec=api.specFor({index},()=>url);ok(spec.index===index);
    reject(()=>api.specFor({index},()=>url+'?x'),'ROUTE');
    for(const mode of ['visible','footer','error','wrong','hidden','input','lateBlank','latePattern']){
      const {html,script}=api.fixture(spec,mode);
      ok(html.includes('<h1>'+spec.heading+'</h1>')&&html.includes('rows="'+spec.rows+'"')&&script.includes('pbClosed'));
      ok((html.match(/<textarea/g)||[]).length===1&&!/fetch\(|XMLHttpRequest|WebSocket|sendBeacon/.test(script));
    }
    if(spec.method){
      const label={textContent:spec.method,scrollWidth:80,clientWidth:80};
      const button={disabled:false,getAttribute:()=>'false',querySelectorAll:()=>[label]};
      const panel={querySelectorAll:()=>[button],querySelector:()=>null};
      const nodes={area:{closest:()=>panel},results:[{}]};
      ok(api.controlsFor(nodes,spec).nodes.results.at(-1)===label);
      label.textContent='other';reject(()=>api.controlsFor(nodes,spec),'METHOD');
      label.textContent=spec.method;label.scrollWidth=100;reject(()=>api.controlsFor(nodes,spec),'METHOD');
    }
  }
  reject(()=>api.specFor({index:196},()=>''),'ROUTE');
  for(const width of [160,206,320,412]){
    const height=Math.round(width*823/412),data=new Uint8Array(4*width*height).fill(239);
    const image={width,height,data},box=[40,120,160,152];
    api.verifyInterior(image,box);ok(true);
    for(let y=0;y<height;y++)for(let x=0;x<width;x++)data[4*(y*width+x)]=(x+y)%8<4?12:218;
    reject(()=>api.verifyInterior(image,box),'FIELD_COVER');
    // A normal patterned footer below the witness does not affect the input sample.
    for(let y=0;y<Math.ceil(height/2);y++)data.fill(239,4*width*y,4*width*(y+1));
    api.verifyInterior(image,box);ok(true);
    reject(()=>api.verifyInterior(image,[1,1,2,2]),'FIELD_GEOMETRY');
  }
  const {verifyOrdinary}=api, reading={state:'READ',field:[40,120,160,152],view:{}};
  reject(()=>verifyOrdinary({},'f','l',{},reading,()=>{}),'FINAL_FRAME');
  reject(()=>verifyOrdinary({},'f','l',{},{state:'REJECT'},()=>{}),'DOCUMENT');
  for(const [pos,index] of api.order.entries()){
    const url='https://staging.hirameki.dev/ja/'+paths[pos]+'/';
    const spec=api.specFor({index},()=>url);
    const rect={left:10,top:64,right:300,bottom:184,width:290,height:120};
    const limit={disabled:false,value:'100',checkVisibility:()=>true,closest:()=>null,
      getBoundingClientRect:()=>({left:12,top:30,right:170,bottom:54,width:158,height:24})};
    const label={textContent:spec.method,scrollWidth:100,clientWidth:110};
    const button={disabled:false,getAttribute:()=>'false',querySelectorAll:()=>[label]};
    const panel={querySelectorAll:s=>s.startsWith('input')?[limit]:[button],querySelector:()=>null};
    const area={value:'',defaultValue:'',closest:()=>panel,getBoundingClientRect:()=>rect,
      clientLeft:1,clientTop:1,clientWidth:288,clientHeight:118};
    const results=spec.initial.map(textContent=>({textContent,checkVisibility:()=>true}));
    const win={location:{href:url},getComputedStyle:()=>({lineHeight:'20px',paddingTop:'4px'}),
      document:{querySelector:()=>null,elementFromPoint:()=>limit}};
    const read=(cover=false)=>api.readOrdinary(win,spec,()=>({area,results}),()=>{
      if(cover)throw Error('OVERLAP');
      return [];
    });
    ok(read().view.functional==='NOT_VERIFIED_LIVE');
    ok(read(true).state==='REJECT');
    win.document.querySelector=()=>({});ok(read().state==='REJECT');win.document.querySelector=()=>null;
    area.value='fixture';ok(read().state==='REJECT');area.value='';
    results[0].checkVisibility=()=>false;ok(read().state==='REJECT');results[0].checkVisibility=()=>true;
    results[0].textContent='wrong';ok(read().state==='REJECT');results[0].textContent=spec.initial[0];
    win.location.href=url+'?x';ok(read().state==='REJECT');
  }
  return n;
}
