"""Closed measurements only. Missing or malformed evidence is never positive."""
from runtime import Stop
PRODUCT = "Chrome/158.0.8127.36"

def exact(actual,expected):
    return type(actual) is type(expected) and actual==expected

def checks(row,binary):
    t=row.get('producer') if type(row.get('producer')) is dict else {}
    shutdown=row.get('shutdown') if type(row.get('shutdown')) is dict else {}
    link=t.get('burstLink') if type(t.get('burstLink')) is dict else {}
    out={}
    def field(source,key,label,test):
        value=source.get(key)
        out[label]=None if value is None else test(value)
    def equal(source,key,label,value):
        field(source,key,label,lambda x:exact(x,value))
    equal(row,'binary','binary',binary)
    equal(row,'chrome','chrome',PRODUCT)
    for k in ('inside_boundary','page_bound','source_closed','source_removed','clean_protocol',
              'unit_collected','root_removed','rendered','custom_font','trace_closed'):
        equal(row,k,k,True)
    equal(row,'unit_exit','unit_exit','CLEAN')
    equal(row,'path_coverage','path_coverage','FIXTURE_SESSION_RECONCILED')
    field(row,'paths','paths',lambda v:type(v) is dict and set(v)=={'fixed','redacted','missing'} and all(exact(x,0) for x in v.values()))
    equal(row,'cdp_denied','dispositions',0)
    field(row,'trace_bytes','trace_bytes',lambda v:type(v) is int and 0<v<=30*1024*1024)
    for k in ('disposeAck','contextsEmpty','inventoryEmpty','rootSelf','ack','eof'):
        equal(shutdown,k,'close_'+k,True)
    for k,v in [('brokerClosed',True),('denials',[]),('unconfirmedDispositions',0),('http',18),('ack',18),
                ('finished',18),('pairMessagesWritten',18),('peak',6),('httpPeak',6),('marked',1),('pairedPrefetchViews',1)]:
        equal(t,k,'broker_'+k,v)
    for k in ('pauses','reads','acks','finished','terminals'):
        equal(row,k,'page_'+k,18)
    field(t,'observedPeak','observed_peak',lambda v:type(v) is int and 6<v<=400)
    field(t,'queued','queued',lambda v:type(v) is int and 0<v<=18)
    field(t,'resumed','drained',lambda v:type(t.get('queued')) is int and exact(v,t['queued']))
    for k,v in [('network','Other'),('fetch','Fetch'),('pauseMarked',True)]:
        equal(link,k,'link_'+k,v)
    return out

class QueueVisual(Stop):
    """Positive read yielding a negative fixture result, corroborated after retirement."""

def only_visual(bits,evidence):
    failures={k for k,v in bits.items() if v is not True}
    return (bool(failures) and failures<={'rendered','custom_font'}
            and type(evidence) is dict and set(evidence)=={'rendered','custom_font'}
            and all(type(evidence[k]) is bool and evidence[k] is bits[k] for k in evidence))
