import{classifyRequest as base}from'./staging-measurement-policy.mjs';import{beaconRead}from'../../staging-beacon-policy-v2/beacon-read.mjs';import{allowed}from'../../staging-beacon-policy-v2/static-policy.mjs';
export{TARGET,contentKind,responseMime,routeEvidence}from'./staging-measurement-policy.mjs';
export function classifyRequest(e,page){const c=base(e,page);if(c.code==='SCOPE'&&beaconRead(e.request,e.resourceType)&&allowed(e.request,e.resourceType))return{code:'ALLOW',kind:'STATIC'};return c;}
