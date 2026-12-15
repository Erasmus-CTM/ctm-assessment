"""The example-source filter shows the source under each live block, and only there."""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import PROJECT

FILTER = PROJECT / '_filters' / 'example-source.lua'
PAGE = '''---
title: Fixture
engine: markdown
---

```{math-exercise}
Q: Add 1+2.
```

```{.stack-question}
Name: demo
```

::: {.ai-feedback}
### Activity

```{py-exercise}
print(1)
```
:::

::: {.example-file src="policy.yml" lang="yaml"}
:::

```python
plain = 1
```
'''


def render(extra=''):
    work = Path(tempfile.mkdtemp(prefix='ctm-docs-filter-'))
    try:
        (work / '_filters').mkdir()
        shutil.copy(FILTER, work / '_filters' / 'example-source.lua')
        (work / '_quarto.yml').write_text('project:\n  type: default\nfilters:\n  - _filters/example-source.lua\n', encoding='utf-8')
        (work / 'policy.yml').write_text('mode: demo\n', encoding='utf-8')
        (work / 'page.qmd').write_text(PAGE + extra, encoding='utf-8')
        done = subprocess.run(['quarto', 'render', 'page.qmd', '--to', 'html', '--output-dir', 'out'], cwd=work, capture_output=True, text=True)
        if done.returncode:
            raise AssertionError(done.stderr[-2000:])
        return (work / 'out' / 'page.html').read_text(encoding='utf-8')
    finally:
        shutil.rmtree(work, ignore_errors=True)


@unittest.skipUnless(shutil.which('quarto'), 'Quarto is not installed')
class ExampleSourceFilter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = render()

    def sources(self):
        return re.findall(r'<div class="example-source">', self.html)

    def test_each_live_block_gets_a_source_and_plain_code_does_not(self):
        # math-exercise, stack-question, ai-feedback and the example file: four. The py-exercise inside the activity gets none of its own.
        self.assertEqual(len(self.sources()), 4, 'math, stack, activity, file')

    def test_the_source_is_copyable_text_of_the_block(self):
        text = re.sub(r'<[^>]+>', '', self.html)
        self.assertIn('```{math-exercise}\nQ: Add 1+2.\n```', text)
        self.assertIn('mode: demo', text)
        self.assertIn('File policy.yml', text)

    def test_plain_code_gets_no_source_block(self):
        self.assertEqual(self.html.count('Copy it into your own page.'), 3)
        self.assertEqual(re.sub(r'<[^>]+>', '', self.html).count('plain = 1'), 1)


if __name__ == '__main__':
    unittest.main()
