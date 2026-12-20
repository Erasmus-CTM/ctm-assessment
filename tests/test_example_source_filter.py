"""_filters/example-source.lua: the source panel under an example shows the fence line that the author can copy.

The test needs Quarto only: the filter reads two files of the installed ctm-libs (its feedback switch and the policy
defaults), and the fixture course holds a small stand-in for them. docs-draft.yml runs it on every pull request with
CTM_REQUIRE_QUARTO=1, so that a missing Quarto fails it instead of skipping it."""
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FILTER = ROOT / '_filters' / 'example-source.lua'
QUARTO = shutil.which(os.environ.get('QUARTO_BIN', 'quarto'))
REQUIRED = os.environ.get('CTM_REQUIRE_QUARTO') == '1'
# The two files of ctm-libs that the filter reads: lua/ctm.lua (AI feedback is on) and feedback/feedback-defaults.yml.
LIBS_STAND_IN = {
    'lua/ctm.lua': 'return {settings = {load = function() end}, feedback = {enabled = function() return true end}}\n',
    'feedback/feedback-defaults.yml': 'max-issues: 3\n',
}

# label="\\alpha" is the value \alpha (a TeX name); note="a\\\"b\\" is the value a\"b\, which ends in a backslash.
PAGE = r'''---
title: Fixture
engine: markdown
---

```{#angle .math-exercise label="\\alpha" note="a\\\"b\\"}
Q: Name the angle.
```

```{.jsxgraph #board path="C:\\course\\"}
board = 1
```
'''


def fence_values(opening):
    """The attributes that Pandoc reads from a fence line."""
    read = subprocess.run([QUARTO, 'pandoc', '-f', 'markdown', '-t', 'json'], input='```' + opening + '\nx\n```\n',
                          capture_output=True, text=True, check=True)
    return dict(json.loads(read.stdout)['blocks'][0]['c'][0][2])


@unittest.skipUnless(QUARTO or REQUIRED, 'Quarto is needed')
class AttributeValues(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not QUARTO:
            raise AssertionError('Quarto is needed (CTM_REQUIRE_QUARTO=1)')
        work = Path(tempfile.mkdtemp(prefix='ctm-example-source-'))
        cls.addClassCleanup(shutil.rmtree, work, True)
        for name, text in LIBS_STAND_IN.items():
            (work / '_extensions' / 'ctm-libs' / name).parent.mkdir(parents=True, exist_ok=True)
            (work / '_extensions' / 'ctm-libs' / name).write_text(text, encoding='utf-8')
        (work / '_filters').mkdir()
        shutil.copy(FILTER, work / '_filters' / 'example-source.lua')
        (work / '_quarto.yml').write_text('project:\n  type: default\nfilters:\n  - _filters/example-source.lua\n', encoding='utf-8')
        (work / 'page.qmd').write_text(PAGE, encoding='utf-8')
        done = subprocess.run([QUARTO, 'render', 'page.qmd', '--to', 'html', '--output-dir', 'out'], cwd=work, capture_output=True, text=True)
        if done.returncode:
            raise AssertionError(done.stderr[-2000:])
        page = (work / 'out' / 'page.html').read_text(encoding='utf-8')
        cls.shown = {kind: html.unescape(code) for kind, code in
                     re.findall(r'data-source-kind="(exercise|jsxgraph)">.*?<code[^>]*>(.*?)</code>', page, re.S)}

    def opening(self, kind):
        self.assertIn(kind, self.shown, 'no source panel of kind ' + kind)
        return re.match(r'```(\{[^\n]*\})\n', self.shown[kind]).group(1)

    def test_an_exercise_shows_backslashes_and_quotes_as_pandoc_reads_them(self):
        opening = self.opening('exercise')
        self.assertIn(r'label="\\alpha"', opening)
        self.assertIn(r'note="a\\\"b\\"', opening)
        self.assertEqual(fence_values(opening), {'label': '\\alpha', 'note': 'a\\"b\\'})

    def test_a_diagram_shows_a_value_that_ends_in_a_backslash(self):
        opening = self.opening('jsxgraph')
        self.assertIn(r'path="C:\\course\\"', opening)
        self.assertEqual(fence_values(opening), {'path': 'C:\\course\\'})


if __name__ == '__main__':
    unittest.main()
