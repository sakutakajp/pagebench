"""Third fresh restricted Chrome. Identical scheduler/collector, finite memory-only source."""
from pathlib import Path
import shutil
import subprocess
from measure import Broker,Measure
from authority import require
from runtime import Stop
from fixture_checks import checks,only_visual,QueueVisual

class MemoryBroker(Broker):
    args=()
    def __init__(self):
        self.child=subprocess.Popen([shutil.which('node'),str(Path(__file__).with_name('burst-source.mjs')),*self.args],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,close_fds=True,
            env={'PATH':'/usr/bin:/bin','LANG':'C'},cwd='/')
        self.buf=bytearray();self.bound=False

class BurstMeasure(Measure):
    broker_class=MemoryBroker
    fixture_burst=True

class QueueMeasure(BurstMeasure):
    """Only a definite negative visual observation can be carried to teardown."""
    def visible_result(self,value):
        require(type(value) is bool,'VISIBLE')
        self.tally['queueVisual']={'rendered':value}
        return value

    def glyph_result(self,fonts):
        require(type(fonts) is list and len(fonts)<=128 and all(type(x) is dict
                and type(x.get('isCustomFont')) is bool and type(x.get('glyphCount')) is int
                and 0<=x['glyphCount']<=2**31-1 for x in fonts),'FONT')
        used=any(x['isCustomFont'] and x['glyphCount']>0 for x in fonts)
        self.tally['queueVisual']['custom_font']=used
        return used

def native_gate(service,binary,row,witness='STRICT',factory=QueueMeasure):
    manager=None
    def create(process,*args):
        nonlocal manager
        manager=process
        w=factory(process,*args);w.witness=witness;return w
    service.Wire=create
    returned=False
    try:
        service.exercise(row)
        returned=True
    finally:
        # Keep the exception in flight, even if all visible bits already look good.
        code=manager.returncode if manager is not None else None
        # Return status of the already-waited systemd-run client; no extra OS query.
        row['managerWaitStatus']=code if type(code) is int and -64<=code<=255 else None
        row['serviceReturned']=returned
        row['fixtureChecks']=checks(row,binary)
    bits=row['fixtureChecks']
    t=row.get('producer') or {}
    if factory is QueueMeasure and only_visual(bits,t.get('queueVisual')):
        raise QueueVisual('QUEUE_VISUAL')
    require(all(v is True for k,v in bits.items() if not k.startswith('link_') and k!='broker_pairedPrefetchViews'),'BURST_PROOF')
    require(all(v is True for v in bits.values()),'BURST_PREFETCH_PROOF')
    if factory is QueueMeasure:
        visual=t.get('queueVisual')
        require(type(visual) is dict and set(visual)=={'rendered','custom_font'}
                and all(value is True for value in visual.values()),'BURST_PROOF')
    link=t['burstLink']
    return dict(pairs=18,acks=t['ack'],terminals=t['finished'],peak=t['peak'],readPeak=t['httpPeak'],
                observedPeak=t['observedPeak'],queued=t['queued'],drained=t['resumed'],marked=1,pairedPrefetchViews=t['pairedPrefetchViews'],link=link,font=True,clean=True)
