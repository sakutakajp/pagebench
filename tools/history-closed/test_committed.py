"""Run from the restored worker root, just like the hosted entry."""
import json
import subprocess
import sys
from pathlib import Path
import unittest

from test_verdict import scenario
from test_timeline import nav
from verdict import EXPECTED, observation

WORKER=Path.cwd()
sys.path.insert(0,str(WORKER/"tools/loading-lifetime"))
from navigation_evidence import project_documents


class Committed(unittest.TestCase):
    def classify(self,case,change=None):
        args=scenario(case)
        if change:change(args)
        events,log,initial,first,last,base,end=args
        local=observation(*args)["classification"]
        data=dict(events=events,log=project_documents(log),frame=first["frame"],loader=first["loader"],
                  initialLoader=initial["loader"],url=first["url"])
        proc=subprocess.run(["node",str(WORKER/"tools/sitemap-series/independent/closed-navigation.mjs")],
                            input=json.dumps(data),text=True,capture_output=True,timeout=10,check=False)
        return local,proc.returncode,proc.stdout

    def test_no_action_prefix(self):
        self.assertEqual(self.classify("CONTROL",lambda a:a[0].insert(0,nav("noise","",1))),
                         ("UNCHANGED",0,"BOUND_SINGLE_DOCUMENT_CDP"))

    def test_push_prefix(self):
        self.assertEqual(self.classify("PUSH",lambda a:a[0][1].update(ts=1)),
                         ("SAME_PUSH",0,"BOUND_SINGLE_DOCUMENT_CDP"))

    def test_replace_suffix(self):
        self.assertEqual(self.classify("REPLACE"),("SAME_REPLACE",0,"BOUND_SINGLE_DOCUMENT_CDP"))

    def test_same_url_new_document(self):
        self.assertEqual(self.classify("RELOAD"),("NEW_SAME_URL",1,"NAV_EXTRA_DOCUMENT"))

    def test_other_url_new_document(self):
        self.assertEqual(self.classify("OTHER_URL"),("NEW_OTHER_URL",1,"NAV_EXTRA_DOCUMENT"))

    def test_merged_negatives_need_two_complete_documents(self):
        label,rc,code=self.classify("OTHER_URL",lambda a:a[1].pop())
        self.assertTrue(label.startswith("HOLD_"));self.assertEqual((rc,code),(1,"NAV_EXTRA_DOCUMENT"))

    def test_no_unknown_frame_marker(self):
        def change(args):
            args[0][1]["args"]["data"].pop("isLoadingMainFrame")
        self.assertEqual(self.classify("PUSH",change),("HOLD_EMPTY_FRAME_OR_TIME",1,"NAV_CDP_UNCONFIRMED"))

    def test_metadata_projection(self):
        _,log,*rest=scenario("CONTROL")
        log[1][1]["request"].update(headers={"x-test":"synthetic-private"},postData="synthetic-private")
        log[2][1]["response"].update(headers={"x-test":"synthetic-private"})
        self.assertNotIn("synthetic-private",json.dumps(project_documents(log)))
