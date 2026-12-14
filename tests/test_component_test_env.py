"""The environment of the components' own tests (scripts/setup-feedback-integration.py --test)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ComponentTestEnvironment(unittest.TestCase):
    def test_math_exercise_finds_the_packaged_ctm_stack_for_its_equivalence_tests(self):
        # math-exercise's tests/helpers/ctm-stack.mjs reads CTM_STACK_EXTENSION; without it a page with an equiv cell stops with "needs ctm-stack".
        builder = (ROOT / 'scripts/setup-feedback-integration.py').read_text(encoding='utf-8')
        self.assertRegex(builder, r"env\['CTM_STACK_EXTENSION'\] = str\(extensions_root / 'ctm-stack'\)")
        self.assertLess(builder.index("env['CTM_STACK_EXTENSION']"), builder.index("run(['npm', 'ci', '--ignore-scripts'], cwd=ROOT)"))

    def test_py_exercise_finds_the_checkers_source_for_its_checker_calls(self):
        # py-exercise's tests/test_normal_work.py puts CTM_CHECKERS_SRC on sys.path; without it `import ctm_checkers.browser` fails after the guard test setup.
        builder = (ROOT / 'scripts/setup-feedback-integration.py').read_text(encoding='utf-8')
        self.assertRegex(builder, r"env\['CTM_CHECKERS_SRC'\] = str\(sources\['ctm-checkers'\] / 'src'\)")

    def test_the_jobs_that_run_the_component_tests_install_the_python_packages_those_tests_import(self):
        # ctm-libs' tests/guard-restore.test.cjs runs its guard against numpy, matplotlib and pandas.
        for name in ('examples-pages', 'release', 'weekly', 'track-components', 'quarto-versions'):
            text = (ROOT / '.github/workflows' / (name + '.yml')).read_text(encoding='utf-8')
            self.assertRegex(text, r'pip install [^\n]*numpy matplotlib pandas', name)


if __name__ == '__main__':
    unittest.main()
