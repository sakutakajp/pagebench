import copy
from pathlib import Path
import unittest
from test_timeline import sample
from verdict import EXPECTED,ONE,TWO,observation
EMPTY={"currentIndex":0,"entries":[{"id":1,"url":"about:blank"}]}

def scenario(case):
    events,log,initial,first,last,_=sample(case)
    # No synthetic performance markers are supplied to the classifier.
    events=[e for e in events if e["name"]=="navigationStart"]
    n=2 if case=="PUSH" else 1
    end={"currentIndex":n-1,"entries":[{"id":i+2,"url":last["url"]} for i in range(n)]}
    return [events,log,initial,first,last,EMPTY,end]
class Verdict(unittest.TestCase):
    def test_five_predeclared_outcomes(self):
        for role,expected in EXPECTED.items():
            with self.subTest(role=role):
                self.assertEqual(observation(*scenario(role))["classification"],expected)
    def test_rejections(self):
        changes=[lambda a:a[0].append(copy.deepcopy(a[0][0])),
                 lambda a:a[0].pop(0),
                 lambda a:a[1][2][1].update(loaderId="other"),
                 lambda a:a[1].append(a[1][3]),
                 lambda a:a[1].pop(4),
                 lambda a:a[6]["entries"][0].update(url=TWO),
                 lambda a:a[0][1]["args"]["data"].pop("documentLoaderURL"),
                 lambda a:a[0][1]["args"]["data"].update(documentLoaderURL=TWO),
                 lambda a:a[6]["entries"][1].update(id=2)]
        for change in changes:
            a=scenario("PUSH");change(a)
            self.assertTrue(observation(*a)["classification"].startswith("HOLD_"))
    def test_blank_entry_provenance(self):
        a=scenario("REPLACE");a[6]["entries"].insert(0,EMPTY["entries"][0].copy());a[6]["currentIndex"]=1
        self.assertEqual(observation(*a)["classification"],"SAME_REPLACE")
        a[6]["entries"][0]["id"]=45
        self.assertEqual(observation(*a)["classification"],"HOLD_HISTORY_PREFIX")
    def test_no_marker_or_case_input(self):
        a=scenario("REPLACE");r=observation(*a)
        self.assertNotIn("https:",str(r))
        a[6]["entries"].append(dict(id=90,url=ONE));a[6]["currentIndex"]=1
        self.assertEqual(observation(*a)["classification"],"SAME_PUSH")
if __name__=="__main__":unittest.main(verbosity=2)
