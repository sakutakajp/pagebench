"""Offline review of attempt coverage. Only a checked-in snapshot can select a hosted batch."""
import io
import json
import re
from zipfile import ZipFile

from campaign import MAX_RUNS, PLAN, SELECTION, checked, pinned, target

HISTORY_PIN = 'f21784994079b5a375550e5f21c2dabfdf1da0466b10c6d9469ed2f4d77b9f76'
# These seven distinct navigation-profile jobs consumed campaign credits.
# Their outcomes are outside the standard-series score and retry history.
NAVIGATION_RUNS = frozenset((
    '46923657375', '46927990695', '46930846690', '46932630329',
    '46951077478', '46958577439', '46964532557',
))
AUTHORIZED_RUNS = MAX_RUNS - len(NAVIGATION_RUNS)
SCORED = {'OFFICIALLY_VERIFIED', 'STORED_READBACK'}
OBSERVED = SCORED | {'FAILED', 'REDIRECT_ONLY', 'UNCERTAIN'}
NAMESPACE = 'pagebench-staging-sitemap-ja-stable107-v2'


def history():
    return json.loads(pinned('plans/ja-history.json', HISTORY_PIN))


def summary(snapshot):
    checked(set(snapshot) == {'plan','runs'} and snapshot['plan'] == PLAN, 'HISTORY_PLAN')
    runs = snapshot['runs']
    checked(isinstance(runs, dict) and len(runs) <= AUTHORIZED_RUNS, 'RUN_BUDGET')
    checked(NAVIGATION_RUNS.isdisjoint(runs), 'RUN_REPLAY')
    seen = set()
    demonstrated = False
    for run, record in runs.items():
        checked(re.fullmatch(r'[1-9][0-9]{0,14}', run) and
                set(record) == {'selection','states','archive','kind','head'}, 'HISTORY_RUN')
        checked(re.fullmatch('[a-f0-9]{40}', record['head']), 'HISTORY_HEAD')
        selection, states = record['selection'], record['states']
        checked(1 <= len(selection) == len(states) <= 15 and
                all(type(i) is int and 0 <= i < 213 for i in selection) and
                len(set(selection)) == len(selection), 'HISTORY_INDEX')
        checked(all(s in OBSERVED | {'UNATTEMPTED'} for s in states), 'HISTORY_STATE')
        checked(record['kind'] in {'LEGACY','JA_BATCH','NO_ARCHIVE','IN_PROGRESS','PRE_STAGE_BINARY_PIN','PRE_STAGE_NATIVE_BARRIER','PRE_STAGE_PERCENT_CLOSE'}, 'HISTORY_KIND')
        if run == '46848516675' or record['kind'] == 'PRE_STAGE_NATIVE_BARRIER':
            checked(run == '46848516675' and record['kind'] == 'PRE_STAGE_NATIVE_BARRIER'
                    and record['head'] == 'c2ab58352cf8fead6ecfa3904b6a5321412cf142'
                    and selection == [166,170] and states == ['UNATTEMPTED']*2
                    and record['archive'] is None, 'UNKNOWN_COVERAGE')
        if run == '46854839752' or record['kind'] == 'PRE_STAGE_PERCENT_CLOSE':
            checked(run == '46854839752' and record['kind'] == 'PRE_STAGE_PERCENT_CLOSE'
                    and record['head'] == '974fb36e02c6a386d6c3a69b78f5696c9a787cd7'
                    and selection == [166,170] and states == ['UNATTEMPTED']*2
                    and record['archive'] is None, 'UNKNOWN_COVERAGE')
        if record['kind'] == 'PRE_STAGE_BINARY_PIN':
            checked(run == '46771060216' and record['head'] == '49e63bac4003928057fab37dc9a4e82c4962c6ef' and selection == [205,195] and states == ['UNATTEMPTED']*2 and record['archive'] is None,'UNKNOWN_COVERAGE')
        if record['kind'] == 'JA_BATCH':
            checked(isinstance(record['archive'], str) and re.fullmatch('[a-f0-9]{64}', record['archive']), 'ARCHIVE_PIN')
            if 4 <= len(states) <= 5 and all(s in SCORED for s in states):
                demonstrated = True
        if record['kind'] in {'NO_ARCHIVE','IN_PROGRESS'}:
            checked(record['archive'] is None and all(s=='UNCERTAIN' for s in states), 'UNKNOWN_COVERAGE')
        seen.update(i for i, s in zip(selection, states) if s != 'UNATTEMPTED')
    return AUTHORIZED_RUNS - len(runs), seen, 15 if demonstrated else 5


def select(snapshot, indices, run=None):
    remaining, seen, maximum = summary(snapshot)
    checked(remaining > 0, 'RUN_BUDGET')
    checked(all(r['kind'] != 'IN_PROGRESS' for r in snapshot['runs'].values()), 'ACTIVE_RUN')
    if run is not None:
        checked(re.fullmatch(r'[1-9][0-9]{0,14}',run) and run not in snapshot['runs'] and run not in NAVIGATION_RUNS, 'RUN_REPLAY')
    checked(isinstance(indices, tuple) and 1 <= len(indices) <= maximum
            and len(set(indices)) == len(indices), 'BATCH_SIZE')
    # The exact frozen snapshot contains one failed observation per reviewed route.
    # Any admission or score changes it, including an unattempted second page.
    held_pair = indices == SELECTION == (151,147)
    if held_pair:
        checked(snapshot == history(), 'BATCH_SCOPE')
    for ix in indices:
        row = target(ix)
        checked(ix != 3 and (ix not in seen or held_pair) and row['locale']=='ja' and
                row['target'].startswith('https://staging.hirameki.dev/ja/'), 'BATCH_SCOPE')
    return indices


