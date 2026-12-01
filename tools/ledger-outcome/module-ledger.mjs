// All decisions and tickets still come from the previous ledger. These finite
// observations are private to its scheduler (at most 400 admitted operations).
import {ModuleLedger as ParentLedger} from '../module-parent/module-ledger.mjs';

function sizeBand(bytes) {
  if (!Number.isInteger(bytes) || bytes <= 0) return 'INVALID';
  return bytes <= 256 * 1024 ? 'WITHIN_LIMIT' : 'OVER_LIMIT';
}

function headerEquals(headers, expected) {
  const names = Object.keys(headers).filter(name => name.toLowerCase() === 'referer');
  return names.length === 1 && headers[names[0]] === expected;
}

export class ModuleLedger extends ParentLedger {
  constructor() {
    super();
    this.observed = new Map();
  }
  register(op) {
    super.register(op);
    this.observed.set(op.network, {releaseSeen:false, completedSignal:null, releaseHandle:null});
  }
  received(network, result) {
    const before = this.retained;
    super.received(network, result);
    const seen = this.observed.get(network);
    if (!seen) return;
    const bodyIsString = typeof result.body === 'string';
    seen.http = result.responseCode === 200 ? 'OK_200' : 'OTHER';
    seen.mime = /^(?:text|application)\/(?:java|ecma)script$/.test(result.mime) ? 'JS' : 'OTHER';
    seen.size = sizeBand(result.bytes);
    seen.encodedLength = bodyIsString && result.body.length === 4 * Math.ceil(result.bytes / 3);
    seen.roomAtReceipt = bodyIsString ? before + result.body.length <= 4 * 1024 * 1024 : null;
  }
  release(network, handle, completed) {
    super.release(network, handle, completed);
    const seen = this.observed.get(network);
    if (!seen) return;
    const row = this.scripts.get(network);
    seen.releaseSeen = true;
    seen.completedSignal = completed === true ? 'TRUE' : completed === undefined ? 'ABSENT' : 'NOT_TRUE';
    seen.releaseHandle = row ? row.handle === handle : null;
  }
  refusal(phase, op, claim) {
    const row = this.scripts.get(claim.network);
    const seen = this.observed.get(claim.network);
    // Ask the unchanged registration predicate in a disposable map. No claim,
    // verification, release, ticket or IO is performed on this temporary object.
    const probe = new ParentLedger();
    probe.register(op);
    return {
      phase, eligible:probe.scripts.has(op.network), priorOperation:!!seen, priorRegistered:!!row,
      status:seen?.http ?? 'UNOBSERVED', mime:seen?.mime ?? 'UNOBSERVED',
      size:seen?.size ?? 'UNOBSERVED', encodedLength:seen?.encodedLength ?? null,
      roomAtReceipt:seen?.roomAtReceipt ?? null, retainedAtReceipt:row?.delivered ?? null,
      releaseSeen:seen?.releaseSeen ?? null, completedSignal:seen?.completedSignal ?? 'UNOBSERVED',
      releaseHandle:seen?.releaseHandle ?? null, ledgerReleased:row?.released ?? null,
      claimHandle:row ? claim.handle === row.handle : null,
      distinctChild:row ? row.url !== op.url : null,
      uniqueParent:row ? this.occurrences.get(row.url) === 1 : null,
      networkReferer:row ? headerEquals(op.startHeaders,row.url) : null,
      fetchReferer:row ? headerEquals(op.headers,row.url) : null
    };
  }
  admit(op, claim) {
    try { return super.admit(op,claim); }
    catch (error) {
      if (error.moduleCheck === 'TRANSPORT_PARENT') error.ledgerFacts = this.refusal('PAIR',op,claim);
      throw error;
    }
  }
  verifyAtRead(op) {
    try { return super.verifyAtRead(op); }
    catch (error) {
      if (error.moduleCheck === 'TRANSPORT_PARENT') error.ledgerFacts = this.refusal('PRE_READ',op,this.claims.get(op.network));
      throw error;
    }
  }
}
