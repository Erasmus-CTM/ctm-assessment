"""The example-source filter shows the source under each live block, and only there."""
import html
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import PROJECT

FILTER = PROJECT / '_filters' / 'example-source.lua'
# What an author writes in an activity file. Pandoc would write it differently (`1.  First item`, ` ``` {py-exercise}`, the
# attributes in another order), so the text shown must come from the file, not from the parsed block.
ACTIVITY = '''::: {.ai-feedback #essay model="demo" mode="second"}
### Activity: <b>one</b> & "two" \u00e9\u4e2d

1. First item
2. Second item\twith a tab   

``` {py-exercise}
print("a {b} `c`")
```

````markdown
```nested
```
````
:::
'''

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

````{.choice-exercise}
#| label: code-inside
What does it print?

```python
print(1)
```

1. [x] One
2. [ ] Two
````

{{< include _examples/activity.qmd >}}

::: {.example-file src="_examples/activity.qmd" lang="markdown"}
:::

::: {.example-file src="policy.yml" lang="yaml"}
:::

```python
plain = 1
```
'''


def render(extra='', activity=ACTIVITY):
    work = Path(tempfile.mkdtemp(prefix='ctm-docs-filter-'))
    try:
        (work / '_examples').mkdir()
        (work / '_examples' / 'activity.qmd').write_bytes(activity.encode('utf-8'))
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
        return re.findall(r'<div class="example-source[^"]*">', self.html)

    def test_each_live_block_gets_a_source_and_plain_code_does_not(self):
        # math-exercise, stack-question, choice-exercise and the two example files (the activity's file and the policy): five.
        # The py-exercise inside the activity gets none of its own: the activity's file is its source.
        self.assertEqual(len(self.sources()), 5, 'math, stack, choice, activity file, policy file')

    def test_the_source_is_copyable_text_of_the_block(self):
        text = re.sub(r'<[^>]+>', '', self.html)
        self.assertIn('```{math-exercise}\nQ: Add 1+2.\n```', text)
        self.assertIn('mode: demo', text)
        self.assertIn('File policy.yml', text)

    def test_a_block_that_holds_a_code_block_keeps_a_longer_fence(self):
        text = html.unescape(re.sub(r'<[^>]+>', '', self.html))
        self.assertIn('````{.choice-exercise}\n#| label: code-inside\nWhat does it print?\n\n```python\nprint(1)\n```\n\n1. [x] One\n2. [ ] Two\n````', text)

    def test_a_markdown_file_is_labelled_as_an_example_and_a_yaml_file_by_its_name(self):
        text = re.sub(r'<[^>]+>', '', self.html)
        self.assertNotIn('File activity.qmd', text)
        self.assertIn('File policy.yml', text)

    def test_plain_code_gets_no_source_block(self):
        # The math exercise, the stack question, the choice exercise and the markdown file of the activity.
        self.assertEqual(self.html.count('Copy it into your own page.'), 4)
        self.assertEqual(re.sub(r'<[^>]+>', '', self.html).count('plain = 1'), 1)

    def shown(self, name):
        """The text of the code block under 'File NAME', as the reader gets it (tags and entities removed)."""
        label = 'Source of this example. Copy it into your own page.' if name.endswith('.qmd') else 'File ' + re.escape(name)
        found = re.findall(r'%s</strong></p>.*?<code[^>]*>(.*?)</code></pre>' % label, self.html, re.S)
        self.assertTrue(found, name)
        return html.unescape(re.sub(r'<[^>]+>', '', found[-1]))

    def test_the_activity_source_is_the_file_byte_for_byte(self):
        # One trailing newline is the only difference: a code block does not keep its last line break.
        self.assertEqual(self.shown('activity.qmd').encode('utf-8'), ACTIVITY.encode('utf-8').rstrip(b'\n'))

    def test_the_activity_is_not_written_out_by_pandoc(self):
        text = re.sub(r'<[^>]+>', '', self.html)
        self.assertNotIn('1.  First item', text)
        self.assertIn('``` {py-exercise}', text)  # the author's spelling of the fence, which Pandoc would change

    def test_a_file_with_other_bytes_shows_other_bytes(self):
        other = ACTIVITY.replace('First', 'Third').replace('model="demo" mode="second"', 'mode="second" model="demo"')
        html_other = render(activity=other)
        found = re.findall(r'Source of this example. Copy it into your own page.</strong></p>.*?<code[^>]*>(.*?)</code></pre>', html_other, re.S)[-1]
        self.assertEqual(html.unescape(re.sub(r'<[^>]+>', '', found)).encode('utf-8'), other.encode('utf-8').rstrip(b'\n'))


WHOLE = '''::: {.hint}
Think about the sum.
:::

```{.math-exercise}
Q: Add 9+9.
```

