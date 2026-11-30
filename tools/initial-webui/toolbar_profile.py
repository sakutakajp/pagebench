"""Closed experiment: a residual exact toolbar contradicts this arm's positive."""
from wrapper import WrapperWire

TOOLBAR = "chrome://webui-toolbar.top-chrome/"


class ToolbarWire(WrapperWire):
    def __init__(self, child, receipt, known):
        super().__init__(child, receipt, known)
        receipt["toolbar_experiment"] = "INCOMPLETE"

    def event(self, method, params, session):
        target = params.get("targetInfo")
        if (isinstance(target, dict) and target.get("type") in ("browser_ui", "tab")
                and target.get("url") == TOOLBAR):
            self.r["toolbar_experiment"] = "EXACT_TOOLBAR_OBSERVED"
            self.fail("OVERRIDE_TOOLBAR_OBSERVED")
        return super().event(method, params, session)

    def read_inventory(self, params):
        result = super().read_inventory(params)
        # Event, direct lookup and inventory must agree. The inherited
        # verifier has checked the exact UI identity behind either wrapper.
        if self.fingerprint is not None and self.fingerprint[3] == TOOLBAR:
            self.r["toolbar_experiment"] = "EXACT_TOOLBAR_OBSERVED"
            self.fail("OVERRIDE_TOOLBAR_OBSERVED")
        return result

    def exercise(self):
        super().exercise()
        self.r["toolbar_experiment"] = "COMPLETE_WITHOUT_EXACT_TOOLBAR"
