"""Single-use closed and authenticated staging entry; optional sealed owner test."""
from pathlib import Path
import sys
import json
import os

from campaign import HERE as CAMPAIGN, BRANCH, PARENT, SUBJECT, WORKFLOW
HERE = CAMPAIGN.parent/"loading-lifetime"
sys.path[:0] = [str(HERE), str(HERE.parent / "ja-font-roles"), str(HERE.parent / "template-edge"), str(HERE.parent / "inspector-terminal"), str(HERE.parent / "rum-closed"), str(HERE.parent / "quoted-source")]
sys.path.append(str(HERE.parent / "ledger-outcome"))
sys.path.append(str(HERE.parent / "module-parent"))
# Resolve the shared Wire class before inherited controllers import it.
sys.path.insert(1, str(HERE.parent / 'private-root-canary'))
import protocol
sys.path.pop(1)
import closed_producer as producer
from signed_runtime import IDENTITY
producer.IDENTITY = IDENTITY.copy()
from campaign import install_launch_check
install_launch_check(producer.service)
sys.path.append(str(HERE.parent / "foreign-event"))
sys.path.append(str(HERE.parent / "same-document"))
sys.path.append(str(HERE.parent / "method-evidence"))
sys.path.append(str(HERE.parent / "repeated-history"))
sys.path.append(str(HERE.parent / "refused-destination"))
sys.path.append(str(HERE.parent / "unit-outcome"))
sys.path.append(str(HERE.parent / "referrer-evidence"))
from module_page import ModulePage, ModuleFixture, module_gate, module_receipt, ModuleLive

from fourth import Fourth, Staged, fourth_gate

def main():
    service = producer.service
    from signed_runtime import configure
    configure(producer)
    service.HERE=CAMPAIGN
    service.DIR='tools/sitemap-series/'
    service.BRANCH,service.PARENT,service.SUBJECT,service.WF=BRANCH,PARENT,SUBJECT,WORKFLOW
    ModulePage.broker_class = ModuleLive
    producer.LocalMeasure = Staged
    producer.PercentFixture = Fourth
    producer.native_gate = lambda *a: fourth_gate(*a) if a[-1] is Fourth else module_gate(*a)
    from terminal import AUDIT_LABELS
    producer.STOPS = producer.STOPS | AUDIT_LABELS
    def receipt(row,status):
        public=module_receipt(row,status)
        if (t:=row.get('producer') or {}).get('rumTerminal') is not None:
            public['rumTerminal']=t['rumTerminal']
        if (row.get('producer') or {}).get('largeParentFixture') is True:
            public['largeParentFixture']=True
        if (row.get('producer') or {}).get('literalFanoutFixture') is True:
            public['literalFanoutFixture']=True
        if 'fontPresentation' in t:public['fontPresentation']=t['fontPresentation']
        if 'commandBudget' in t:
            public['commandBudget'] = t['commandBudget']
        if t.get('stylePrefetchFixture')=='PROMOTED_CSS_MARKED_OTHER_FINISHED':
            public['stylePrefetchFixture']=t['stylePrefetchFixture']
        if t.get('contentQueryFixture')=='FETCH_XHR_JSON_RENDERER_READ':
            public['contentQueryFixture']=t['contentQueryFixture']
        if t.get('templateLiteralFixture') is True:
            public['templateLiteralFixture']=True
        if row.get('shutdown') and (status=='PASS' or 'firstCloseFault' in t):
            from close_facts import lifetime
            public['retirement']=lifetime(row['shutdown'])
        if 'disposeLoading' in t:public['disposeLoading']=t['disposeLoading']
        for key in ('scoreInputState','retirementScope','loadingState','sealedHistoryCount','retirementHistoryCount','retirementTrail'):
            if key in t:public[key]=t[key]
        return public
    producer.fixture_receipt = receipt
    if sys.argv[1:]!=["--closed"]:return 1
    from native_barrier import diagnose
    return producer.main(native_failure=diagnose)