::: {.solution}
Eighteen.
:::
'''


@unittest.skipUnless(shutil.which('quarto'), 'Quarto is not installed')
class ExampleFileAroundAnInclude(unittest.TestCase):
    """An example with more than its exercise is shown whole, once, and nothing inside it gets a panel of its own."""

    @classmethod
    def setUpClass(cls):
        work = Path(tempfile.mkdtemp(prefix='ctm-docs-whole-'))
        cls.addClassCleanup(shutil.rmtree, work, True)
        (work / '_examples').mkdir()
        (work / '_examples' / 'whole.qmd').write_text(WHOLE, encoding='utf-8')
        (work / 'policy.yml').write_text('mode: demo\n', encoding='utf-8')
        (work / '_filters').mkdir()
        shutil.copy(FILTER, work / '_filters' / 'example-source.lua')
        (work / '_quarto.yml').write_text('project:\n  type: default\nfilters:\n  - _filters/example-source.lua\n', encoding='utf-8')
        (work / 'page.qmd').write_text('---\ntitle: Whole\nengine: markdown\n---\n\n::: {.example-file src="_examples/whole.qmd" lang="markdown"}\n{{< include _examples/whole.qmd >}}\n\n::: {.example-file src="policy.yml" lang="yaml"}\n:::\n:::\n', encoding='utf-8')
        done = subprocess.run(['quarto', 'render', 'page.qmd', '--to', 'html', '--output-dir', 'out'], cwd=work, capture_output=True, text=True)
        if done.returncode:
            raise AssertionError(done.stderr[-2000:])
        cls.html = (work / 'out' / 'page.html').read_text(encoding='utf-8')
        cls.text = html.unescape(re.sub(r'<[^>]+>', '', cls.html))

    def test_the_example_is_still_on_the_page(self):
        # Once as the example, once in the panel under it.
        for part in ('Think about the sum.', 'Eighteen.', 'Q: Add 9+9.'):
            self.assertEqual(self.text.count(part), 2, part)

    def test_the_example_has_one_panel_and_it_is_the_whole_file(self):
        # The other panel is the policy file's.
        self.assertEqual(self.text.count('Source of this example'), 1)
        self.assertIn(WHOLE.rstrip('\n'), self.text)
        self.assertIn('Source of this example. Copy it into your own page.', self.text)
        self.assertNotIn('File whole.qmd', self.text)

    def test_the_exercise_inside_gets_no_panel_of_its_own(self):
        self.assertEqual(self.text.count('Source of this example'), 1)

    def test_an_empty_file_div_inside_the_example_still_becomes_its_panel(self):
        self.assertEqual(len(re.findall(r'<div class="example-source[^"]*">', self.html)), 2)
        self.assertIn('File policy.yml', self.text)
        self.assertIn('mode: demo', self.text)


DOT_FORM = '''

```{.math-exercise}
Q: Add 3+4.
```

```{#sum .math-exercise .wide width="60%" title="Say \\"hi\\""}
Q: Add 5+6.
```

```{.py-exercise #area}
Q: Print 2*3.
```

```{pyodide-python}
print(1)
```

