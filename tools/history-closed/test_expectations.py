import unittest
from acceptance import accepted, MULTIPLE
from test_verdict import scenario
from verdict import committed_pair, observation


def result(role, change=None):
    events,log,initial,first,last,base,end=scenario(role)
    if role=="RELOAD":
        log[5][1]["navigationType"]="reload"
    if change:
        change(log,first,last)
    rows=observation(events,log,initial,first,last,base,end)
    # The checker exit and unit cleanup are separate inputs to admission.
    return dict(rows,committedPair=committed_pair(log,initial,first,last),singleDocument=role not in MULTIPLE,
                secondDocumentRejected=role in MULTIPLE,retirement=dict(unitExit="CLEAN",unitCollected=True,rootRemoved=True))


class Expectations(unittest.TestCase):
    def test_reload_subtype_unresolved_and_verified_rejection(self):
        row=result("RELOAD")
        self.assertEqual(row["classification"],"HOLD_ATTEMPT_BINDING")
        self.assertTrue(accepted("RELOAD",row))
    def test_other_url(self):
        self.assertTrue(accepted("OTHER_URL", result("OTHER_URL")))
    def test_distinct_controls(self):
        for role in ("CONTROL","REPLACE","PUSH"):
            self.assertTrue(accepted(role,result(role)))
            self.assertFalse(accepted(role,dict(result(role),singleDocument=False)))
    def test_no_swapped_negative(self):
        self.assertFalse(accepted("OTHER_URL",result("RELOAD")))
        self.assertFalse(accepted("RELOAD",result("OTHER_URL")))
    def test_missing_or_conflicting_facts(self):
        for role in MULTIPLE:
            for field,bad in (("singleDocument",True),("secondDocumentRejected",False),("committedPair",None)):
                self.assertFalse(accepted(role,dict(result(role),**{field:bad})))
            for key,value in (("sameLoader",True),("docResponses",1),("frameCommits",1),("sameDocument",1),("sameFrame",False)):
                row=result(role);row["evidence"][key]=value
                self.assertFalse(accepted(role,row))
            for k,v in (("unitExit","FAILURE"),("rootRemoved",False),("unitCollected",False)):
                row=result(role);row["retirement"][k]=v
                self.assertFalse(accepted(role,row))
    def test_bound_documents_must_actually_finish(self):
        for role in MULTIPLE:
            for mutate in (lambda l,a,b:l.pop(),lambda l,a,b:l.pop(8),
                lambda l,a,b:l[7][1].update(requestId="r"),lambda l,a,b:l[7][1]["response"].update(status=404),
                lambda l,a,b:l[8][1]["frame"].update(loaderId="target"),
                lambda l,a,b:l[8][1]["frame"].update(parentId="other"),
                lambda l,a,b:l[6][1].update(redirectResponse={}),
                lambda l,a,b:l.append(l[8]),lambda l,a,b:l.insert(6,l.pop(9)),
                lambda l,a,b:b.update(loader=a["loader"])):
                _,log,initial,first,last,_,_=scenario(role)
                mutate(log,first,last)
                self.assertIsNone(committed_pair(log,initial,first,last))
