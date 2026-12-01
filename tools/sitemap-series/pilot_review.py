"""Read an already obtained official pilot ZIP. No network and no persistent database."""
import argparse
from pathlib import Path

from campaign import PLAN, PILOT_BRANCH, PILOT_PARENT, WORKFLOW, checked
from coordinator import open_ledger, restore_pilot, review_batches
from store import official_rows, parse

# Independently confirmed pilot only. This evidence pin grants no D1 write or job.
OFFICIAL = dict(repoId=1461221435, repo='sakutakajp/pagebench', attempt=1,
    ref='refs/heads/'+PILOT_BRANCH, parent=PILOT_PARENT, workflow=WORKFLOW,
    sha='e75f377e79da75e445dd000c3ca15fa805c12462', run='46662189646',
    job='142694470181', id='15496171679', jobName='staging', event='push',
    namespace='pagebench-staging-sitemap-pilot-v1', conclusion='failure',
    gates=['closed4','jit','pilot-failed','publish'], size=1914,
    digest='281bdeacc983c6fafb5ba86353308841355b3dec9808965dc7c9b33c2dc2f913')
MEMBER = 'e1ebabdeeef2ebfc4313477df46a3cf64b44bc0f5b205bdb492ce7c301edc92d'


def review(path, metadata):
    with path.open('rb') as stream:
        blob = stream.read(OFFICIAL['size'] + 1)
    rows = official_rows(blob, metadata, OFFICIAL)
    checked(len(rows) == 1 and rows[0][:2] == (PLAN, 3) and rows[0][4] == MEMBER, 'RELEASE_ROW')
    score = parse(rows[0][-1])['score']
    checked(score == 85, 'RELEASE_SCORE')
    db = open_ledger(':memory:')
    try:
        restore_pilot(db, blob, metadata, OFFICIAL)
        result = review_batches(db)
    finally:
        db.close()
    return dict(score=score, member=MEMBER, **result)


if __name__ == '__main__':
    import json
    parser = argparse.ArgumentParser()
    parser.add_argument('zip', type=Path)
    parser.add_argument('official_metadata', type=Path)
    args = parser.parse_args()
    checked(args.official_metadata.stat().st_size < 8192, 'METADATA_SIZE')
    print(json.dumps(review(args.zip, parse(args.official_metadata.read_bytes())), sort_keys=True))
