"""Third fresh restricted Chrome. Identical scheduler/collector, finite memory-only source."""
from pathlib import Path
import shutil
import subprocess
from measure import Broker,Measure
from authority import require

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

def native_gate(service,binary,row,witness='STRICT',factory=BurstMeasure):
    def create(*args):
        w=factory(*args);w.witness=witness;return w
    service.Wire=create
    service.exercise(row)
    t=row['producer']
    require(row['binary']==binary and row['inside_boundary'] and row['page_bound'] and row['source_closed']
            and row['source_removed'] and row['clean_protocol'] and row['unit_collected'] and row['root_removed']
            and row['unit_exit']=='CLEAN' and row['shutdown']['eof'] and t['brokerClosed'] and not t['denials']
            and not any(row['paths'].values()) and row['rendered'] and row['custom_font'] and row['trace_closed']
            and t['http']==t['ack']==t['finished']==row['pauses']==18 and t['peak']==t['httpPeak']==6
            and t['observedPeak']>6 and 0<t['queued']==t['resumed'] and t['marked']==1,'BURST_PROOF')
    link=t.get('burstLink',{})
    require(t['pairedPrefetchViews']==1 and link.get('network')=='Other' and link.get('fetch')=='Fetch'
            and link.get('pauseMarked') is True,'BURST_PREFETCH_PROOF')
    return dict(pairs=18,acks=t['ack'],terminals=t['finished'],peak=t['peak'],readPeak=t['httpPeak'],
                observedPeak=t['observedPeak'],queued=t['queued'],drained=t['resumed'],marked=1,pairedPrefetchViews=t['pairedPrefetchViews'],link=link,font=True,clean=True)
