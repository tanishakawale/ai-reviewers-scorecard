import unittest
from backend.scorecard.benchmarking.pilot import mutate, classify

class PilotUnitTests(unittest.TestCase):
    def test_mutations_do_not_change_baseline(self):
        path="benchmark/ticket_app/money.py"
        files={path:"old\n"}
        variant,patch=mutate(files,{"id":"SC-0","file":path,"old":"old","new":"new"})
        self.assertEqual(files[path],"old\n")
        self.assertEqual(variant[path],"new\n")
        self.assertIn("+new",patch)

    def test_non_app_file_is_rejected(self):
        with self.assertRaises(ValueError):
            mutate({"tests/private.py":"old"},{"file":"tests/private.py","old":"old","new":"new","id":"SC-0"})

    def test_ambiguous_anchor_rejected(self):
        path="benchmark/ticket_app/money.py"
        with self.assertRaises(ValueError):
            mutate({path:"old old"},{"file":path,"old":"old","new":"new","id":"SC-0"})

    def test_classification_does_not_accept_crash_or_skip(self):
        self.assertEqual(classify({"ran":1,"errors":1,"skips":0,"failures":0}),"invalid")
        self.assertEqual(classify({"ran":1,"errors":0,"skips":1,"failures":0}),"invalid")
        self.assertEqual(classify({"ran":1,"errors":0,"skips":0,"failures":0}),"pass")
        self.assertEqual(classify({"ran":1,"errors":0,"skips":0,"failures":1,"failure_text":["AssertionError: 200 != 404"]}),"assertion_failure")