```{#angle .math-exercise label="\\\\alpha" note="a\\\\\\"b\\\\"}
Q: Name the angle.
```
'''


@unittest.skipUnless(shutil.which('quarto'), 'Quarto is not installed')
class ExampleSourceDotForm(unittest.TestCase):
    """A block that the author wrote in the dot form is shown in the dot form, with its id, classes and attributes."""

    @classmethod
    def setUpClass(cls):
        cls.text = html.unescape(re.sub(r'<[^>]+>', '', render(extra=DOT_FORM)))

    def test_the_dot_form_is_shown_as_written(self):
        self.assertIn('```{.math-exercise}\nQ: Add 3+4.\n```', self.text)

    def test_id_other_classes_and_attributes_are_shown(self):
        opening = re.search(r'```\{[^\n]*\}\nQ: Add 5\+6\.', self.text)
        self.assertIsNotNone(opening, 'the block with an id, a class and attributes has no source')
        for part in ('#sum', '.math-exercise', '.wide', 'width="60%"', 'title="Say \\"hi\\""'):
            self.assertIn(part, opening.group(0))

    def test_the_python_exercise_keeps_its_dot_form(self):
        self.assertIn('```{.py-exercise #area}\nQ: Print 2*3.\n```', self.text)
        self.assertNotIn('```{py-exercise', self.text)

    def test_backslashes_and_quotes_in_attributes_are_shown_as_pandoc_reads_them(self):
        # The author wrote label="\\alpha" (the value \alpha) and note="a\\\"b\\" (the value a\"b\, ending in a backslash).
        opening = re.search(r'```(\{[^\n]*\})\nQ: Name the angle\.', self.text)
        self.assertIsNotNone(opening, 'the block with backslashes in its attributes has no source')
        self.assertIn('label="\\\\alpha"', opening.group(1))
        self.assertIn('note="a\\\\\\"b\\\\"', opening.group(1))
        # Read back by Pandoc, the shown fence line gives the values the author wrote.
        shown = subprocess.run(['quarto', 'pandoc', '-f', 'markdown', '-t', 'json'], input='```' + opening.group(1) + '\nx\n```\n',
                               capture_output=True, text=True, check=True)
        attributes = dict(json.loads(shown.stdout)['blocks'][0]['c'][0][2])
        self.assertEqual(attributes, {'label': '\\alpha', 'note': 'a\\"b\\'})

    def test_the_older_form_and_pyodide_cells_are_shown_as_before(self):
        self.assertIn('```{math-exercise}\nQ: Add 1+2.\n```', self.text)
        self.assertIn('```{pyodide-python}\nprint(1)\n```', self.text)


class PageSources(unittest.TestCase):
    """No page of the site holds an activity itself: it lives in _examples/ and the page includes it and shows the file."""

    def test_no_page_writes_an_activity_inline(self):
        from helpers import site_pages
        inline = PageSources.ACTIVITY
        for page in site_pages():
            self.assertIsNone(inline.search(page.read_text(encoding='utf-8')), '%s writes an activity inline: move it to _examples/NAME.qmd, include it, and show it with an example-file div' % page.relative_to(PROJECT))

    # The class .ai-feedback exactly, in braces or in the bare form (`::: ai-feedback`): a box of the class
    # .ai-feedback-ignore is author text, not an activity.
    ACTIVITY = re.compile(r'^\s*:{3,}\s*(?:\{[^}]*\.ai-feedback|ai-feedback)(?![\w-])', re.M)
    INCLUDE = re.compile(r'\{\{<\s*include\s+(?:\.\./)*(_examples/[^\s>]+\.qmd)\s*>\}\}')

    def test_a_box_of_the_class_ai_feedback_ignore_is_not_an_activity(self):
        self.assertIsNone(self.ACTIVITY.search('::: {.ai-feedback-ignore}\nNote.\n:::\n'))
        self.assertIsNone(self.ACTIVITY.search('::: {#note .callout-note .ai-feedback-ignore}\nNote.\n:::\n'))
        self.assertIsNotNone(self.ACTIVITY.search('::: {.ai-feedback #essay}\nTask.\n:::\n'))
        self.assertIsNotNone(self.ACTIVITY.search('::: {#essay .ai-feedback model="x"}\nTask.\n:::\n'))
        self.assertIsNotNone(self.ACTIVITY.search('::: ai-feedback\nTask.\n:::\n'))
        self.assertIsNone(self.ACTIVITY.search('::: ai-feedback-ignore\nNote.\n:::\n'))

    def includes(self):
        """(page, text, path, has an activity) for every include of an example file."""
        from helpers import site_pages
        for page in site_pages():
            text = page.read_text(encoding='utf-8')
            for path in self.INCLUDE.findall(text):
                source = (PROJECT / path).read_text(encoding='utf-8') if (PROJECT / path).is_file() else ''
                yield page, text, path, bool(self.ACTIVITY.search(source))

    def test_an_included_activity_is_followed_by_its_file(self):
        # A file with only exercises needs no file div: the filter shows each exercise's source itself.
        for page, text, path, activity in self.includes():
            if activity:
                self.assertRegex(text, r'\.example-file[^}]*src="%s"' % re.escape(path), '%s includes the activity %s but does not show it' % (page.relative_to(PROJECT), path))

    def test_a_file_without_an_activity_is_shown_only_around_its_include(self):
        # An exercise shows its own source. A file with more around it (hint, solution, note) is shown whole: the page puts the
        # include inside the file div, so the exercise in it gets no second panel. A file div that sits after the include would show
        # the exercise twice.
        for page, text, path, activity in self.includes():
            if activity:
                continue
            for body in self.file_div_bodies(text, path):
                self.assertIn(path, body, '%s shows %s as a file after its include: put the include inside the file div' % (page.relative_to(PROJECT), path))

    @staticmethod
    def file_div_bodies(text, path):
        """The text between the opening line of each example-file div for path and the next line that is only colons."""
        opening = r'^:{3,}[ \t]*\{[^}]*\.example-file[^}]*src="%s"[^}]*\}[ \t]*\n(.*?)^:{3,}[ \t]*$' % re.escape(path)
        return [found.group(1) for found in re.finditer(opening, text, re.M | re.S)]

    def test_the_closing_line_may_have_more_than_three_colons(self):
        text = '::::: {.example-file src="_examples/a.qmd" lang="markdown"}\n{{< include ../_examples/a.qmd >}}\n:::::\nOther.\n'
        self.assertEqual(len(self.file_div_bodies(text, '_examples/a.qmd')), 1)
        self.assertIn('_examples/a.qmd', self.file_div_bodies(text, '_examples/a.qmd')[0])

    def test_an_empty_file_div_after_an_include_is_found_also_at_the_end_of_a_page(self):
        path = '_examples/a.qmd'
        after = 'Text.\n\n{{< include ../_examples/a.qmd >}}\n\n::: {.example-file src="_examples/a.qmd" lang="markdown"}\n:::'
        bodies = self.file_div_bodies(after, path)
        self.assertEqual(len(bodies), 1)
        self.assertNotIn(path, bodies[0])
        around = '::: {.example-file src="_examples/a.qmd" lang="markdown"}\n{{< include ../_examples/a.qmd >}}\n:::\n'
        self.assertIn(path, self.file_div_bodies(around, path)[0])


if __name__ == '__main__':
    unittest.main()
