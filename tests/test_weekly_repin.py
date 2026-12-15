"""tools/ci/weekly-repin.py: the weekly re-pin of the Erasmus-CTM components."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / 'tools/ci/weekly-repin.py'
spec = importlib.util.spec_from_file_location('weekly_repin', SCRIPT)
repin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repin)

A, B, C, D = 'a' * 40, 'b' * 40, 'c' * 40, 'd' * 40


def config(**commits):
    names = {'ctm-libs': 'Erasmus-CTM/ctm-libs', 'math-exercise': 'Erasmus-CTM/math-exercise',
             'pyodide-interaktiv': 'Erasmus-CTM/pyodide-interaktiv', 'jsxgraph': 'jsxgraph/jsxgraph-quarto',
             'ctm-assessment': 'Erasmus-CTM/ctm-assessment'}
    repositories = {name: {'repository': repository, 'branch': 'main'} for name, repository in names.items()}
    for name, commit in commits.items():
        repositories[name.replace('_', '-')]['commit'] = commit
    return {'quarto': '1.8.27', 'repositories': repositories}


class WeeklyRepin(unittest.TestCase):
    def run_main(self, before, after, with_body=True, base=None):
        """Run main() on a repos.json that `update` rewrites to `after`; returns (code, selected names, output, body, github output)."""
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            repos, body, github = temp / 'repos.json', temp / 'body.md', temp / 'out'
            repos.write_text(json.dumps(before))
            asked = []
            extra = []
            if base is not None:
                (temp / 'base.json').write_text(json.dumps(base))
                extra = ['--base', str(temp / 'base.json')]

            def update(names):
                asked.append(list(names))
                repos.write_text(json.dumps(after))
            out = io.StringIO()
            with mock.patch.dict(os.environ, {'GITHUB_OUTPUT': str(github)}), contextlib.redirect_stdout(out):
                code = repin.main(['--repos', str(repos)] + extra + (['--body', str(body)] if with_body else []), update=update)
            return (code, asked, out.getvalue(), body.read_text() if body.exists() else None,
                    github.read_text() if github.exists() else '')

    def test_only_pinned_erasmus_ctm_components_are_re_pinned(self):
        # The JSXGraph pin (another owner) and ctm-assessment itself stay out of --only.
        before = config(ctm_libs=A, math_exercise=A, pyodide_interaktiv=A, jsxgraph=A)
        self.assertEqual(repin.components(before), ['ctm-libs', 'math-exercise', 'pyodide-interaktiv'])
        _, asked, *_ = self.run_main(before, before)
        self.assertEqual(asked, [['ctm-libs', 'math-exercise', 'pyodide-interaktiv']])

    def test_nothing_moved_writes_no_body_and_reports_moved_false(self):
        before = config(ctm_libs=A, math_exercise=B)
        code, _, out, body, github = self.run_main(before, before)
        self.assertEqual((code, body, github), (0, None, 'moved=false\nchanged=false\n'))
        self.assertIn('moved=false', out)

    def test_a_moved_pin_is_listed_with_both_commits_and_a_compare_link(self):
        before, after = config(ctm_libs=A, math_exercise=B), config(ctm_libs=A, math_exercise=C)
        code, _, _, body, github = self.run_main(before, after)
        self.assertEqual((code, github), (0, 'moved=true\nchanged=true\n'))
        self.assertIn('| math-exercise | `' + B[:12] + '` | `' + C[:12] + '` |', body)
        self.assertIn(f'https://github.com/Erasmus-CTM/math-exercise/compare/{B}...{C}', body)
        self.assertNotIn('| ctm-libs |', body)
        self.assertIn('not merged automatically', body)

    def test_the_body_says_the_p13_lock_must_be_regenerated_when_ctm_libs_or_pyodide_interaktiv_moved(self):
        for moved_name in ('ctm_libs', 'pyodide_interaktiv'):
            before = config(ctm_libs=A, math_exercise=A, pyodide_interaktiv=A)
            after = config(ctm_libs=A, math_exercise=A, pyodide_interaktiv=A)
            after['repositories'][moved_name.replace('_', '-')]['commit'] = D
            body = self.run_main(before, after)[3]
            self.assertIn('The P13 lock must be regenerated', body, moved_name)
            self.assertIn('p13-lock-review.yml', body)
            self.assertIn('integration/p13-complete-assets.json', body)
            self.assertIn(moved_name.replace('_', '-') + ' moved', body)

    def test_the_body_has_no_p13_note_when_neither_lock_component_moved(self):
        before, after = config(ctm_libs=A, math_exercise=A, pyodide_interaktiv=A), config(ctm_libs=A, math_exercise=B, pyodide_interaktiv=A)
        self.assertNotIn('P13', self.run_main(before, after)[3])

    def test_the_body_says_that_checks_do_not_start_by_themselves(self):
        before, after = config(ctm_libs=A, math_exercise=A), config(ctm_libs=A, math_exercise=B)
        self.assertIn('close and reopen', self.run_main(before, after)[3])

    def test_a_new_pin_has_no_compare_link(self):
        before, after = config(ctm_libs=A), config(ctm_libs=A, math_exercise=B)
        body = self.run_main(before, after)[3]
        self.assertIn('| math-exercise | `none` | `' + B[:12] + '` | new pin |', body)

    def test_with_a_base_the_body_lists_every_pin_that_differs_from_main_not_only_this_runs_move(self):
        # The branch already holds an earlier re-pin of math-exercise (B); this run moves only ctm-libs (A -> C).
        base = config(ctm_libs=A, math_exercise=A)
        before, after = config(ctm_libs=A, math_exercise=B), config(ctm_libs=C, math_exercise=B)
        code, _, _, body, github = self.run_main(before, after, base=base)
        self.assertEqual(github, 'moved=true\nchanged=true\n')
        self.assertIn(f'compare/{A}...{B}', body)
        self.assertIn(f'compare/{A}...{C}', body)

    def test_a_branch_that_already_holds_the_heads_has_moved_true_and_changed_false(self):
        # Nothing new to commit, but the branch still differs from main: the pull request must exist and be current.
        base = config(ctm_libs=A, math_exercise=A)
        after = config(ctm_libs=A, math_exercise=B)
        code, _, _, body, github = self.run_main(after, after, base=base)
        self.assertEqual(github, 'moved=true\nchanged=false\n')
        self.assertIn(f'compare/{A}...{B}', body)

    def test_a_branch_that_equals_main_has_nothing_to_open(self):
        same = config(ctm_libs=A)
        self.assertEqual(self.run_main(same, same, base=same)[4], 'moved=false\nchanged=false\n')

    def test_the_body_names_the_dispatched_workflows_and_keeps_the_reopen_fallback(self):
        body = self.run_main(config(ctm_libs=A), config(ctm_libs=B))[3]
        for name in repin.DISPATCHED:
            self.assertIn(name, body)
        self.assertIn('examples-pages.yml', body)
        self.assertIn('close and reopen', body)


if __name__ == '__main__':
    unittest.main()
