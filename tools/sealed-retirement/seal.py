"""Private bytes for the existing independent auditor, sealed before the first disposal command."""
import json
from authority import require
from history_page import METHOD, url_class
from measure import DOC

def history_view(params,frame):
    kind=params.get('navigationType')
    return dict(shape=set(params)=={'navigationType','frameId','url'},top=params.get('frameId')==frame,
                navigationType=kind if kind in ('historyApi','fragment','other') else 'OTHER',
                urlRelation=url_class(params.get('url')))

def exact_history(view):
    return view==dict(shape=True,top=True,navigationType='historyApi',urlRelation='EXACT')

def seal_inputs(w):
    art=w.artifacts
    require(w.navigation==DOC and w.cut and w.trace_phase=='SEALED' and w.source is None and
            w.tally.get('brokerClosed') is True and w.owner.granted is False and
            art['frame']==w.frame_key and art['loader']==w.loader and art['log'] is w.log and
            isinstance(art['fetchTime'],str) and art['fetchTime'] and isinstance(art['trace'],dict),
            'PROCESS_BARRIER')
    # Recheck genuine measurement events in their original order, without invoking an event handler.
    entries=[e['params'] for e in art['log'] if e['method']==METHOD]
    require(all(exact_history(history_view(p,w.frame_key)) for p in entries) and
            len(entries)==w.tally.get('sameDocumentCount',0) and
            (not w.fixture_burst or len(entries)>=2),'PROCESS_BARRIER')
    # Same UTF-8 JSON representation and 40 MiB ceiling as the pinned audit_entry.auditor.
    frozen=json.dumps(art,separators=(',',':'),allow_nan=False).encode()
    require(0<len(frozen)<=40*1024*1024,'TRACE_LIMIT')
    w.artifacts=None
    w.log=[]
    w.tally['sealedHistoryCount']=len(entries)
    w.tally['scoreInputState']='FROZEN'
    return frozen

def restore_inputs(w):
    require(type(w._score_bytes) is bytes and w.artifacts is None and not w.log and w.ended(),
            'PROCESS_BARRIER')
    w.artifacts=json.loads(w._score_bytes)
    del w._score_bytes
    w.tally['scoreInputState']='RESTORED_AFTER_EOF'
