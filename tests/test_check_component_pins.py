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

    def test_a_component_that_follows_main_is_not_reported(self):
        # Components test against the current main of their dependencies: no commit, nothing to compare.
        for named in ('main', 'refs/heads/main', 'v1.2.0', 'feature/x', '', None, 'abc123'):
            files = {'.github/pins.json': json.dumps({'ctm-libs': pin(named), 'ctm-checkers': {'repository': 'Erasmus-CTM/ctm-checkers', 'ref': 'main'}}),
                     '.github/ctm-libs-source.json': json.dumps(pin(named, 'Erasmus-CTM/ctm-libs'))}
            self.assertEqual(pins.differences(PACKAGED, 'math-exercise', files), [], repr(named))

    def test_a_component_without_a_pin_file_is_not_reported(self):
        self.assertEqual(pins.differences(PACKAGED, 'ctm-stack', {}), [])

    def test_a_component_that_still_pins_a_commit_is_still_compared(self):
        files = {'.github/pins.json': json.dumps({'ctm-libs': pin('main'), 'ctm-checkers': pin(OLD_LIBS)})}
        self.assertEqual(pins.differences(PACKAGED, 'math-exercise', files),
                         [('math-exercise', '.github/pins.json', 'ctm-checkers', OLD_LIBS, CHECKERS)])

    def test_main_exits_0_with_strict_when_components_follow_main(self):
        with tempfile.TemporaryDirectory() as temp:
            repos = Path(temp) / 'repos.json'
            repos.write_text(json.dumps({'repositories': PACKAGED}))
            out = io.StringIO()
            files = {'.github/pins.json': json.dumps({'ctm-libs': pin('main'), 'ctm-checkers': pin('main')})}
            with mock.patch.object(pins, 'read_files', return_value=files), contextlib.redirect_stdout(out):
                code = pins.main(['--repos', str(repos), '--strict'])
        self.assertEqual(code, 0)
        self.assertNotIn('::warning', out.getvalue())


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

    D, BRANCH_TABLE = 'd' * 40, {('Erasmus-CTM/ctm-stack', 'main'): 'd' * 40,
                                 ('Erasmus-CTM/pyodide-interaktiv', 'feature/shared-feedback-integration'): 'b' * 40}

    def lagging(self, reason, head='d' * 40):
        """A package whose ctm-stack carries a lags-head exception recorded for `head`."""
        package = json.loads(json.dumps(HEAD_PACKAGE))
        package['ctm-stack']['lags-head'] = {'head': head, 'reason': reason}
        return package

    def test_a_recorded_exception_makes_a_pin_behind_its_recorded_head_a_notice_not_a_failure(self):
        self.assertEqual(pins.behind_heads(self.lagging('the lock names it'), self.heads(self.BRANCH_TABLE)),
                         ([], [('ctm-stack', 'a' * 40, 'd' * 40, 'the lock names it')]))

    def test_a_new_commit_on_the_branch_fails_despite_the_exception(self):
        table = {**self.BRANCH_TABLE, ('Erasmus-CTM/ctm-stack', 'main'): 'e' * 40}
        behind, allowed = pins.behind_heads(self.lagging('the lock names it'), self.heads(table))
        self.assertEqual(allowed, [])
        self.assertEqual(len(behind), 1)
        self.assertEqual(behind[0][:4], ('ctm-stack', 'main', 'a' * 40, 'e' * 40))
        self.assertIn('recorded for the head ' + 'd' * 12, behind[0][4])
        self.assertIn('is now ' + 'e' * 12, behind[0][4])
        self.assertIn('recorded for the head', pins.head_line(*behind[0]))

    def test_an_exception_without_a_head_or_with_the_wrong_shape_excuses_nothing(self):
        for lag in ({'reason': 'x'}, {'head': 'd' * 40}, {'head': 'd' * 40, 'reason': ''},
                    {'head': 'd' * 40, 'reason': '   '}, {'head': 'd' * 40, 'reason': None},
                    {'head': 'd' * 40, 'reason': True}, {'head': None, 'reason': 'x'},
                    {'head': ['d' * 40], 'reason': 'x'}, {'head': 'd' * 12, 'reason': 'x'},
                    'a reason as plain text', '', None, True, ['x'], {}):
            package = json.loads(json.dumps(HEAD_PACKAGE))
            package['ctm-stack']['lags-head'] = lag
            behind, allowed = pins.behind_heads(package, self.heads(self.BRANCH_TABLE))
            self.assertEqual((allowed, [item[0] for item in behind]), ([], ['ctm-stack']), repr(lag))

    def test_a_reason_does_not_excuse_a_head_that_could_not_be_read(self):
        behind, allowed = pins.behind_heads(self.lagging('the lock names it'), lambda repository, branch: None)
        self.assertEqual(allowed, [])
        self.assertEqual(sorted(item[0] for item in behind), ['ctm-stack', 'pyodide-interaktiv'])

    def test_main_reports_a_recorded_lag_and_exits_0_with_require_heads(self):
        with tempfile.TemporaryDirectory() as temp:
            repos = Path(temp) / 'repos.json'
            repos.write_text(json.dumps({'repositories': self.lagging('the lock names it')}))
            out = io.StringIO()
            with mock.patch.object(pins, 'read_files', return_value={}), \
                    mock.patch.object(pins, 'branch_head', side_effect=self.heads(self.BRANCH_TABLE)), \
                    contextlib.redirect_stdout(out):
                code = pins.main(['--repos', str(repos), '--require-heads'])
        self.assertEqual(code, 0)
        self.assertIn('::warning title=Shipped component is behind its branch head (recorded in repos.json)', out.getvalue())
        self.assertIn('the lock names it', out.getvalue())

    def test_main_fails_once_the_branch_has_moved_past_the_recorded_head(self):
        table = {**self.BRANCH_TABLE, ('Erasmus-CTM/ctm-stack', 'main'): 'e' * 40}
        with tempfile.TemporaryDirectory() as temp:
            repos = Path(temp) / 'repos.json'
            repos.write_text(json.dumps({'repositories': self.lagging('the lock names it')}))
            out = io.StringIO()
            with mock.patch.object(pins, 'read_files', return_value={}), \
                    mock.patch.object(pins, 'branch_head', side_effect=self.heads(table)), \
                    contextlib.redirect_stdout(out):
                code = pins.main(['--repos', str(repos), '--require-heads'])
        self.assertEqual(code, 1)
        self.assertIn('::error', out.getvalue())
        self.assertIn('recorded for the head', out.getvalue())

    def test_the_owner_is_compared_without_regard_to_case(self):
        package = json.loads(json.dumps(HEAD_PACKAGE))
        package['ctm-stack']['repository'] = 'erasmus-ctm/ctm-stack'
        package['ctm-stack']['commit'] = '9' * 40
        asked = []

        def head(repository, branch):
            asked.append((repository, branch))
            return {'Erasmus-CTM/ctm-stack': 'a' * 40}.get(repository) or 'b' * 40
        behind, _ = pins.behind_heads(package, head)
        self.assertEqual([item[:4] for item in behind], [('ctm-stack', 'main', '9' * 40, 'a' * 40)])
        self.assertIn(('Erasmus-CTM/ctm-stack', 'main'), asked)

    def test_a_branch_swapped_in_the_checked_file_is_refused(self):
        for name, swapped in (('ctm-stack', 'some-branch'), ('ctm-stack', ''), ('ctm-stack', None),
                              ('pyodide-interaktiv', 'main'), ('pyodide-interaktiv', 'feature/other')):
            package = json.loads(json.dumps(HEAD_PACKAGE))
            package[name]['branch'] = swapped
            # The swapped branch would look current: every branch's head is the pinned commit.
            behind, allowed = pins.behind_heads(package, lambda repository, branch: package[repository.split('/')[1]]['commit'])
            self.assertEqual((allowed, [item[0] for item in behind]), ([], [name]), repr((name, swapped)))
            self.assertIn('is not verified', pins.head_line(*behind[0]))

    def test_a_branch_swap_and_a_lower_case_owner_together_still_fail_through_main(self):
        package = json.loads(json.dumps(HEAD_PACKAGE))
        package['ctm-stack'].update(branch='stale-branch', repository='erasmus-ctm/ctm-stack')
        with tempfile.TemporaryDirectory() as temp:
            repos = Path(temp) / 'repos.json'
            repos.write_text(json.dumps({'repositories': package}))
            with mock.patch.object(pins, 'read_files', return_value={}), \
                    mock.patch.object(pins, 'branch_head', side_effect=self.heads({
                        ('Erasmus-CTM/ctm-stack', 'main'): 'd' * 40,
                        ('Erasmus-CTM/pyodide-interaktiv', 'feature/shared-feedback-integration'): 'b' * 40})), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pins.main(['--repos', str(repos), '--require-heads']), 1)

    def test_other_owners_are_still_not_compared(self):
        package = json.loads(json.dumps(HEAD_PACKAGE))
        package['ctm-stack']['repository'] = 'someone-else/ctm-stack'
        package['ctm-stack']['branch'] = 'whatever'
        behind, _ = pins.behind_heads(package, lambda repository, branch: 'b' * 40 if 'pyodide' in repository else None)
        self.assertEqual(behind, [])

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
                self.assertEqual(entry.get('branch'), pins.INTEGRATION_BRANCHES.get(name, 'main'), name)


if __name__ == '__main__':
    unittest.main()
