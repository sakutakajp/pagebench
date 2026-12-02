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

SERIES='STAGING_BROKERED_MOBILE_NAVIGATION_RENDER_ONLY_V1'
NAMESPACE='pagebench-staging-sitemap-navigation-render-only-v1'
import subprocess
import release
raw=(ROOT/'routes.json').read_bytes()
campaign.checked(hashlib.sha256(raw).hexdigest()=='156a24cef555b0d946a6b3a3d2d000b4d7ba3acb8fa581cee855a787536ac6ba','NAV_PIN')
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

def official_rows(blob,meta,expected):
    # Caller pins the externally verified signed checkout and independently retrieved metadata.
    h=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    parent=subprocess.check_output(['git','show','-s','--format=%P','HEAD'],cwd=ROOT,text=True).strip()
    campaign.checked(meta==expected and meta.get('sha')==h and parent==release.PARENT,'NAV_HEAD')
    gates=meta.get('gates')
    campaign.checked(gates in (['closed4','physical196','jit','pilot','publish'],
                               ['closed4','physical196','jit','pilot-failed','publish']),'NAV_GATES')
    standard={**meta,'gates':gates[:1]+gates[2:]}
    return store._official_rows(blob,standard,dict(standard),{NAMESPACE:(release.BRANCH,release.PARENT,(196,))},
                                SERIES,binding,validate)
