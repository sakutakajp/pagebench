"""Local-only report reader for the proposed profile. No DDL, credentials or transport."""
import hashlib
import json
import re
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str((ROOT.parent/'sitemap-series').resolve()))
import campaign
import store

SERIES='STAGING_BROKERED_MOBILE_ORDINARY_DOCUMENT_V1'
NAMESPACE='pagebench-staging-sitemap-ordinary-document-v1'
import subprocess
# Historical five-route verifier. A successor's release metadata cannot mint this namespace.
ARCHIVE_HEAD='22ce2af7f0c9630b493af85a117c6d6e60775413'
ARCHIVE_PARENT='58856302129dd98d562a7406350da32896299b80'
ARCHIVE_BRANCH='diag/sitemap-ordinary-five-once-20261203'
ARCHIVE_SELECTION=(197,200,198,202,203)
raw=(ROOT/'ordinary-routes.json').read_bytes()
campaign.checked(hashlib.sha256(raw).hexdigest()=='532c419d3a0af6e8df3954d8d9bd617869cdcdfe18d1ec72268110cb8168aa77','NAV_PIN')
ROUTES=json.loads(raw)

def binding(index,run,head):
    row=ROUTES.get(str(index))
    campaign.checked(type(index) is int and row and re.fullmatch(r'[1-9][0-9]{0,18}',run)
                     and re.fullmatch(r'[a-f0-9]{40}',head),'NAV_BINDING')
    base=campaign.signed_binding(index,run,head)
    campaign.checked(base['target']==row['url'] and base['source_template']==row['template'],'NAV_SOURCE')
    return {**base,'series':SERIES,'profile':SERIES,'browserProfile':base['profile']}

def validate(report,expected):
    index=expected['index']
    campaign.checked(expected==binding(index,expected['run'],expected['head']) and report.get('binding')==expected,'NAV_BINDING')
    proof={'series':SERIES,'marker':ROUTES[str(index)]['marker'],'viewport':'INITIAL_412_823','functional':'NOT_VERIFIED_LIVE'}
    campaign.checked(report.get('navigation')==proof,'NAV_WITNESS')
    core={k:v for k,v in report.items() if k!='navigation'}
    store._validate_report(core,expected,campaign.PROFILE['product'])
    metrics=core['metrics']
    campaign.checked(0<metrics['first-contentful-paint']<=metrics['largest-contentful-paint'],'PAINT_METRICS')

def official_rows(blob,meta,expected):
    # Caller pins the externally verified signed checkout and independently retrieved metadata.
    h=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    parent=subprocess.check_output(['git','show','-s','--format=%P','HEAD'],cwd=ROOT,text=True).strip()
    campaign.checked(meta==expected and meta.get('sha')==h==ARCHIVE_HEAD and parent==ARCHIVE_PARENT,'NAV_HEAD')
    gates=meta.get('gates')
    campaign.checked(gates in (['closed4','physicalFive','jit','pilot','publish'],
                               ['closed4','physicalFive','jit','pilot-failed','publish']),'NAV_GATES')
    standard={**meta,'gates':gates[:1]+gates[2:]}
    return store._official_rows(blob,standard,dict(standard),{NAMESPACE:(ARCHIVE_BRANCH,ARCHIVE_PARENT,ARCHIVE_SELECTION)},
                                SERIES,binding,validate)
