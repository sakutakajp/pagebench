import {readFileSync} from 'node:fs';
export const cases = Object.freeze(['visible','inertCopy','blank','error','obscured','nonempty','unpainted']);
export function content(name) {
  if (!cases.includes(name)) throw Error('FIXTURE');
  const css = '*{box-sizing:border-box}body{margin:12px;background:white;color:#161616;font:16px/22px sans-serif}textarea{display:block;width:100%;height:72px;padding:4px;font:16px/20px sans-serif;color:#222}textarea::placeholder{color:#555;opacity:1}.sr-only{display:none}';
  // Source TextCounter result wrapper and flex item; closed document only.
  const resultLayout = '.flex{display:flex}.justify-end{justify-content:flex-end}.mt-4{margin-top:1rem}';
  let html=readFileSync(new URL('./fixtures/196.html',import.meta.url),'utf8')
      .replace('<head>','<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="icon" href="data:,"><style>'+css+resultLayout+'</style><script type="module" src="/_nuxt/fixture.js"></script>');
  if(name==='blank')html=html.replace(/<article[\s\S]*?<\/article>/,'').replace('<h1>','<h1 style="color:white">');
  if(name==='unpainted')html=html.replace('<h1>','<h1 style="color:white">');
  if(name==='error')html=html.replace('</main>','<section data-nuxt-error>500</section></main>');
  if(name==='obscured')html=html.replace('</body>','<aside style="position:fixed;inset:0;z-index:2000;pointer-events:none;background:#999"></aside></body>');
  if(name==='nonempty')html=html.replace('</textarea>','closed fixture input</textarea>');
  // Both controls have identical appearance. Only the closed document installs a handler.
  // cloneNode does not copy addEventListener registrations. No input event is generated.
  const script=name==='blank'?'export {};':"const t=document.querySelector('textarea');t.addEventListener('input',()=>{document.querySelector('.text-xl').textContent=t.value.length+'文字'});"+
    (name==='inertCopy'?"t.replaceWith(t.cloneNode(true));":"");
  const marker=name==='inertCopy'?"if(t.isConnected||t===document.querySelector('textarea'))throw Error();":"";
  return {html,script:script+marker+"document.documentElement.dataset.pbClosed='ready';"};
}
