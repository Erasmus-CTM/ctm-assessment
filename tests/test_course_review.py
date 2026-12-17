"""Course review behaviour with the installed component interfaces stubbed."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "templates/variant-pages/course_review.py"
spec = importlib.util.spec_from_file_location("course_review", SOURCE)
course = importlib.util.module_from_spec(spec)
spec.loader.exec_module(course)


def proposal(**changes):
    return dict({"id": "one", "hash": "abcd", "needsDecision": True, "state": "new",
                 "decision": None, "canApprove": True, "modelAnswer": [{"field": "x", "input": "2"}],
                 "stack": {"questionHtml": "<p>One plus one? <input></p>"}}, **changes)


def response(*items):
    return {"question": "sum", "baseHash": None, "proposals": list(items),
            "records": [{"id": "one", "data": {"teacherInputs": {"x": "2"}}}], "manifest": {}}


class CourseReview(unittest.TestCase):
    def setUp(self):
        self.agent = Mock()
        self.agent.export_proposals.side_effect = lambda answer: answer
        self.history = Mock()
        self.history.load.return_value = {}, None
        self.review = Mock()
        fake = SimpleNamespace(agent=self.agent, history=self.history, review=self.review)
        for context in (patch.dict(sys.modules, ctm_variants=fake), patch.dict(os.environ, CTM_VARIANTS="")):
            context.start()
            self.addCleanup(context.stop)
        self.report = response(proposal())
        self.groups = course.pending([("required", self.report)])

    def test_one_way(self):
        self.assertFalse(course.pending([]))
        self.assertFalse(course.pending([("optional", self.report)]))
        self.assertFalse(course.pending([("required", response(proposal(needsDecision=False)))]))
        self.assertFalse(course.pending([("required", response(proposal(decision={"status": "rejected"})))]))
        self.assertEqual(course.preview({}), b"")

    def test_agent_approval_still_needs_a_person_at_required(self):
        answer = response(proposal(needsDecision=False, decision={"by": "agent", "status": "approved"}))
        self.assertFalse(course.pending([("agent", answer)]))
        self.assertTrue(course.pending([("required", answer)]))

    def test_shared_include_and_conflict(self):
        pair = [("required", self.report)] * 2
        md = course.preview(course.pending(pair))
        self.assertEqual(md.count(b"One plus one? [answer]"), 1)
        self.assertIn(b"x = 2", md)
        self.assertNotIn(b"<input>", md)
        with self.assertRaises(ValueError):
            course.pending(pair + [("required", response(proposal(hash="different")))])

    def test_form_sensitive_model_answer_and_board(self):
        value = response(proposal(modelAnswer=[{"field": "x", "input": "35/2"}],
                                  stack={"questionHtml": "<script>board data</script>Give two places"}))
        inputs = value["records"][0]["data"]["teacherInputs"]
        inputs["x"] = "17.50"
        first = course.preview(course.pending([("required", value)]))
        self.assertIn(b"x = 17.50", first)
        self.assertNotIn(b"35/2", first)
        self.assertNotIn(b"board data", first)
        inputs["x"] = "17.5"
        self.assertNotEqual(first, course.preview(course.pending([("required", value)])))

    def test_failed_checks_block_the_batch(self):
        with self.assertRaises(ValueError):
            course.pending([("required", response(proposal(canApprove=False)))])

    def test_stale_review_and_stale_history_stop_before_writing(self):
        md = course.preview(self.groups)
        with self.assertRaises(ValueError):
            course.record(self.groups, md + b"extra", "teacher", None)
        self.history.load.return_value = {}, "new"
        with self.assertRaises(ValueError):
            course.record(self.groups, md, "teacher", None)
        self.history.write.assert_not_called()

    @patch.object(course.subprocess, "run")
    def test_person_guard_and_normal_render(self, run):
        course.record(self.groups, course.preview(self.groups), "teacher", None)
        self.agent.refuse_person_request.assert_called_once()
        self.history.write.assert_called_once()
        self.assertEqual(self.review.apply_decisions.call_args.args[2][0]["by"], "teacher")
        run.assert_called_once_with(["quarto", "render"], check=True)

    def test_optional_override_does_no_preview_work(self):
        with tempfile.TemporaryDirectory() as output, patch.object(course, "collect") as collect, \
                patch.dict(os.environ, CTM_VARIANTS="optional"), patch.object(sys, "argv", ["review", "scan", output]), \
                patch.object(sys, "path", list(sys.path)):
            course.main()
            collect.assert_not_called()
            self.assertFalse(list(Path(output).iterdir()))
