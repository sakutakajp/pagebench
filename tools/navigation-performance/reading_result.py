"""Bounded projection shared by the producer and the offline archive verifier."""
import campaign as c
import release
import report

def reading_binding(index, run, head):
    c.checked(type(index) is int and index == 197, 'PILOT_INDEX')
    return {**report.binding(index, run, head), 'series':release.SERIES, 'profile':release.SERIES}

def reading_only(bind, record, view, row, unit):
    return project(bind, record, view, c.retirement_facts(row), unit)

def project(bind, record, view, retirement, unit):
    from unit_evidence import public, verified_wait
    from store import _validate_report
    series = release.SERIES
    c.checked(bind == reading_binding(197, bind['run'], bind['head']), 'NAV_BINDING')
    c.checked(c.completed_retirement(dict(clean=True, retirement=retirement))
              and verified_wait(public(unit)), 'CLEANUP')
    _validate_report(record, bind, c.PROFILE['product'])
    fcp = record['metrics']['first-contentful-paint']
    lcp = record['metrics']['largest-contentful-paint']
    c.checked(0 < fcp <= lcp, 'PAINT_METRICS')
    allowed = ('DOM_UNCONFIRMED', 'FRAME_UNCONFIRMED', 'LAST_FRAME_REJECTED',
               'DOM_AND_LAST_FRAME_CHECKS_PASSED')
    c.checked(view in [dict(series=series, finalEvidence=e, visual='UNVERIFIED',
                            interaction='NOT_VERIFIED_LIVE') for e in allowed], 'NAV_WITNESS')
    return dict(index=197, run=bind['run'], head=bind['head'], series=series,
                state='UNVERIFIED', verifiedCoverage=False, finalEvidence=view['finalEvidence'],
                finalVisual=view['visual'], interaction=view['interaction'], retirement=retirement,
                clean=True, unitEvidence=public(unit),
                performanceReading=dict(status='ATTRIBUTED', score=record['score'], fcpMs=fcp,
                    lcpMs=lcp, settings=record['settings'], chrome=record['chrome'],
                    lighthouse=record['lighthouse'], traceSha256=record['traceSha256'],
                    logSha256=record['logSha256']))
