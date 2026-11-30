"""Read-only classification after the existing controller has already rejected an event."""
from authority import require
from local_measure import LocalMeasure
from owned import ident
from runtime import Stop
from single import Single

METHODS = frozenset("""
    Page.frameAttached Page.frameDetached Page.navigatedWithinDocument Page.frameNavigated
    Page.frameStartedNavigating Page.frameStartedLoading Page.frameStoppedLoading
    Page.lifecycleEvent Page.loadEventFired Page.domContentEventFired
    Page.frameRequestedNavigation Page.frameScheduledNavigation Page.documentOpened
    Inspector.detached Inspector.targetCrashed Inspector.targetReloadedAfterCrash
    Tracing.tracingComplete Tracing.dataCollected Tracing.bufferUsage
    Runtime.consoleAPICalled Runtime.executionContextCreated Runtime.executionContextDestroyed
    Runtime.executionContextsCleared Runtime.exceptionThrown
    DOM.documentUpdated CSS.styleSheetAdded CSS.styleSheetRemoved
""".split())
FRAME_METHODS = {"Page.frameAttached", "Page.frameDetached", "Page.navigatedWithinDocument"}

def origin(exc):
    # Match the rejecting Python functions, never a method prefix, a line number,
    # a traceback string, or arbitrary frame locals. The parent has exactly one
    # require(..., FOREIGN_EVENT) and one direct raise with that label in Single.event.
    tb = exc.__traceback__
    while tb is not None:
        if tb.tb_frame.f_code is Single.event.__code__:
            cause = tb.tb_next
            if cause is None:
                return "OWNED_METHOD"
            if cause.tb_frame.f_code is require.__code__ and cause.tb_next is None:
                return "SESSION_GUARD"
            break
        tb = tb.tb_next
    return "UNKNOWN"

def relation(value, expected):
    if value is None:
        return "ABSENT"
    if not ident(value):
        return "INVALID"
    return "EXPECTED" if value == expected else "OTHER"

def project(page, exc, method, params, sender):
    branch = origin(exc)
    if branch == "OWNED_METHOD":
        if method.startswith("Page."):
            branch = "OWNED_PAGE"
        elif method.startswith("Inspector."):
            branch = "OWNED_INSPECTOR"
        elif method.startswith("Tracing."):
            branch = "OWNED_TRACING"
        else:
            branch = "UNKNOWN"
    stage = page.tally.get("stage")
    out = {
        "branch": branch, "method": method if method in METHODS else "OTHER",
        "sender": relation(sender, page.session), "pageSessionBound": ident(page.session),
        "granted": page.owner.granted is True, "closing": page.owner.closing is True,
        "stage": stage if stage in ("BIND", "NAVIGATION", "TRACE", "RENDER") else "UNKNOWN",
    }
    if method in FRAME_METHODS:
        def frame(key):
            if not isinstance(params, dict):
                return "INVALID"
            return relation(params.get(key), page.frame_key)
        out["frame"] = frame("frameId")
        if method == "Page.frameAttached":
            out["parentFrame"] = frame("parentFrameId")
    return out

class ObservedPage(LocalMeasure):
    def event(self, method, params, sender):
        try:
            return super().event(method, params, sender)
        except Stop as exc:
            if exc.args == ("FOREIGN_EVENT",) and "firstForeignEvent" not in self.tally:
                self.tally["firstForeignEvent"] = project(self, exc, method, params, sender)
            raise
