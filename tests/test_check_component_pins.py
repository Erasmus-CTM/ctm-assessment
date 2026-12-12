"""tools/ci/check-component-pins.py: component CI pins compared with repos.json."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / 'tools/ci/check-component-pins.py'
spec = importlib.util.spec_from_file_location('check_component_pins', SCRIPT)
pins = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pins)

LIBS, OLD_LIBS, CHECKERS, UMBRELLA = '1' * 40, '2' * 40, '3' * 40, '4' * 40
PACKAGED = {'ctm-libs': {'repository': 'Erasmus-CTM/ctm-libs', 'commit': LIBS},
            'ctm-checkers': {'repository': 'Erasmus-CTM/ctm-checkers', 'commit': CHECKERS},
            'ctm-assessment': {'repository': 'Erasmus-CTM/ctm-assessment', 'branch': 'main'}}


def pin(commit, repository='Erasmus-CTM/x'):
    return {'repository': repository, 'commit': commit}


class ComponentPins(unittest.TestCase):
    def test_equal_pins_and_umbrella_tooling_pins_are_not_reported(self):
        files = {'.github/pins.json': json.dumps({'comment': 'CI', 'ctm-libs': pin(LIBS), 'ctm-checkers': pin(CHECKERS),
                                                  'ctm-assessment': pin(UMBRELLA)})}
        self.assertEqual(pins.differences(PACKAGED, 'math-exercise', files), [])

    def test_a_differing_dependency_is_reported_with_file_and_both_commits(self):
        files = {'tests/pins.json': json.dumps({'ctm-checkers': pin(OLD_LIBS)})}
        self.assertEqual(pins.differences(PACKAGED, 'ctm-libs', files),
                         [('ctm-libs', 'tests/pins.json', 'ctm-checkers', OLD_LIBS, CHECKERS)])

    def test_the_shipped_library_record_counts_as_a_ctm_libs_pin(self):
        files = {'.github/ctm-libs-source.json': json.dumps(pin(OLD_LIBS, 'Erasmus-CTM/ctm-libs'))}
        self.assertEqual(pins.differences(PACKAGED, 'pyodide-interaktiv', files),
                         [('pyodide-interaktiv', '.github/ctm-libs-source.json', 'ctm-libs', OLD_LIBS, LIBS)])

    def test_dependencies_outside_the_package_are_not_compared(self):
        files = {'tools/pins.json': '{}', '.github/pins.json': json.dumps({'stack-sympy': pin(OLD_LIBS)})}
        self.assertEqual(pins.differences(PACKAGED, 'ctm-checkers', files), [])


HEAD_PACKAGE = {
    'ctm-stack': {'repository': 'Erasmus-CTM/ctm-stack', 'branch': 'main', 'commit': 'a' * 40},
    'pyodide-interaktiv': {'repository': 'Erasmus-CTM/pyodide-interaktiv', 'branch': 'feature/shared-feedback-integration', 'commit': 'b' * 40},
    'jsxgraph': {'repository': 'jsxgraph/jsxgraph-quarto', 'branch': 'main', 'commit': 'c' * 40},
    'ctm-assessment': {'repository': 'Erasmus-CTM/ctm-assessment', 'branch': 'main'},
}


class BranchHeads(unittest.TestCase):
    """A shipped component must be the head of its branch: the release rule for the published package."""

    def heads(self, table):
        return lambda repository, branch: table.get((repository, branch))

    def test_pins_that_are_their_branch_heads_are_not_reported(self):
        table = {('Erasmus-CTM/ctm-stack', 'main'): 'a' * 40,
                 ('Erasmus-CTM/pyodide-interaktiv', 'feature/shared-feedback-integration'): 'b' * 40}
        self.assertEqual(pins.behind_heads(HEAD_PACKAGE, self.heads(table)), ([], []))

    def test_a_pin_behind_its_branch_head_is_reported_with_both_commits(self):
        table = {('Erasmus-CTM/ctm-stack', 'main'): 'd' * 40,
                 ('Erasmus-CTM/pyodide-interaktiv', 'feature/shared-feedback-integration'): 'b' * 40}
        self.assertEqual(pins.behind_heads(HEAD_PACKAGE, self.heads(table)), ([('ctm-stack', 'main', 'a' * 40, 'd' * 40)], []))

    def test_the_documented_branch_of_a_component_is_the_one_compared(self):
        table = {('Erasmus-CTM/ctm-stack', 'main'): 'a' * 40, ('Erasmus-CTM/pyodide-interaktiv', 'main'): 'b' * 40}
        self.assertEqual(pins.behind_heads(HEAD_PACKAGE, self.heads(table)),
                         ([('pyodide-interaktiv', 'feature/shared-feedback-integration', 'b' * 40, None)], []))

    def test_an_unreadable_head_is_not_verified(self):
        self.assertEqual(pins.behind_heads(HEAD_PACKAGE, lambda repository, branch: None),
                         ([('ctm-stack', 'main', 'a' * 40, None),
                           ('pyodide-interaktiv', 'feature/shared-feedback-integration', 'b' * 40, None)], []))

    def test_other_owners_and_the_umbrella_are_not_compared(self):
        asked = []

        def head(repository, branch):
            asked.append(repository)
            return {'Erasmus-CTM/ctm-stack': 'a' * 40, 'Erasmus-CTM/pyodide-interaktiv': 'b' * 40}[repository]
        self.assertEqual(pins.behind_heads(HEAD_PACKAGE, head), ([], []))
        self.assertEqual(sorted(asked), ['Erasmus-CTM/ctm-stack', 'Erasmus-CTM/pyodide-interaktiv'])

    def ls_remote(self, stdout='', code=0, error=None):
        shown = mock.Mock(stdout=stdout, returncode=code)
        with mock.patch.object(pins.subprocess, 'run', side_effect=error, return_value=shown) as run:
            result = pins.branch_head('Erasmus-CTM/ctm-stack', 'main')
        return result, run

    def test_the_head_is_read_from_the_exact_branch_ref(self):
        result, run = self.ls_remote('f' * 40 + '\trefs/heads/main\n')
        self.assertEqual(result, 'f' * 40)
        self.assertEqual(run.call_args[0][0][-2:], ['https://github.com/Erasmus-CTM/ctm-stack.git', 'refs/heads/main'])

    def test_a_failed_listing_another_ref_or_no_answer_is_no_head(self):
        self.assertIsNone(self.ls_remote('f' * 40 + '\trefs/heads/main\n', code=128)[0])
        self.assertIsNone(self.ls_remote('f' * 40 + '\trefs/heads/maintenance\n')[0])
        self.assertIsNone(self.ls_remote('')[0])
        self.assertIsNone(self.ls_remote(error=pins.subprocess.TimeoutExpired('git', 120))[0])
        self.assertIsNone(self.ls_remote(error=OSError('no git'))[0])

    def lagging(self, reason):
        package = json.loads(json.dumps(HEAD_PACKAGE))
        package['ctm-stack']['lags-head'] = reason
        return package

    def test_a_recorded_reason_makes_a_pin_behind_its_head_a_notice_not_a_failure(self):
        table = {('Erasmus-CTM/ctm-stack', 'main'): 'd' * 40,
                 ('Erasmus-CTM/pyodide-interaktiv', 'feature/shared-feedback-integration'): 'b' * 40}
        self.assertEqual(pins.behind_heads(self.lagging('the P13 lock names it'), self.heads(table)),
                         ([], [('ctm-stack', 'a' * 40, 'd' * 40, 'the P13 lock names it')]))

    def test_an_empty_or_unreadable_reason_does_not_excuse_a_pin(self):
        table = {('Erasmus-CTM/ctm-stack', 'main'): 'd' * 40,
                 ('Erasmus-CTM/pyodide-interaktiv', 'feature/shared-feedback-integration'): 'b' * 40}
        for reason in ('', '   ', None, True, ['x']):
            self.assertEqual(pins.behind_heads(self.lagging(reason), self.heads(table))[0],
                             [('ctm-stack', 'main', 'a' * 40, 'd' * 40)], repr(reason))

    def test_a_reason_does_not_excuse_a_head_that_could_not_be_read(self):
        behind, allowed = pins.behind_heads(self.lagging('the P13 lock names it'), lambda repository, branch: None)
        self.assertEqual(allowed, [])
        self.assertEqual(sorted(item[0] for item in behind), ['ctm-stack', 'pyodide-interaktiv'])

    def test_main_reports_a_recorded_lag_and_exits_0_with_require_heads(self):
        table = {('Erasmus-CTM/ctm-stack', 'main'): 'd' * 40,
                 ('Erasmus-CTM/pyodide-interaktiv', 'feature/shared-feedback-integration'): 'b' * 40}
        with tempfile.TemporaryDirectory() as temp:
            repos = Path(temp) / 'repos.json'
            repos.write_text(json.dumps({'repositories': self.lagging('the P13 lock names it')}))
            out = io.StringIO()
            with mock.patch.object(pins, 'read_files', return_value={}), \
                    mock.patch.object(pins, 'branch_head', side_effect=self.heads(table)), \
                    contextlib.redirect_stdout(out):
                code = pins.main(['--repos', str(repos), '--require-heads'])
        self.assertEqual(code, 0)
        self.assertIn('::warning title=Shipped component is behind its branch head (recorded in repos.json)', out.getvalue())
        self.assertIn('the P13 lock names it', out.getvalue())

    def run_main(self, flags, table):
        with tempfile.TemporaryDirectory() as temp:
            repos = Path(temp) / 'repos.json'
            repos.write_text(json.dumps({'repositories': HEAD_PACKAGE}))
            out = io.StringIO()
            with mock.patch.object(pins, 'read_files', return_value={}), \
                    mock.patch.object(pins, 'branch_head', side_effect=self.heads(table)), \
                    contextlib.redirect_stdout(out):
                code = pins.main(['--repos', str(repos), *flags])
        return code, out.getvalue()

    def test_require_heads_exits_1_for_a_pin_behind_its_head_and_names_it(self):
        table = {('Erasmus-CTM/ctm-stack', 'main'): 'd' * 40,
                 ('Erasmus-CTM/pyodide-interaktiv', 'feature/shared-feedback-integration'): 'b' * 40}
        code, out = self.run_main(['--require-heads'], table)
        self.assertEqual(code, 1)
        self.assertIn('ctm-stack pins ' + 'a' * 12, out)
        self.assertIn('::error', out)

    def test_require_heads_exits_1_when_a_head_cannot_be_read(self):
        self.assertEqual(self.run_main(['--require-heads'], {})[0], 1)

    def test_require_heads_passes_when_every_pin_is_its_head(self):
        table = {('Erasmus-CTM/ctm-stack', 'main'): 'a' * 40,
                 ('Erasmus-CTM/pyodide-interaktiv', 'feature/shared-feedback-integration'): 'b' * 40}
        code, out = self.run_main(['--require-heads'], table)
        self.assertEqual(code, 0)
        self.assertIn('Every Erasmus-CTM component pin is the head of its branch.', out)

    def test_heads_alone_only_warns_and_without_the_flag_nothing_is_asked(self):
        table = {('Erasmus-CTM/ctm-stack', 'main'): 'd' * 40}
        code, out = self.run_main(['--heads'], table)
        self.assertEqual(code, 0)
        self.assertIn('::warning title=Shipped component is not the head', out)
        with mock.patch.object(pins, 'branch_head', side_effect=AssertionError('no head is read without --heads')):
            with tempfile.TemporaryDirectory() as temp, mock.patch.object(pins, 'read_files', return_value={}), \
                    contextlib.redirect_stdout(io.StringIO()):
                repos = Path(temp) / 'repos.json'
                repos.write_text(json.dumps({'repositories': HEAD_PACKAGE}))
                self.assertEqual(pins.main(['--repos', str(repos)]), 0)

    def test_the_package_of_this_repository_names_a_branch_for_every_pinned_owner_component(self):
        repos = json.loads((Path(__file__).resolve().parents[1] / 'integration/feedback/repos.json').read_text())['repositories']
        for name, entry in repos.items():
            if entry.get('commit') and entry['repository'].startswith(pins.OWNER):
                self.assertTrue(entry.get('branch'), name)


if __name__ == '__main__':
    unittest.main()
