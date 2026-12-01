"""Single-use closed and authenticated staging entry; optional sealed owner test."""
from pathlib import Path
import sys
import json
import os

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "ja-font-roles"), str(HERE.parent / "template-edge"), str(HERE.parent / "inspector-terminal"), str(HERE.parent / "rum-closed"), str(HERE.parent / "quoted-source")]
sys.path.append(str(HERE.parent / "ledger-outcome"))
sys.path.append(str(HERE.parent / "module-parent"))
# Resolve the shared Wire class before inherited controllers import it.
sys.path.insert(1, str(HERE.parent / 'private-root-canary'))
import protocol
sys.path.pop(1)
import closed_producer as producer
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
    from font_roles import build_root
    service.build = build_root
    service.HERE = HERE
    service.DIR = "tools/loading-lifetime/"
    service.BRANCH = "diag/loading-lifetime-staging-once-20261201"
    service.PARENT = "e31e1ed0d27141c376d023db44fa43db6ae0258e"
    service.SUBJECT = "measurement: reconcile owned page loading lifetime after score seal (20261201)"
    service.WF = ".github/workflows/loading-lifetime-staging-once-20261201.yml"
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
    # This opt-in can only end the invocation. Even a successful check cannot
    # navigate, initialize Chrome, emit a score, or leave an unconsumed grant.
    if "PB_SEALED_OWNER_CHECK" in os.environ:
        status = "CHECK_FAILED"
        try:
            producer.require(os.environ["PB_SEALED_OWNER_CHECK"]=="1" and
                             sys.argv[1:]==["--staging"],"ARGS")
            service.admission()
            scope=producer.identity()
            directory=Path(os.environ["RUNNER_TEMP"])/("pagebench-staging-"+scope["run"])
            witness=producer.use_once(directory,scope)
            producer.Broker.grant={**scope,"binary":producer.BINARY,"pairWitness":witness,"moduleWitness":"DYNAMIC_LITERAL_LOADED","endpointWitness":"CLOSED_JA_FONT_ROLES_AND_ENDPOINT"}
            status=producer.LocalMeasure.broker_class.check_only()
        except producer.Stop as exc:
            status=str(exc) if str(exc) in ("ARGS","ADMISSION","JIT","CONSUMED","BROKER_CLEANUP") else "CHECK_FAILED"
        print(json.dumps({"sealedOwnerCheck":status}),flush=True)
        return int(status!="ZERO_OPERATIONS")
    if sys.argv[1:] not in (["--closed"],["--staging"]):
        print('{"status":"ARGS"}')
        return 1
    return producer.main()

if __name__ == "__main__":
    sys.exit(main())
