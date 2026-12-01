"""Local-only review CLI. No URL loader, workflow dispatcher or D1 client."""
import argparse
from collections import Counter
import json
from ledger import manifest_plan, PLAN, RELEASE, PER_SHARD, MAX_RUNS
from compile_plan import EXPECTED_MANIFEST, SERIES
def inventory():
    records=manifest_plan()
    print(json.dumps(dict(series=SERIES,release=RELEASE,manifest=EXPECTED_MANIFEST,proposal=PLAN,
      literal_stage_urls=0,approved_same_path_rows=len(records),shards=[len(records[i:i+PER_SHARD]) for i in range(0,len(records),PER_SHARD)],
      run_budget=MAX_RUNS,locale=Counter(r['locale'] for r in records),
      family=Counter(r['family'] for r in records),template_files=len({r['sourceCandidates'][0]['path'] for r in records}),template_blobs=len({r['sourceCandidates'][0]['blob'] for r in records})),sort_keys=True))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('operation',choices=['inventory','test'])
    if p.parse_args().operation=='inventory':inventory()
    else:
        import unittest
        import test_series
        outcome=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(test_series))
        raise SystemExit(not outcome.wasSuccessful())
