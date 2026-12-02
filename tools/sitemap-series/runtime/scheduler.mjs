// Only the private controller channel can release an admitted handle. It does so
// after both fulfillment ACK and loadingFinished, in either order.
import {performance} from 'node:perf_hooks';
import {Operations,check,limits,verifyPair} from './operations.mjs';
import {ModuleLedger} from '../../template-edge/module-ledger.mjs';
import {styleHints} from './style-hints.mjs';
import {outgoing as legacyOutgoing} from '../../module-parent/https.mjs';
import {outgoing} from './https.mjs';
import {documentFor} from '../target.mjs';
export const faults='OP_TOTAL_LIMIT OP_ACTIVE_LIMIT CONNECTION_LIMIT PAUSE_TOTAL REQUEST_TOTAL HALF_TIMEOUT HALF_MEMORY QUEUE_MEMORY QUEUE_DEADLINE PERMIT_DEADLINE PERMIT_STATE PAIR_MESSAGE'.split(' ');
export class Scheduler {
  constructor(owner,read,reply,fail,ua,now=()=>performance.now()){
    this.owner=owner;this.modules=new ModuleLedger();
    this.ops=new Operations(owner,(op,signal,charge)=>{
      this.verifyStyle(op);
      if(op.kind==='NOVEL_SAMPLE')check(this.documentReleased,'NAVIGATION');
      const parent=this.modules.verifyAtRead(op);
      return read(op,signal,charge,parent);
    });this.reply=reply;this.fail=fail;this.ua=ua;this.now=now;
    this.ids=new Set();this.handles=new Set();this.queue=[];this.leases=new Map();this.tasks=new Set();
    this.memory=0;this.closed=false;this.queued=0;this.resumed=0;this.peak=0;this.waitUs=0;this.document=false;
  }
  verifyStyle(op){
    if(!op.stylePrefetch)return;
    check(this.document && this.styleDocument,'STYLE_DOCUMENT');
    this.styleLinks??=styleHints(this.styleDocument,documentFor(this.owner.campaignPage));
    check(this.styleLinks.has(op.url),'STYLE_HINT');
  }
  add(start,pause,claim){
    check(!this.closed,'STOPPED');
    const op=verifyPair(start,pause,this.owner);
    this.verifyStyle(op);
    if(op.kind==='NOVEL_SAMPLE')check(this.documentReleased,'NAVIGATION');
    const parent=this.modules.admit(op,claim);
    if(this.owner.campaignPage)outgoing(op,this.ua,parent,this.owner.campaignPage);
    else legacyOutgoing(op,this.ua,parent); // Full registered policy and public header checks precede FIFO entry.
    check(!this.ids.has(op.network)&&!this.handles.has(op.handle),'REPLAY');
    check(this.ids.size<limits.count,'REQUEST_TOTAL');
    check(op.kind==='MAIN_HTML'?this.ids.size===0:this.ids.size>0,'NAVIGATION');
    const bytes=Buffer.byteLength(JSON.stringify([start,pause]));
    check(bytes<=524288&&this.memory+bytes<=4*1024*1024,'QUEUE_MEMORY');
    this.memory+=bytes;this.ids.add(op.network);this.handles.add(op.handle);
    const delayed=this.leases.size===limits.active||(op.kind!=='MAIN_HTML'&&!this.document);
    if(delayed)this.queued++;
    this.modules.register(op);
    this.queue.push({start,pause,handle:op.handle,network:op.network,doc:op.kind==='MAIN_HTML',bytes,at:this.now(),delayed});
    this.drain();
  }
  expire(){
    const t=this.now();
    if(this.queue.length&&t-this.queue[0].at>=20000)this.fail('QUEUE_DEADLINE',this.queue[0].handle);
    for(const [h,r] of this.leases)if(!this.closed&&t-r.at>=16000)this.fail('PERMIT_DEADLINE',h);
  }
  drain(){
    this.expire();
    while(!this.closed&&this.queue.length&&this.leases.size<limits.active){
      if(!this.document&&!this.queue[0].doc)return;
      const p=this.queue.shift();this.memory-=p.bytes;
      const at=this.now();this.waitUs+=Math.max(0,Math.round((at-p.at)*1000));
      if(p.delayed)this.resumed++;
      this.leases.set(p.handle,{network:p.network,at,delivered:false});this.peak=Math.max(this.peak,this.leases.size);
      const task=this.ops.run(p.start,p.pause).then(result=>{
        if(this.closed)return;
        this.modules.received(p.network,result);
        // Account for synchronous evidence processing against the original deadlines.
        this.expire();if(this.closed)return;
        this.leases.get(p.handle).delivered=true;
        if(p.doc){
          this.documentNetwork=p.network;this.documentHandle=p.handle;this.document=true;
          if(result.mime==='text/html' && result.bytes>0 && result.bytes<=262144){
            this.styleDocument=Buffer.from(result.body,'base64');
            check(this.styleDocument.length===result.bytes,'STYLE_DOCUMENT');
          }
        } // Subresources may begin before the main browser terminal.
        this.reply({handle:p.handle,...result});
        if(p.doc)this.drain();
      }).catch(err=>this.fail(err.message,p.handle,null,err.moduleCheck,err.ledgerFacts,err.redirect)).finally(()=>this.tasks.delete(task));
      this.tasks.add(task);
    }
  }
  release(handle,network,completed){
    const r=this.leases.get(handle);
    check(!this.closed&&r?.delivered&&r.network===network,'PERMIT_STATE');
    this.expire();check(!this.closed,'STOPPED');
    this.modules.release(network,handle,completed);
    if(network===this.documentNetwork && handle===this.documentHandle)this.documentReleased=true;
    this.leases.delete(handle);this.drain();
  }
  receipt(){
    check(!this.closed&&!this.queue.length&&!this.leases.size&&!this.tasks.size&&this.ops.ids.size===this.ids.size,'PERMIT_STATE');
    return {closed:true,ops:this.ids.size,bytes:this.ops.bytes,peak:this.peak,httpPeak:this.ops.peak,queued:this.queued,
      resumed:this.resumed,queueWaitUs:this.waitUs};
  }
  stop(){this.closed=true;this.ops.stop();this.queue=[];this.memory=0;}
}
