"""`ctm-assessment: strict: true` makes the package's early warnings (a nested JSXGraph copy, a tab id that is not kept) stop the render."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import EXTENSIONS, need


TABS = '''---
title: T
engine: markdown
---

::: {.panel-tabset}
## First {#tabset-1-1}

Text.

## Second {#fig-two}

More.
:::
'''


def render(strict, nested, page=None):
    work = Path(tempfile.mkdtemp(prefix='ctm-docs-strict-'))
    try:
        shutil.copytree(EXTENSIONS, work / '_extensions')
        if nested:
            folder = work / '_extensions' / 'jsxgraph' / 'jsxgraph'
            folder.mkdir(parents=True, exist_ok=True)
            (folder / '_extension.yml').write_text('title: x\n', encoding='utf-8')
        (work / '_quarto.yml').write_text('project:\n  type: default\nfilters:\n  - path: _extensions/ctm-assessment/tab-ids.lua\n    at: pre-ast\n  - ctm-assessment\nctm-assessment:\n  strict: %s\n' % ('true' if strict else 'false'), encoding='utf-8')
        (work / 'page.qmd').write_text(page or '---\ntitle: T\nengine: markdown\n---\n\nText.\n', encoding='utf-8')
        done = subprocess.run(['quarto', 'render', 'page.qmd', '--to', 'html'], cwd=work, capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr
    finally:
        shutil.rmtree(work, ignore_errors=True)


@unittest.skipUnless(shutil.which('quarto'), 'Quarto is not installed')
class Strict(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        need(EXTENSIONS / 'ctm-assessment' / '_extension.yml', 'the installed package')

    def test_strict_stops_on_the_early_warning(self):
        code, out = render(True, True)
        self.assertNotEqual(code, 0, out[-800:])
        self.assertIn('installed inside this package', out)

    def test_without_strict_the_warning_is_only_printed(self):
        code, out = render(False, True)
        self.assertEqual(code, 0, out[-800:])
        self.assertIn('installed inside this package', out)

    def test_strict_stops_on_the_tab_id_warnings_of_the_first_filter(self):
        # tab-ids.lua runs before ctm-libs reads the settings; it hands its warnings over, so strict names both of them.
        code, out = render(True, False, TABS)
        self.assertNotEqual(code, 0, out[-800:])
        self.assertIn('#tabset-1-1 has the form of Quarto', out)
        self.assertIn('#fig-two starts with the cross-reference prefix', out)

    def test_without_strict_the_tab_id_warnings_are_only_printed(self):
        code, out = render(False, False, TABS)
        self.assertEqual(code, 0, out[-800:])
        self.assertIn('#fig-two starts with the cross-reference prefix', out)

    def test_strict_is_quiet_when_nothing_warns(self):
        code, out = render(True, False)
        self.assertEqual(code, 0, out[-800:])


if __name__ == '__main__':
    unittest.main()
