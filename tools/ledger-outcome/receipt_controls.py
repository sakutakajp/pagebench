from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from ledger_receipt import safe_facts,ENUMS,REQUIRED,NULLABLE
row={k:v[0] for k,v in ENUMS.items()} | dict.fromkeys(REQUIRED,False) | dict.fromkeys(NULLABLE,None)
assert safe_facts(row)==row
tests=0
for k in row:
    for x in [[],{},0,1,'unreviewed']:
        assert safe_facts({**row,k:x}) is None
        tests+=1
    assert safe_facts({n:v for n,v in row.items() if n!=k}) is None
    tests+=1
for k in ENUMS:
    for v in ENUMS[k]:assert safe_facts({**row,k:v})[k]==v
for k in NULLABLE:
    for v in (True,False,None):assert safe_facts({**row,k:v})[k] is v
assert safe_facts({**row,'extra':'opaque'}) is None and safe_facts(None) is None
print(json.dumps({'passed':True,'rejects':tests+2}))
