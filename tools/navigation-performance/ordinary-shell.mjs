// Authored fixtures. Synthetic covers are restricted to the in-memory browser.
export const shellCases=Object.freeze(['shellIdle','shellOpaque','shellTransparentHit',
  'shellPatternNoPointer','shellPseudo','shellPartial','shellClosedShadow']);
export function addShell(base,mode){
  if(!shellCases.includes(mode))throw Error('FIXTURE');
  const wrapper='<div aria-live="assertive" class="pointer-events-none fixed inset-0 flex items-end px-4 py-6 sm:items-start sm:p-6"><div class="flex w-full flex-col items-center space-y-4 sm:items-end">'+
    '<div class="pointer-events-auto w-full max-w-sm overflow-hidden rounded-lg bg-white shadow-lg ring-1 ring-black ring-opacity-5" style="display:none">fixture</div></div></div>';
  const css='[aria-live=assertive]{pointer-events:none;position:fixed;inset:0;display:flex;align-items:flex-end;padding:24px 16px;z-index:50}'+
    '[aria-live=assertive]>div{display:flex;width:100%;flex-direction:column;align-items:center}[aria-live=assertive]>div>div{pointer-events:auto}';
  const extra={
    shellIdle:'',shellOpaque:'[aria-live=assertive]{background:white}',
    shellTransparentHit:'[aria-live=assertive]{pointer-events:auto;background:transparent}',
    shellPatternNoPointer:'[aria-live=assertive]{background:repeating-linear-gradient(45deg,black 0 4px,white 4px 8px)}',
    shellPseudo:'[aria-live=assertive]>div::after{content:"";position:fixed;inset:0;background:white;pointer-events:none}',
    shellPartial:'[aria-live=assertive]::before{content:"";position:fixed;left:20px;top:20px;width:1px;height:1px;background:black}',
    shellClosedShadow:''
  };
  // Only the synthetic module holds the reference. No shadow root access is granted to the witness.
  const shadow=mode==='shellClosedShadow'?'const host=document.querySelector("[aria-live=assertive]>div");const root=host.attachShadow({mode:"closed"});root.append(document.createElement("slot"));const dot=document.createElement("i");dot.style.cssText="position:fixed;top:20px;left:20px;width:1px;height:1px;background:black;pointer-events:none";root.append(dot);':'';
  return {html:base.html.replace('</head>','<style>'+css+extra[mode]+'</style></head>').replace('</body>',wrapper+'</body>'),
          script:shadow+base.script};
}
