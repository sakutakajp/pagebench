"""Local-only independent verifier for the signed .107 series. No remote release."""
import store as legacy
from campaign import BRANCH, PARENT, SELECTION, PLAN, PROFILE, signed_binding, checked

RELEASE = None
NAMESPACE = 'pagebench-staging-sitemap-ja-stable107-v2'
TABLE = 'pagebench_staging_sitemap_stable107_v2_scores'
DDL = legacy.DDL.replace(legacy.TABLE, TABLE)
ROW_READ = legacy.ROW_READ.replace(legacy.TABLE, TABLE)
INSERT_ONE = legacy.INSERT_ONE.replace(legacy.TABLE, TABLE)
METRICS, parse = legacy.METRICS, legacy.parse


def validate_report(report, binding):
    checked(binding == signed_binding(binding['index'], binding['run'], binding['head']) and
            binding['index'] in SELECTION, 'METHOD')
    legacy._validate_report(report, binding, PROFILE['product'])


def official_rows(blob, meta, expected):
    return legacy._official_rows(blob, meta, expected, {NAMESPACE:(BRANCH, PARENT, SELECTION)},
                                 PROFILE['series'], signed_binding, validate_report)


def validated(row):
    report = parse(row[-1])
    b = report['binding']
    validate_report(report, b)
    checked(row[:4] == (PLAN, b['index'], b['run'], 1) and
            legacy.hash_blob(row[-1].encode()) == row[4], 'READBACK')
    return report


def record(db, row):
    old = db.execute(ROW_READ,row[:2]).fetchall()
    if old:
        checked(old == [row], 'CONFLICT')
    else:
        validated(row)
        db.execute(INSERT_ONE,row)


def readback(db, row):
    checked(db.execute(ROW_READ,row[:2]).fetchall() == [row], 'READBACK')
    return validated(row)['score']
