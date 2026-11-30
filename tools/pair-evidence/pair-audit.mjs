// The Lighthouse log retains Network's original type. A paired Fetch classification
// is checked separately and never rewrites the observed browser event.
export function reconcileTypes(operations,witness){
  if(!['STRICT','PREFETCH_FETCH'].includes(witness))throw Error('TRACE_BIND');
  let paired=0;
  for(const o of operations){
    if(!o.pauseType||typeof o.pauseMarked!=='boolean')throw Error('TRACE_BIND');
    if(o.type===o.pauseType)continue;
    const u=new URL(o.url);
    if(witness!=='PREFETCH_FETCH'||o.type!=='Prefetch'||o.pauseType!=='Fetch'||!o.pauseMarked||
       o.method!=='GET'||u.origin!=='https://staging.hirameki.dev'||!u.pathname.startsWith('/_nuxt/')||
       !u.pathname.endsWith('.js')||u.username||u.password||o.url.includes('?')||o.url.includes('#'))throw Error('TRACE_BIND');
    paired++;
  }
  return paired;
}
