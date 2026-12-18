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

    def test_existing_variant_keeps_its_number_in_a_shorter_review(self):
        answer = response(proposal(number=8, state="changed"))
        page = course.preview(course.pending([("required", answer)]))
        self.assertIn(b"### Variant 8 (changed)", page)
        self.assertIn(b"### Proposal 1 (new)", course.preview(self.groups))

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

    def test_math_review_shows_current_rules_and_changes_in_both_directions(self):
        default = {"mode": "equivalent", "vars": "x"}
        strict = {**default, "decimals": "exact", "check-domain": True}

        def preview(current, previous):
            report = response(proposal(state="changed", grading=current, number=8,
                                       studentView="Give an equivalent expression.", stack={}))
            report["manifest"]["decisions"] = [{"n": 8, "snapshot": {"grading": previous}}]
            return course.preview(course.pending([("required", report)])).decode()

        exact = {"mode": "exact", "partial-credit": True}
        changed = preview({**exact, "form-credit": 0.9}, {**exact, "form-credit": 0.1})
        current, previous = changed.split("**Previous grading rules**")
        self.assertIn("form-credit = 0.9", current)
        self.assertIn("form-credit = 0.1", previous)
        self.assertNotIn("form-credit", course.math_rules({"mode": "exact", "partial-credit": False}))

        before, after = preview(default, strict), preview(strict, default)
        for text in ("Domain check on", "Decimals must match exactly"):
            self.assertIn(text, after.split("**Previous grading rules**")[0])
            self.assertIn(text, before.split("**Previous grading rules**")[1])
        for text in ("Domain check off (default)", "Close decimal values accepted (default)"):
            self.assertIn(text, after.split("**Previous grading rules**")[1])
            self.assertIn(text, before.split("**Previous grading rules**")[0])
        self.assertNotIn("Previous grading rules", preview(default, default))
        self.assertNotIn("Previous grading rules", preview(strict, strict))

    def test_math_review_keeps_internal_data_and_irrelevant_rules_out(self):
        self.assertFalse(course.math_rules({"component": "ctm-stack", "mode": "equivalent"}))
        rules = course.math_rules({"mode": "numeric", "decplaces": "2", "sigfigs": "4",
                                   "partial-credit": False, "checker": "internal digest"})
        self.assertIn("decplaces = 2", rules)
        self.assertNotIn("sigfigs", rules)
        self.assertIn("Partial credit off (default)", rules)
        self.assertNotIn("Domain", rules)
        self.assertNotIn("decimal values", rules)
        self.assertNotIn("internal digest", rules)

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
