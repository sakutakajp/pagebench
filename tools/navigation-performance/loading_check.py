"""The old closed receipt is necessary but cannot issue a navigation grant."""
import json
from campaign import checked
import release

def basic(g):
    return {**g,'pairWitness':'OTHER_FETCH','inlineControl':'CLOSED_JA_FONT_ROLES_AND_ENDPOINT'}

def physical_record(g):
    return {**basic(g),'selection':list(release.SELECTION),'navigationSeries':release.SERIES,'physical':release.GATE}

def check_closed(d,g):
    record=json.loads((d/'closed.json').read_bytes())
    checked(record==physical_record(g),'CLOSED')
    return record