def observed_run(snapshot, run, record):
    """Pure fold over independently reviewed evidence. Replay is idempotent, drift stops."""
    runs = snapshot['runs']
    prior = runs.get(run)
    if prior is not None:
        checked(prior == record or (prior['kind']=='IN_PROGRESS' and record['kind'] in {'NO_ARCHIVE','JA_BATCH'}
                and prior['selection']==record['selection'] and prior['head']==record['head']), 'HISTORY_CONFLICT')
    updated = dict(snapshot, runs={**runs, run:record})
    summary(updated)
    return updated


def reconcile(snapshot, blob, meta, independent_pin):
    from signed_store import official_rows, parse
    checked(meta.get('namespace')==NAMESPACE, 'BATCH_NAMESPACE')
    rows = official_rows(blob,meta,independent_pin)
    with ZipFile(io.BytesIO(blob)) as archive:
        outcomes = parse(archive.read('coverage.json'))['outcomes']
    verified = {r[1] for r in rows}
    states = ['OFFICIALLY_VERIFIED' if o['index'] in verified else o['state'] for o in outcomes]
    if meta['run'] not in snapshot['runs']:
        select(snapshot,SELECTION,meta['run'])
    record = dict(selection=list(SELECTION), states=states, archive=meta['digest'], kind='JA_BATCH', head=meta['sha'])
    prior = snapshot['runs'].get(meta['run'])
    if prior and prior['kind']=='JA_BATCH':
        # A second official comparison must preserve an independently read-back storage receipt.
        for n, saved in enumerate(prior['states']):
            if saved=='STORED_READBACK' and states[n]=='OFFICIALLY_VERIFIED':
                states[n]=saved
    return observed_run(snapshot, meta['run'], record)


def confirm_storage(snapshot, blob, meta, pin, readonly_db, index):
    from signed_store import official_rows, readback
    updated = reconcile(snapshot,blob,meta,pin)
    rows = [r for r in official_rows(blob,meta,pin) if r[1]==index]
    checked(len(rows)==1,'NO_VERIFIED_SCORE')
    readback(readonly_db,rows[0])
    record = updated['runs'][meta['run']]
    states = record['states'].copy()
    states[record['selection'].index(index)]='STORED_READBACK'
    return dict(updated,runs={**updated['runs'],meta['run']:dict(record,states=states)})


def official_attempt(snapshot, meta, pin):
    """Charge an authenticated run once. Missing terminal coverage holds every scheduled index."""
    from campaign import BRANCH, WORKFLOW
    checked(meta==pin and meta['repoId']==1461221435 and meta['attempt']==1 and meta['event']=='push'
            and meta['workflow']==WORKFLOW and meta['branch']==BRANCH and re.fullmatch('[0-9a-f]{40}',meta['sha']),
            'OFFICIAL_ATTEMPT')
    status = meta['status']
    checked(status in ('queued','in_progress') or (status=='completed' and meta['artifactCount']==0), 'OFFICIAL_STATUS')
    run = meta['run']
    if run not in snapshot['runs']:
        select(snapshot, SELECTION, run)
    record = dict(selection=list(SELECTION), states=['UNCERTAIN']*len(SELECTION), archive=None,
                  kind='NO_ARCHIVE' if status=='completed' else 'IN_PROGRESS', head=meta['sha'])
    return observed_run(snapshot,run,record)


def propose(snapshot, count):
    """Produce a review list only. No leases, dispatch or runtime selector."""
    remaining, seen, maximum = summary(snapshot)
    checked(type(count) is int and 1<=count<=maximum, 'BATCH_SIZE')
    checked(remaining>0 and all(r['kind']!='IN_PROGRESS' for r in snapshot['runs'].values()), 'BATCH_HELD')
    # Only propose articles using the same frozen route templates as the two verified pages.
    templates = [target(i)['sourceCandidates'] for i in (52,164)]
    candidates = []
    for ix in range(213):
        page = target(ix)
        if ix not in seen and page['locale']=='ja' and page['sourceCandidates'] in templates:
            candidates.append(ix)
            if len(candidates)==count:
                break
    return tuple(candidates)


if __name__ == '__main__':
    import sys
    from pathlib import Path
    from store import parse
    if sys.argv[1:]==['--plan']:
        state=history()
        print(json.dumps(dict(remaining=summary(state)[0],selection=select(state, SELECTION))))
    elif len(sys.argv)==5 and sys.argv[1]=='--review':
        # Pins supplied by an independent reviewer; no token and no service transport.
        archive, official, pin = map(Path,sys.argv[2:])
        checked(0<archive.stat().st_size<=200000 and 0<official.stat().st_size<=8192
                and 0<pin.stat().st_size<=8192, 'INPUT_SIZE')
        print(json.dumps(reconcile(history(),archive.read_bytes(),parse(official.read_bytes()),parse(pin.read_bytes())),sort_keys=True))
    else:
        raise SystemExit(2)
