"""First terminal predicate and finite evidence. No CDP payload or identifiers leave this function."""
FIELDS=('TYPE','ERROR','CANCELED','BLOCKED','CORS')
AUDIT_LABELS={'TRACE_BIND_TERMINAL_'+k for k in (*FIELDS,'RECORDS','WIRE','LINK','COMMAND')}

def bucket(event,key,expected,alternate=None):
    if key not in event:return 'ABSENT'
    value=event[key]
    if isinstance(value,str):
        if value==expected[0]:return expected[1]
        if alternate and value==alternate[0]:return alternate[1]
    return 'OTHER'

def terminal_view(event,linked,session,issued,ack,duplicate):
    canceled=event.get('canceled')
    view=dict(sessionOwned=session,requestLinked=linked,commandIssued=issued,ackSeen=ack,
              duplicate=duplicate,resource=bucket(event,'type',('XHR','XHR')),
              error=bucket(event,'errorText',('net::ERR_BLOCKED_BY_CLIENT.Inspector','CLIENT_INSPECTOR'),
                           ('net::ERR_BLOCKED_BY_CLIENT','CLIENT_PLAIN')),
              canceled=('ABSENT' if 'canceled' not in event else
                        'FALSE' if canceled is False else 'TRUE' if canceled is True else 'OTHER'),
              blocked=bucket(event,'blockedReason',('inspector','INSPECTOR'),('other','PROTOCOL_OTHER')),
              corsPresent='corsErrorStatus' in event)
    predicates=(('SESSION',session),('LINK',linked),('COMMAND',issued),('DUPLICATE',not duplicate),
                ('TYPE',view['resource']=='XHR'),('ERROR',view['error']=='CLIENT_INSPECTOR'),
                ('CANCELED',view['canceled']=='FALSE'),('BLOCKED',view['blocked']=='INSPECTOR'),
                ('CORS',not view['corsPresent']))
    view['reason']=next((key for key,ok in predicates if not ok),'MATCH')
    return view
