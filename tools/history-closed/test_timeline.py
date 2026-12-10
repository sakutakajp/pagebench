import copy
import unittest
from timeline import Hold, project, trace_timeline

url="https://timeline.invalid/one"
other="https://timeline.invalid/two"
def anchor(loader,u=url):
    return dict(frame="top",loader=loader,url=u)
def doc(loader="target",u=url,r="r"):
    return [
        ("Page.frameStartedNavigating",dict(frameId="top",url=u,loaderId=loader,navigationType="differentDocument")),
        ("Network.requestWillBeSent",dict(frameId="top",loaderId=loader,type="Document",requestId=r,request=dict(url=u,method="GET"))),
        ("Network.responseReceived",dict(frameId="top",loaderId=loader,type="Document",requestId=r,response=dict(url=u,status=200,mimeType="text/html"))),
        ("Page.frameNavigated",dict(frame=dict(id="top",loaderId=loader,url=u))),
        ("Network.loadingFinished",dict(requestId=r))]
def nav(loader,u,t):
    return dict(name="navigationStart",ts=t,args=dict(frame="top",data=dict(documentLoaderURL=u,navigationId=loader,isOutermostMainFrame=True,isLoadingMainFrame=True)))
def mark(s,t):
    return dict(name="pb-history-"+s,ts=t,cat="blink.user_timing")
def sample(action):
    log=doc(); before=anchor("target"); after=before.copy()
    events=[nav("target",url,2),mark("begin",3),mark("end",7)]
    if action in ("REPLACE","PUSH"):
        log.append(("Page.navigatedWithinDocument",dict(frameId="top",navigationType="historyApi",url=url)))
        events.extend([nav("history","",4),dict(name="RenderFrameHostImpl::DidCommitSameDocumentNavigation",ts=5,ph="X",args=dict(url=url,render_frame_host=dict(frame_type="PRIMARY_MAIN_FRAME")))])
    elif action in ("RELOAD","OTHER_URL"):
        u=other if action=="OTHER_URL" else url
        log+=doc("second",u,"s");after=anchor("second",u);events.append(nav("second",u,4))
    return [events,log,anchor("initial","about:blank"),before,after,action]

class Timeline(unittest.TestCase):
    def held(self, action, mutate, label):
        args=sample(action);mutate(args)
        with self.assertRaisesRegex(Hold,"^"+label+"$"): trace_timeline(*args)
    def test_unknown_projection_is_redacted(self):
        a=sample("PUSH");a[0][3]["args"]["data"].update(documentLoaderURL="https://private.invalid/internal")
        facts=project(*a[:-1])
        self.assertEqual(facts["starts"]["OTHER_DISTINCT"],1)
        self.assertNotIn("private",str(facts));self.assertNotIn(url,str(facts))
    def test_no_action(self):
        r=trace_timeline(*sample("CONTROL"));self.assertEqual(r["cdpRelation"],"UNCHANGED");self.assertFalse(r["liveAdmission"])
    def test_replace(self):
        r=trace_timeline(*sample("REPLACE"));self.assertEqual((r["cdpRelation"],r["markerRelation"]),("SAME_DOCUMENT","ONE_START_IN_ACTION"));self.assertFalse(r["liveAdmission"])
    def test_push(self):
        r=trace_timeline(*sample("PUSH"));self.assertEqual((r["historyEvents"],r["insideAction"]),(1,1))
    def test_no_late_even_with_history(self):
        a=sample("PUSH");a[0].pop(3);self.assertEqual(trace_timeline(*a)["markerRelation"],"NO_LATE_START")
    def test_history_count_alone(self):
        a=sample("REPLACE");a[0][3]["ts"]=8; r=trace_timeline(*a)
        self.assertEqual(r["markerRelation"],"UNRESOLVED");self.assertFalse(r["liveAdmission"])
    def test_same_url_reload(self):
        self.assertEqual(trace_timeline(*sample("RELOAD"))["relation"],"NEW_DOCUMENT_REJECTED")
    def test_other_url(self):
        self.assertEqual(trace_timeline(*sample("OTHER_URL"))["relation"],"NEW_DOCUMENT_REJECTED")
    def test_second_request_id_must_match(self):
        self.held("RELOAD",lambda a:a[1][7][1].update(requestId="wrong"),"NEGATIVE_RESPONSE_ID")
    def test_missing_second_commit(self):
        self.held("RELOAD",lambda a:a[1].pop(8),"NEGATIVE_DOCUMENT_COUNT")
    def test_missing_target(self):
        self.held("REPLACE",lambda a:a[0].pop(0),"TARGET_MISSING_OR_DUPLICATE")
    def test_duplicate_target(self):
        self.held("REPLACE",lambda a:a[0].append(copy.deepcopy(a[0][0])),"TARGET_MISSING_OR_DUPLICATE")
    def test_late_other_url(self):
        self.held("REPLACE",lambda a:a[0][3]["args"]["data"].update(documentLoaderURL=other),"LATE_OTHER_URL")
    def test_absent_url_field(self):
        self.held("REPLACE",lambda a:a[0][3]["args"]["data"].pop("documentLoaderURL"),"LATE_URL_MISSING")
    def test_missing_marker(self):
        self.held("PUSH",lambda a:a[0].pop(1),"LAB_MARKER")
    def test_loader_changed(self):
        self.held("PUSH",lambda a:a[4].update(loader="second"),"DOCUMENT_REPLACED")
    def test_wrong_frame(self):
        self.held("PUSH",lambda a:a[4].update(frame="other"),"FRAME_CHANGED")
    def test_duplicate_doc(self):
        self.held("PUSH",lambda a:a[1].append(a[1][3]),"DOCUMENT_MULTIPLICITY")
    def test_redirect(self):
        self.held("PUSH",lambda a:a[1][1][1].update(redirectResponse={}),"DOCUMENT_RESPONSE")
    def test_history_wrong_url(self):
        self.held("PUSH",lambda a:a[1][-1][1].update(url=other),"HISTORY_FIELDS")
    def test_history_before_response(self):
        def move(a): a[1].insert(1,a[1].pop())
        self.held("PUSH",move,"DOCUMENT_ORDER")
    def test_id_reused(self):
        self.held("PUSH",lambda a:a[0][3]["args"]["data"].update(navigationId="target"),"LATE_ID")
    def test_foreign_prefix(self):
        self.held("PUSH",lambda a:a[0].insert(0,nav("initial",other,1)),"INITIAL_PREFIX")
    def test_closed_initial_blank(self):
        a=sample("PUSH");a[0].insert(0,nav("initial","about:blank",1));self.assertEqual(trace_timeline(*a)["historyEvents"],1)
    def test_too_many_attempts(self):
        self.held("CONTROL",lambda a:a[1].append(a[1][0]),"ATTEMPT_BINDING")

if __name__=="__main__": unittest.main(verbosity=2)
