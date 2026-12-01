// Independently inspect the unchanged browser log in its private audit process.
export const terminalLabels=['TYPE','ERROR','CANCELED','BLOCKED','CORS','RECORDS','WIRE','LINK','COMMAND']
  .map(field=>'TRACE_BIND_TERMINAL_'+field);
export function terminalCheck(p){
  const expect=(ok,field)=>{if(!ok)throw Error('TRACE_BIND_TERMINAL_'+field);};
  expect(p.type==='XHR','TYPE');
  expect(p.errorText==='net::ERR_BLOCKED_BY_CLIENT.Inspector','ERROR');
  expect(p.canceled===false,'CANCELED');
  expect(p.blockedReason==='inspector','BLOCKED');
  expect(!Object.hasOwn(p,'corsErrorStatus'),'CORS');
}
