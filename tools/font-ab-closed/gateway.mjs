// Test-only A/B adapter. B.request is literally the unmodified Slot44 method.
import {FontGateway} from '../font-http-closed/gateway.mjs';import {FixtureGateway} from '../cdp-startup-diagnostic/fixture-gateway.mjs';
import {DOCUMENT,FONT} from './config.mjs';
export class GuardedB extends FontGateway{
 constructor(...a){super(...a);this.mode='SINGLE';this.fetchEnabled=0;this.fetchOmitted=0;this.fontHttp200=false;this.passiveStarts=0;this.passiveActive=new Set();}
 async call(method,...args){if(method==='Fetch.enable')this.fetchEnabled++;return super.call(method,...args);}
 async receive(raw){if(typeof raw==='string'&&raw.length<=1048576){let m;try{m=JSON.parse(raw);}catch{}if(m){this.events.reply(m);this.events.network(m,this.primary,this.sessions.get(this.primary)?.frame);
 if(m.sessionId===this.primary){const p=m.params||{},r=p.response;if(m.method==='Network.requestWillBeSent'&&p.type==='Font'){this.passiveStarts++;this.passiveActive.add(p.requestId);if(this.observeOnly&&(this.passiveStarts>64||this.passiveActive.size>6))this.fail('FIXTURE_RESPONSE');}
 if(m.method==='Network.responseReceived'&&[DOCUMENT,FONT].includes(r?.url)){if(r.status!==200||r.fromServiceWorker||p.type==='Font'&&r.mimeType!=='font/woff2')this.fail('FIXTURE_RESPONSE');else if(r.url===DOCUMENT&&p.type==='Document'&&r.mimeType==='text/html')this.stats.html200=true;else if(r.url===FONT&&p.type==='Font')this.fontHttp200=true;}
 if(['Network.loadingFinished','Network.loadingFailed'].includes(m.method)){this.fontActive.delete(p.requestId);this.passiveActive.delete(p.requestId);}
 }}}
 return FixtureGateway.prototype.receive.call(this,raw);
 }
}
export class ObserveA extends GuardedB{
 constructor(...a){super(...a);this.observeOnly=true;}
 async protectPage(m){this.settingUp=true;try{return await super.protectPage(m);}finally{this.settingUp=false;}}
 async call(method,...args){if(method==='Fetch.enable'){if(!this.settingUp||this.fetchOmitted||args[1]!==this.primary)throw Error('A_SETUP');this.fetchOmitted++;return {};}
 return super.call(method,...args);}
 async request(e,id){this.localReason='UNEXPECTED_PAUSE_A';await this.call('Fetch.failRequest',{requestId:e.requestId,errorReason:'BlockedByClient'},id);this.abortAck++;this.events.stop();this.fail('FIXTURE_STOP');}
}
