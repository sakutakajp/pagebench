"""Finite observations of CDP retirement. No source, command, or admission logic."""
METHODS = frozenset("""
Target.targetCreated Target.targetInfoChanged Target.attachedToTarget Target.detachedFromTarget
Target.targetDestroyed Target.targetCrashed Inspector.detached Inspector.targetCrashed
Page.frameSubtreeWillBeDetached Page.frameDetached Page.frameAttached Page.frameNavigated
Page.navigatedWithinDocument Page.frameStartedNavigating Page.frameRequestedNavigation
Page.frameStartedLoading Page.frameStoppedLoading Page.lifecycleEvent
Runtime.executionContextCreated Runtime.executionContextDestroyed Runtime.executionContextsCleared
CSS.styleSheetRemoved CSS.styleSheetAdded CSS.fontsUpdated DOM.documentUpdated
Network.requestWillBeSent Network.requestWillBeSentExtraInfo Network.responseReceived
Network.responseReceivedExtraInfo Network.resourceChangedPriority Network.dataReceived
Network.loadingFinished Network.loadingFailed Network.requestServedFromCache
Fetch.requestPaused Fetch.authRequired Tracing.tracingComplete
""".split())
PHASES = {
    'DISPOSE':'DISPOSE_CONTEXT', 'RETIRE':'WAIT_LIFETIME', 'CONTEXTS':'READ_CONTEXTS',
    'INVENTORY':'READ_TARGETS', 'ROOT_SELF':'READ_ROOT', 'WAIT_ACK':'BROWSER_CLOSE',
    'DRAIN':'READ_EOF', 'EOF':'COMPLETE',
}
REASONS = frozenset("""
INCOMPLETE PIPE_END PIPE_BOUND FORMAT REPLY NETWORK BOUND OWNER ORDER INSPECTOR FRAME ACTIVITY
DETACH DESTROY INFO INFO_ID INFO_FIELDS DISPOSE_REPLY CONTEXT_READBACK INVENTORY_READBACK ROOT_READBACK
""".split())

def lifetime(t):
    return {k:t.get(k) is True for k in ('disposeAck','contextsEmpty','inventoryEmpty','rootSelf','ack','eof')}

def packet_view(packet,owner,top,loader):
    # This view is tentative until the inherited strict reader accepts its envelope.
    if not isinstance(packet,dict):
        return {'kind':'INVALID'}
    if 'id' in packet:
        return {'kind':'REPLY','hasError':'error' in packet,'sessionPresent':'sessionId' in packet}
    method=packet.get('method')
    sender=packet.get('sessionId')
    key=next((k for k,v in owner.attached.items() if isinstance(sender,str) and v==sender),None)
    roles={'page':'PAGE','browser_ui':'UI','browser':'BROWSER','tab':'TAB'}
    p=packet.get('params')
    p=p if isinstance(p,dict) else {}
    frame=p.get('frameId')
    info=p.get('targetInfo')
    target=info.get('targetId') if isinstance(info,dict) else p.get('targetId')
    target_kind=roles.get(owner.rows.get(target),'UNKNOWN') if isinstance(target,str) else 'NONE'
    view=dict(kind='EVENT',method=method if isinstance(method,str) and method in METHODS else 'OTHER',
                domain=method.split('.',1)[0] if isinstance(method,str) and method.split('.',1)[0] in
                ('Target','Inspector','Page','Runtime','CSS','DOM','Network','Fetch','Tracing') else 'OTHER',
                sender='ROOT' if 'sessionId' not in packet else roles.get(owner.rows.get(key),'UNKNOWN'),
                senderDetached=isinstance(sender,str) and sender in owner.detached,
                frame='NONE' if 'frameId' not in p else 'TOP' if isinstance(frame,str) and frame==top else 'OTHER',
                target=target_kind,targetDestroyed=isinstance(target,str) and target in owner.destroyed)

    if method=='Page.navigatedWithinDocument':
        from seal import history_view
        view.update(history_view(p,top))
    elif method=='Target.targetInfoChanged' and target_kind=='PAGE':
        from history_page import url_class
        view['urlRelation']=url_class(info.get('url'))
        view['contextMatches']=info.get('browserContextId')==owner.context
        view['pageType']=info.get('type')=='page'
        view['attachment']=('ATTACHED' if info.get('attached') is True else 'UNATTACHED' if info.get('attached') is False else 'OTHER')
    elif method=='Page.lifecycleEvent':
        name=p.get('name')
        phases=('init','DOMContentLoaded','load','networkAlmostIdle','networkIdle','firstPaint',
                'firstContentfulPaint','firstMeaningfulPaint','InteractiveTime')
        view.update(lifecycle=name if name in phases else 'OTHER',
                    loader='NONE' if 'loaderId' not in p else 'OWNED' if isinstance(loader,str) and p['loaderId']==loader else 'OTHER')
    elif method=='Inspector.detached':
        view['inspector']='RENDER_PROCESS_GONE' if p.get('reason')=='Render process gone.' else 'OTHER'
    elif method=='Page.frameDetached':
        reason=p.get('reason')
        view['detachReason']=reason if reason in ('remove','swap') else 'OTHER'
    elif method=='Target.detachedFromTarget':
        sid=p.get('sessionId')
        bound=next((k for k,v in owner.attached.items() if isinstance(sid,str) and v==sid),None)
        view.update(detachedSubject=roles.get(owner.rows.get(bound),'UNKNOWN'),
                    alreadyDetached=isinstance(sid,str) and sid in owner.detached)
    return view

def failure(w,reason):
    t=w.terminal
    phase=w.close_phase if w.close_phase in PHASES else 'OTHER'
    record=dict(phase=phase,operation=PHASES.get(phase,'OTHER'),
                reason=reason if reason in REASONS else 'OTHER',
                events=min(t.get('events',0),33),revoked=w.owner.granted is False,
                brokerAbsent=w.source is None,checkpoints=lifetime(t))
    # A malformed/duplicate-key envelope is not evidence of any method or sender.
    record['packet']={'kind':'INVALID'} if reason=='FORMAT' else (getattr(w,'close_packet',None) or {'kind':'NONE'})
    return record
