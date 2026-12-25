"""`_extensions/choice-exercise/convert-quizdown.py`: quizdown blocks become choice-exercise blocks.

The pages here are small synthetic ones. The converted questions are read by question.lua as well (with Quarto),
because a block that only looks right would stop the course's next render.
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
import unittest.mock
from pathlib import Path

EXTENSION = Path(__file__).resolve().parents[1] / '_extensions/choice-exercise'
spec = importlib.util.spec_from_file_location('convert_quizdown', EXTENSION / 'convert-quizdown.py')
converter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(converter)

QUARTO = shutil.which(os.environ.get('QUARTO_BIN', 'quarto'))


def text(value):
    return textwrap.dedent(value).lstrip('\n')


# A page with everything that changes and much that must not.
PAGE = text('''
    ---
    title: Matrices
    filters: [quizdown]
    ---

    ## Before

    Text with `code`, $x$ and a [link](other.qmd).

    ```python
    # not a question
    ```

    ```quizdown
    # Which matrix is singular?

    > Look at the columns.

    1. [ ] the identity matrix
        > Its determinant is 1.
    2. [x] the zero matrix
    3. [ ] a rotation

    # Which numbers are prime?
    Read:
    - only divisors 1 and itself
    - greater than 1

    - [x] 2
    - [x] 3
    - [ ] `4`
    ```

    ## After
    Last line without a newline''')
CONVERTED = text('''
    ```{.choice-exercise}
    #| label: matrices-1
    # Which matrix is singular?

    > Look at the columns.

    1. [ ] the identity matrix
        > Its determinant is 1.
    2. [x] the zero matrix
    3. [ ] a rotation
    ```

    ```{.choice-exercise}
    #| label: matrices-2
    # Which numbers are prime?
    Read:

    - only divisors 1 and itself
    - greater than 1

    - [x] 2
    - [x] 3
    - [ ] `4`
    ```
''')


class ConvertQuizdown(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='convert-quizdown-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode('utf-8'))
        return path

    def run_on(self, *paths, write=True):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(converter.main([*map(str, paths), *(['--write'] if write else [])]), 0)
        return out.getvalue()

    def convert(self, content, name='matrices.qmd'):
        """The converted page and the report."""
        path = self.write(name, text(content))
        report = self.run_on(path)
        return path.read_bytes().decode('utf-8'), report

    def blocks(self, page):
        return re.findall(r'^(`{3,})\{\.(?:choice|order)-exercise\}\n(.*?)^\1$', page, re.M | re.S)

    def test_a_block_becomes_one_block_for_each_question_and_the_rest_stays(self):
        page, report = self.convert(PAGE)
        before, after = PAGE.index('```quizdown'), PAGE.index('\n## After')
        self.assertEqual(page, PAGE[:before] + CONVERTED + PAGE[after:])
        self.assertIn('matrices.qmd: 2 converted, 0 left', report)
        self.assertIn('2 questions in 1 pages converted.', report)
        self.assertIn('Now remove quizdown from filters:', report)

    def test_without_write_nothing_changes_and_the_report_is_the_same(self):
        path, untouched = self.write('matrices.qmd', PAGE), self.write('plain.qmd', 'No questions.\n')
        os.utime(path, (1, 1))
        report = self.run_on(self.root, write=False)
        self.assertEqual(path.read_bytes().decode('utf-8'), PAGE)
        self.assertEqual(path.stat().st_mtime, 1)
        self.assertIn('matrices.qmd: 2 converted, 0 left', report)
        self.assertIn('2 questions in 1 pages can be converted (add --write).', report)
        self.assertNotIn('Now remove', report)
        self.assertNotIn(untouched.name, report)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ['matrices.qmd', 'plain.qmd'])

    def test_a_second_run_changes_nothing(self):
        path = self.write('matrices.qmd', PAGE + '\n\n' + text('''
            ```quizdown
            ---
            shuffleAnswers: false
            ---
            # Order these

            1. one
            2. two

            # And this?
            1. [x] yes
            2. [ ] no
               > Hint: no.

            # And this one, without an answer?
            - [ ] yes
            ```
        '''))
        self.run_on(path)
        once = path.read_bytes()
        self.assertEqual(once.count(b'{.choice-exercise}'), 3)
        self.assertEqual(once.count(b'{.order-exercise}'), 1)
        self.assertIn(b'```quizdown', once)
        report = self.run_on(path)
        self.assertEqual(path.read_bytes(), once)
        self.assertIn('0 converted, 1 left', report)

    def test_windows_line_ends_stay(self):
        path = self.write('matrices.qmd', PAGE.replace('\n', '\r\n'))
        self.run_on(path)
        content = path.read_bytes()
        self.assertEqual(content.count(b'\n'), content.count(b'\r\n'))
        self.assertNotIn(b'\r\r', content)
        unix, _ = self.convert(PAGE, 'unix/matrices.qmd')
        self.assertEqual(content.decode('utf-8').replace('\r\n', '\n'), unix)

    def test_a_block_at_the_end_of_a_page_without_a_line_end_gets_none(self):
        for questions in ('# Q\n\n1. [x] a\n2. [ ] b\n', '# Q\n\n1. [ ] a\n2. [ ] b\n'):
            path = self.write('matrices.qmd', ('Text.\n\n```quizdown\n' + questions + '```').replace('\n', '\r\n'))
            self.run_on(path)
            content = path.read_bytes()
            self.assertTrue(content.endswith(b'\r\n```'), content[-20:])
            self.assertEqual(content.count(b'\r'), content.count(b'\r\n'))

    def test_a_page_that_mixes_line_ends_keeps_each_of_them(self):
        path = self.write('matrices.qmd', 'one\r\ntwo\n```quizdown\r\n# Q\r\n1. [x] a\r\n2. [ ] b\r\n```\r\nthree\r\n\n```quizdown\n# R\n1. [x] a\n2. [ ] b\n```\nfour\r\nfive\n')
        self.run_on(path)
        self.assertEqual(path.read_bytes().decode('utf-8'),
                         'one\r\ntwo\n```{.choice-exercise}\r\n#| label: matrices-1\r\n# Q\r\n1. [x] a\r\n2. [ ] b\r\n```\r\nthree\r\n\n'
                         '```{.choice-exercise}\n#| label: matrices-2\n# R\n1. [x] a\n2. [ ] b\n```\nfour\r\nfive\n')

    def test_a_file_in_another_encoding_is_named_and_the_others_are_converted(self):
        old = self.write('a.qmd', 'Größe\n\n```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n'.encode('latin-1'))
        new = self.write('b.qmd', '```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n')
        before = old.read_bytes()
        report = self.run_on(self.root)
        self.assertEqual(old.read_bytes(), before)
        self.assertRegex(report, r'a\.qmd: not a UTF-8 file, left as it is\. Save it as UTF-8')
        self.assertIn('{.choice-exercise}', new.read_text(encoding='utf-8'))
        self.assertIn('1 questions in 1 pages converted; 1 files were not converted.', report)
        self.assertNotIn('Now remove', report)

    def test_letters_outside_ascii_stay_and_labels_do_without_them(self):
        page, _ = self.convert('''
            Größe

            ```quizdown
            # Hva er størst? ✓ é
            - [x] ∞
            - [ ] ½
            ```
        ''', 'Größe & Maß.qmd')
        self.assertIn('Größe\n', page)
        self.assertIn('# Hva er størst? ✓ é\n- [x] ∞\n- [ ] ½\n', page)
        self.assertIn('#| label: groe-ma-1\n', page)

    def test_a_block_shown_as_an_example_stays(self):
        for example in ('````markdown\n```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n````\n',
                        '~~~\n```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n~~~\n',
                        '````{.markdown filename="page.qmd"}\nText\n\n```{.quizdown}\n# Q\n1. [x] a\n2. [ ] b\n```\n\nText\n````\n'):
            with self.subTest(example):
                page, report = self.convert(example)
                self.assertEqual(page, example)
                self.assertIn('0 questions in 0 pages', report)
                # The code block is over after its last line: a real block below it is converted.
                page, _ = self.convert(example + '\n```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n')
                self.assertEqual(page, example + '\n```{.choice-exercise}\n#| label: matrices-1\n# Q\n1. [x] a\n2. [ ] b\n```\n')

    def test_headings_and_boxes_in_code_of_a_question_are_code(self):
        page, _ = self.convert('''
            ````quizdown
            # What does this print?
            ```python
            # a comment
            - [x] not an option
            ```

            - [x] nothing
            - [ ] a comment
            ````
        ''')
        self.assertEqual(page, text('''
            ````{.choice-exercise}
            #| label: matrices-1
            # What does this print?
            ```python
            # a comment
            - [x] not an option
            ```

            - [x] nothing
            - [ ] a comment
            ````
        '''))

    def test_a_list_to_put_in_order_gets_its_own_block_and_a_question_without_a_right_answer_stays(self):
        page, report = self.convert('''
            ```quizdown
            ---
            shuffle_answers: true
            primary_color: red
            ---
            # First?
            1. [x] a
            2. [ ] b

            # Order these

            > Hint: start small.

            1. one
            2. two
               > Hint: count.

            # Which one?

            - [ ] a
            - [ ] b
            ```
        ''')
        self.assertEqual(page, text('''
            ```{.choice-exercise}
            #| label: matrices-1
            # First?
            1. [x] a
            2. [ ] b
            ```

            ```{.order-exercise}
            #| label: matrices-2
            # Order these

            > Hint: start small.

            > Hint: count.

            1. one
            2. two
            ```

            ```quizdown
            ---
            shuffle_answers: true
            primary_color: red
            ---

            # Which one?

            - [ ] a
            - [ ] b
            ```
        '''))
        self.assertRegex(report, r'matrices\.qmd:10 \(now matrices-2\): the hint under the last step is now a hint for the whole question')
        self.assertRegex(report, r'matrices\.qmd:18 \(Which one\?\): stays a quizdown block: no option is marked as right')
        self.assertIn('2 questions in 1 pages converted; 1 stay in quizdown blocks.', report)
        self.assertIn('Remove quizdown from filters: when no quizdown block is left.', report)

    def test_what_stands_below_and_between_the_steps_of_an_ordering(self):
        page, report = self.convert('''
            ```quizdown
            # Order these

            1. one
               > Why first?
            1. two
              goes on
            1. three

            > Look at the *size*.

            Because:

            - one is small
            ```
        ''')
        self.assertEqual(page, text('''
            ```{.order-exercise}
            #| label: matrices-1
            # Order these

            > Look at the *size*.

            1. one
            1. two goes on
            1. three

            Because:

            - one is small

            Why first?
            ```
        '''))
        self.assertIn('matrices.qmd:2 (now matrices-1): the text below the list is now the explanation', report)
        self.assertIn('matrices.qmd:2 (now matrices-1): the comment on a step is now in the explanation', report)

    def test_the_steps_of_an_ordering_get_numbers_that_follow_each_other(self):
        for numbers, expected, said in ((['2.', '1.', '3.'], ['1.', '2.', '3.'], True), (['1.', '2.', '2.', '4.'], ['1.', '2.', '3.', '4.'], True),
                                        (['1.', '1.'], ['1.', '1.'], False), (['4)', '5)'], ['4)', '5)'], False)):
            with self.subTest(numbers):
                page, report = self.convert('```quizdown\n# Order\n' + ''.join(f'{number} step {i}\n' for i, number in enumerate(numbers)) + '```\n')
                self.assertEqual(re.findall(r'^(\d+[.)]) step \d$', page, re.M), expected)
                self.assertEqual(re.findall(r'step (\d)', page), [str(i) for i in range(len(numbers))], 'the order of the lines stays')
                self.assertEqual('the steps have new numbers' in report, said)

    def test_an_ordering_that_a_step_cannot_show_stays_and_the_report_says_why(self):
        for body, why in (('1. ![](a.png)\n2. two', 'an image, a link, a table, HTML or a code block'), ('1. [one](a.html)\n2. two', 'an image, a link'),
                          ('1. a<br>b\n2. two', 'an image, a link, a table, HTML'), ('| a | b |\n|---|---|\n| 1 | 2 |\n\n1. one\n2. two', 'an image, a link, a table'), ('1. one\n   ~~~\n   x\n   ~~~\n2. two', 'a step with a code block'),
                          ('1. one\n\n   more\n2. two', 'a step with several paragraphs or a list'), ('1. one', 'only one step'), ('1. one\n2. one', 'the same step twice'),
                          ('1. one\n2. two\n\nText.\n\n3. three', 'a second numbered list'), ('a | b\n--- | ---\n1 | 2\n\n1. one\n2. two', 'an image, a link, a table'),
                          ('+---+\n| a |\n+---+\n\n1. one\n2. two', 'an image, a link, a table'), ('a    b\n---  ---\n1    2\n\n1. one\n2. two', 'an image, a link, a table'),
                          ('It costs $5.\n\n| a | b |\n|---|---|\n| 1 | $2 |\n\n1. one\n2. two', 'an image, a link, a table'),
                          ('1. one\n2. two\n\nFirst this. <!-- a better\nexample -->\nThen that.', 'an HTML comment over several lines that shares a line with text'),
                          ('1. one <!-- some\n   skip this -->\n2. two', 'an HTML comment over several lines'),
                          ('1. one\n2. two\n\n<!-- better\nwords --> Because.', 'an HTML comment over several lines')):
            with self.subTest(body):
                block = f'```quizdown\n# Order\n\n{body}\n```\n'
                page, report = self.convert(block)
                self.assertEqual(page, block)
                self.assertIn(f'stays a quizdown block: a list to put in order with {why}', report)
        page, report = self.convert('```quizdown\n# Order\n\n1. one\n2. two\n<!-- 3. three -->\n<!-- 4. four\n5. five -->\n```\n')
        self.assertIn('# Order\n\n<!-- 3. three -->\n<!-- 4. four\n5. five -->\n\n1. one\n2. two\n```', page, 'a comment is no step and no code')
        page, _ = self.convert('```quizdown\n# Order $a<b$ and `x[0](1)`\n1. `<br>`\n2. $a<b>c$\n```\n')
        self.assertIn('{.order-exercise}', page, 'code and formulas are no HTML')
        for text in ('$$\n|A| = ad - bc\n$$', '$$|A| = ad - bc$$', '|x| < 1.', '$|x| < 1$', '$$\n| x |\n| - |\n$$'):
            page, _ = self.convert(f'```quizdown\n# Order\n\n{text}\n\n1. |x| is a distance\n2. two - three | four\n```\n')
            self.assertIn('{.order-exercise}', page, 'an absolute value is no table')

    def test_a_hint_goes_on_without_a_mark_of_its_own(self):
        for indent, second in (('    ', '    '), ('', ''), ('  ', '')):
            for tail in ('', '\n\nBecause.', f'\n{indent}> The end.'):
                with self.subTest(indent=indent, second=second, tail=tail):
                    page, report = self.convert(f'```quizdown\n# Even?\n\n1. [ ] 3\n2. [x] 4\n{indent}> Hint: a number is even when you\n{second}can divide it by two.{tail}\n```\n')
                    self.assertIn('# Even?\n\n> Hint: a number is even when you\n> can divide it by two.\n', page)
                    self.assertTrue(page.endswith('1. [ ] 3\n2. [x] 4\n' + ('\nBecause.\n' if 'Because' in tail else '') + '```\n'), page)
                    self.assertEqual('> The end.' in page.split('1. [ ]')[0], 'end' in tail)
                    self.assertIn('is now a hint for the whole question', report)

    def test_no_block_is_passed_over_in_silence(self):
        quiz, new = '```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n', '```{.choice-exercise}\n#| label: matrices-1\n# Q\n1. [x] a\n2. [ ] b\n```\n'
        for name, before in (('code on the first line of a list item', '1. ```bash\n   pip install numpy\n   ```\n\n2. Read the text.\n\n'),
                             ('code in a list in a list', '- 1) ~~~\n     x\n     ~~~\n\n'), ('a byte order mark', '\ufeff'),
                             ('a fence in a comment', '<!-- old:\n```\n-->\n\n'), ('a comment without an end', 'See <!-- here.\n\n'),
                             ('code without an end', '~~~\nx\n\n'), ('a comment as code', '`<!--`\n\n')):
            with self.subTest(name):
                page, report = self.convert(before + quiz)
                self.assertEqual(page, before + new)
                self.assertNotIn('left as it is', report)
        for name, page in (('another code block', '````md\n' + quiz + '````\n'), ('an HTML comment', '<!--\n' + quiz + '-->\n')):
            with self.subTest(name):
                same, report = self.convert(page)
                self.assertEqual(same, page)
                self.assertIn(f'matrices.qmd:2: a quizdown block in {name}; left as it is.', report)

    def test_a_price_is_no_formula(self):
        page = '```quizdown\n# What does it cost?\n\nIt was $3 before.\n\n- [ ] $5\n    > Not $6.\n- [x] $10\n- [ ] $20\n```\n'
        self.assertNotIn('another way', self.convert(page)[1])
        wrapped = '```quizdown\n# Solve\n\nThe system:\n> $$\\begin{aligned}\nx &\\sim y\n\\end{aligned}$$\n\n- [x] a\n- [ ] b\n```\n'
        self.assertNotIn('another way', self.convert(wrapped)[1], 'a formula in a quote whose next line has no mark')
        self.assertIn('`$5 and $`', self.convert(page.replace('- [x] $10', '- [x] $5 and $10'))[1])

    def test_settings_of_the_block(self):
        block = '```quizdown\n---\n{}\n---\n# A\n1. [x] a\n2. [ ] b\n\n# B\n{}1. [x] a\n2. [ ] b\n```\n'
        for settings, own, shuffled in (('shuffleAnswers: false', '', [False, False]), ('shuffle_answers: "false"', '', [False, False]),
                                        ('shuffleAnswers: False', '', [False, False]), ('shuffle_answers: false  # as in the book', '', [False, False]),
                                        ('shuffleAnswers: "false" # as in the book', '', [False, False]), ('# shuffle_answers: false', '', [True, True]),
                                        ('shuffle_answers: true', '', [True, True]), ('primaryColor: red', '', [True, True]),
                                        ('shuffleAnswers: false', '---\nshuffle_answers: true\n---\n', [False, True])):
            with self.subTest(settings=settings, own=own):
                page, report = self.convert(block.format(settings, own))
                self.assertEqual(['#| shuffle: false\n' not in body for _, body in self.blocks(page)], shuffled)
                self.assertNotIn('---', page)
                self.assertNotIn('no counterpart', report)
        page, report = self.convert(block.format('nQuestions: 1\nshuffle_questions: true\npassing_grade: 80', ''))
        self.assertIn('matrices.qmd:1: nQuestions: 1, shuffleQuestions: true, passingGrade: 80 has no counterpart', report)
        self.assertEqual(len(self.blocks(page)), 2, 'every question is kept')

    def test_a_setting_without_a_counterpart_is_named_when_it_changed_something(self):
        block = '```quizdown\n---\n{}\n---\n# A\n1. [x] a\n2. [ ] b\n```\n'
        for settings, named in (('nQuestions: 3 # of ten', 'nQuestions: 3'), ("passingGrade: '80'", 'passingGrade: 80'), ('checkAnswers: false', 'checkAnswers: false'),
                                ('check_answers: true', 'checkAnswers: true'), ('shuffleQuestions: false', None), ('shuffle_questions: False', None)):
            with self.subTest(settings):
                _, report = self.convert(block.format(settings))
                if named:
                    why = 'every question has its Check button' if 'check' in named else 'every question is shown, in this order'
                    self.assertIn(f'matrices.qmd:1: {named} has no counterpart; {why}.\n', report)
                else:
                    self.assertNotIn('no counterpart', report)
        # The language of the buttons: said once for a page.
        page, report = self.convert((block.format('locale: de  # Deutsch') + '\n') * 2 + block.format('primaryColor: red'))
        self.assertEqual(report.count('locale: de was dropped. The buttons follow the lang: of the page.'), 1, report)
        self.assertNotIn('---', page)

    def test_each_distinct_locale_dropped_on_a_page_is_reported(self):
        quiz = '```quizdown\n---\nlocale: {}\n---\n# Q\n1. [x] a\n2. [ ] b\n```\n'
        _, report = self.convert('\n'.join(quiz.format(lang) for lang in ('de', 'fr', 'de')))
        self.assertEqual(report.count('locale: de was dropped.'), 1, report)
        self.assertIn('matrices.qmd:10: locale: fr was dropped.', report)

    def test_a_hint_under_the_last_option_becomes_a_hint_for_the_question(self):
        for hint in ('> Hint: think.', '> **Tip**: think.', '> Hinweis: denk nach.'):
            with self.subTest(hint):
                page, report = self.convert(f'```quizdown\n# Q\n1. [ ] a\n   > Hint: a note on a.\n2. [x] b\n   {hint}\n   > Go on.\n```\n')
                # Above the options it is a hint; the one under the first option is that option's note.
                self.assertIn(f'# Q\n\n{hint}\n> Go on.\n\n1. [ ] a\n   > Hint: a note on a.\n2. [x] b\n```', page)
                self.assertIn('matrices.qmd:2 (now matrices-1): the hint under the last option is now a hint for the whole question.', report)
        page, report = self.convert('```quizdown\n# Q\n1. [ ] a\n2. [x] b\n   > Right: hint hint.\n```\n')
        self.assertIn('2. [x] b\n   > Right: hint hint.\n```', page)
        self.assertNotIn('hint for the whole question', report)

    def test_text_below_the_options_is_named_because_students_see_it_later(self):
        page, report = self.convert('```quizdown\n# Q\n1. [x] a\n2. [ ] b\n   more on b\n\nRound to two decimals.\n\n# R\n1. [x] a\n2. [ ] b\n   > why not\n```\n')
        self.assertIn('2. [ ] b\n   more on b\n\nRound to two decimals.\n```', page)
        self.assertEqual(report.count('the text below the options is now the explanation, which students see after a right answer.'), 1, report)
        self.assertIn('matrices.qmd:2 (now matrices-1): the text below', report)

    def test_text_below_the_options_can_be_indented_by_a_space(self):
        for indent, explanation in (('', True), (' ', True), ('  ', True), ('   ', False)):
            with self.subTest(indent):
                report = self.convert(f'```quizdown\n# Q\n1. [x] a\n2. [ ] b\n\n{indent}Because.\n```\n')[1]
                self.assertEqual('is now the explanation' in report, explanation)

    def test_line_breaks_and_tabs_in_code_stay(self):
        page, _ = self.convert('```quizdown\n\t# Q\n\tone  \n\ttwo\n\t~~~make\n\tall:\n\t\techo\tx\n\t~~~\n\t- [x] a\n\t- [ ] b\n```\n')
        self.assertIn('# Q\none  \ntwo\n~~~make\nall:\n\techo\tx\n~~~\n', page)

    def test_labels_are_unique_on_the_page_and_named_after_it(self):
        content = '```{python}\n#| label: matrices-2\n1\n```\n\n' + '```quizdown\n# A\n1. [x] a\n2. [ ] b\n# B\n1. [x] a\n2. [ ] b\n```\n\n' * 2
        page, _ = self.convert(content)
        labels = re.findall(r'^#\| label: (\S+)$', page, re.M)
        self.assertEqual(labels, ['matrices-2', 'matrices-1', 'matrices-3', 'matrices-4', 'matrices-5'])
        page, _ = self.convert(content, 'Chapter 1/index.qmd')
        self.assertIn('#| label: chapter-1-1\n', page)
        # A course that is converted in two goes, with new quizdown blocks in between, keeps the first labels.
        path = self.write('matrices.qmd', PAGE)
        self.run_on(path)
        first = path.read_text(encoding='utf-8')
        self.write('matrices.qmd', first + '\n\n```quizdown\n# New\n1. [x] a\n2. [ ] b\n```\n')
        self.run_on(path)
        self.assertEqual(path.read_text(encoding='utf-8'), first + '\n\n```{.choice-exercise}\n#| label: matrices-3\n# New\n1. [x] a\n2. [ ] b\n```\n')

    def test_labels_are_unique_in_the_whole_course(self):
        # A page can include a page of another folder, and students' answers are kept by label.
        question = '```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n'
        for name in ('one/_quiz.qmd', 'two/_quiz.qmd', 'one/tasks.qmd', 'two/tasks.qmd', 'two/index.qmd'):
            self.write(name, question)
        self.write('z.qmd', '```{.choice-exercise}\n#| label: tasks-2\nQ\n\n1. [x] a\n2. [ ] b\n```\n')
        self.run_on(self.root)
        labels = {str(p.relative_to(self.root).as_posix()): re.findall(r'^#\| label: (\S+)$', p.read_text(encoding='utf-8'), re.M) for p in self.root.rglob('*.qmd')}
        self.assertEqual(labels, {'one/_quiz.qmd': ['one-quiz-1'], 'two/_quiz.qmd': ['two-quiz-1'], 'one/tasks.qmd': ['tasks-1'], 'two/tasks.qmd': ['tasks-3'],
                                  'two/index.qmd': ['two-1'], 'z.qmd': ['tasks-2']})

    def test_indentation_inside_lists_and_divs_stays(self):
        page, _ = self.convert('''
            ::: {.callout-note}
            - An item

              ```quizdown
              # Q

              1. [x] a
                  > A note.
              2. [ ] b

              # R
              - [x] a
              - [ ] b
              ```

              More text.
            :::
        ''')
        self.assertEqual(page, text('''
            ::: {.callout-note}
            - An item

              ```{.choice-exercise}
              #| label: matrices-1
              # Q

              1. [x] a
                  > A note.
              2. [ ] b
              ```

              ```{.choice-exercise}
              #| label: matrices-2
              # R
              - [x] a
              - [ ] b
              ```

              More text.
            :::
        '''))

    def test_what_cannot_be_converted_is_left_and_named(self):
        for content, message in (('```quizdown\nno heading\n- [x] a\n```\n', r'matrices\.qmd:1: this quizdown block has no question'),
                                 ('Text\n\n```quizdown\n# Q\n1. [x] a\n2. [ ] b\n', r'matrices\.qmd:3: the quizdown block is not closed')):
            with self.subTest(content):
                page, report = self.convert(content)
                self.assertEqual(page, content)
                self.assertRegex(report, message)
                self.assertIn('matrices.qmd: 0 converted, 1 left', report)
        page, report = self.convert('```quizdown\n\nRead this first.\n\n- one\n\n- two\n\n\n# Q\n1. [x] a\n2. [ ] b\n```\n')
        self.assertTrue(page.startswith('Read this first.\n\n- one\n\n- two\n\n```{.choice-exercise}\n'), page)
        self.assertIn('text before the first question was moved above it', report)

    def test_the_text_behind_a_block_that_is_not_closed_stays(self):
        good, rest = '```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n', '\nBetween.\n\n```quizdown\n# R\n1. [x] a\n\n## The next section\n\nImportant text.\n'
        page, report = self.convert(good + rest)
        self.assertEqual(len(self.blocks(page)), 1)
        self.assertTrue(page.endswith(rest), page)
        self.assertIn('matrices.qmd: 1 converted, 1 left', report)

    def test_a_page_without_a_question_to_convert_is_not_touched(self):
        path = self.write('page.qmd', '~~~~ quizdown\nOnly text.\n~~~~\n')
        os.utime(path, (1, 1))
        self.assertIn('0 questions in 0 pages converted; 1 stay', self.run_on(path))
        self.assertEqual(path.stat().st_mtime, 1)

    def test_an_indented_heading_and_an_indented_list_and_a_second_line_with_hint(self):
        page, _ = self.convert('```quizdown\n # Q\n\nSee:\n\n    1. first\n    2. second\n\n1. [x] a\n2. [ ] b\n   > A comment,\n   > Hint: still the comment?\n\n # R\n1. [x] a\n2. [ ] b\n```\n')
        self.assertEqual(len(self.blocks(page)), 2, page)
        self.assertNotIn('order-exercise', page)
        self.assertIn('2. [ ] b\n   > A comment,\n   > Hint: still the comment?\n', page)

    def test_every_spelling_of_the_block_is_converted(self):
        for spelling in ('quizdown', '{quizdown}', '{.quizdown}', '{#one .quizdown}', ' { .quizdown }', '{.extra .quizdown}', '{.quizdown #one data-x="1"}'):
            with self.subTest(spelling):
                page, report = self.convert(f'```{spelling}\n# Q\n1. [x] a\n2. [ ] b\n```\n')
                self.assertEqual(len(self.blocks(page)), 1, page)
                self.assertIn('Now remove quizdown', report)
                self.assertEqual('(#one)' in report, '#one' in spelling)

    def test_a_block_that_the_script_does_not_read_is_named_and_counted(self):
        question, rest = '```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n\n', '# R\n1. [x] a\n'
        for other in ('> ```quizdown\n> # R\n> 1. [x] a\n> ```\n', '- ~~~ {.quizdown}\n  # R\n  ~~~\n',
                      '1. ```quizdown\n   # R\n   1. [x] a\n   ```\n', 'Term\n\n:   2) ```{.quizdown}\n    # R\n    ```\n', f'<div class="big quizdown">\n{rest}</div>\n'):
            with self.subTest(other):
                page, report = self.convert(question + other)
                self.assertTrue(page.endswith(other), page)
                self.assertRegex(report, r'matrices\.qmd:[79]: a quizdown block that this script does not read')
                self.assertIn('matrices.qmd: 1 converted, 1 left', report)
                self.assertNotIn('Now remove', report)
        for example in ('````md\n> ```quizdown\n````\n', '```{.quizdown-solution}\nx\n```\n', 'Write quizdown.\n', '<div class="no-quizdown">x</div>\n'):
            with self.subTest(example):
                self.assertIn('Now remove quizdown', self.convert(question + example)[1])

    def test_a_notebook_with_quizdown_is_named(self):
        self.write('a.qmd', '```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n')
        self.write('plain.ipynb', '{"cells": []}')
        notebook = self.write('old.ipynb', '{"cells": [{"source": ["```quizdown\\n"]}]}')
        before, report = notebook.read_bytes(), self.run_on(self.root)
        self.assertRegex(report, r'old\.ipynb: a notebook with quizdown, left as it is')
        self.assertNotIn('plain.ipynb', report)
        self.assertNotIn('Now remove', report)
        self.assertEqual(notebook.read_bytes(), before)

    def test_an_option_without_a_box_is_a_wrong_option(self):
        page, report = self.convert('''
            ```quizdown
            # Which are fruits?
            - stone
              > No.
            - [x] apple
            - car

            - [x] pear

            Think of:
            - trees

            # Capital?

            1. [x] Oslo
            2. Bergen
                - in the west

            # Read
            - one
            - two

            - [x] a
            - [ ] b
            ```
        ''')
        self.assertIn('- [ ] stone\n  > No.\n- [x] apple\n- [ ] car\n\n- [x] pear\n\nThink of:\n\n- trees\n', page)
        self.assertIn('1. [x] Oslo\n2. [ ] Bergen\n    - in the west\n', page)
        self.assertIn('Read\n\n- one\n- two\n\n- [x] a', page, 'a list of the question stays')
        self.assertEqual(report.count('an option without a box is now a wrong option'), 2)

    def test_a_list_directly_under_text_becomes_one_for_quarto_in_every_part(self):
        page, _ = self.convert('''
            ```quizdown
            # Q
            > Think of:
            > - the factor
            > - the sign

            1. [ ] a
                > Remember:
                > 1. multiply
                > 2. add
            2. [x] b
            > Hint: these
            > * one

            It was in
            1984. That is
            this:
            - here
            ```
        ''')
        self.assertIn('> Think of:\n>\n> - the factor\n> - the sign\n', page)
        self.assertIn('    > Remember:\n    >\n    > 1. multiply\n    > 2. add\n', page)
        self.assertIn('> Hint: these\n>\n> * one\n\n1. [ ] a', page)
        self.assertTrue(page.endswith('It was in\n1984. That is\nthis:\n\n- here\n```\n'), page)

    def test_text_that_quarto_reads_differently_is_named(self):
        for text, named in (('`a &lt; b`', '`&lt;`'), ('$a &amp; b$ and $$\n\\R\n$$', '`&amp;`, `\\R`'), ('git commit --amend', '`--`'), ('the file C:\\new', '`\\new`'),
                            ('$ x^2 $', '`$ x^2 $`'), ('\n~~~\nif (a &gt; b)\n~~~\n', '`&gt;`')):
            with self.subTest(text):
                self.assertIn('matrices.qmd:2 (now matrices-1): Quarto reads this in another way than quizdown, so look at the built page: ' + named + '.\n',
                              self.convert(f'```quizdown\n# Q {text}\n\n1. [x] a\n2. [ ] b\n```\n')[1])
        for text in ('a &lt; b', '`git --amend` $\\Rightarrow$ a - b --- c <!-- x -->', '\n| a | b |\n|---|--|\n', '$\\frac{1}{2}$, 5 $'):
            with self.subTest(text):
                self.assertNotIn('Quarto reads', self.convert(f'```quizdown\n# Q {text}\n\n1. [x] a\n2. [ ] b\n```\n')[1])

    def test_a_page_that_cannot_be_written_stays_and_the_others_are_converted(self):
        question = '```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n'
        for name in ('a.qmd', 'b.qmd', 'c.qmd'):
            self.write(name, question)
        replace, half = os.replace, lambda source, target: (_ for _ in ()).throw(PermissionError(13, 'Permission denied')) if Path(target).name == 'b.qmd' else replace(source, target)
        with unittest.mock.patch.object(converter.os, 'replace', half):
            report = self.run_on(self.root)
        self.assertRegex(report, r'b\.qmd: cannot be written \(Permission denied\), left as it is')
        self.assertIn('2 questions in 2 pages converted; 1 stay in quizdown blocks.', report)
        self.assertNotIn('Now remove', report)
        self.assertEqual((self.root / 'b.qmd').read_text(encoding='utf-8'), question)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ['a.qmd', 'b.qmd', 'c.qmd'], 'no spare file is left')
        (self.root / 'a.qmd.new').write_text('mine')
        converter.save(self.root / 'a.qmd', 'text')
        self.assertEqual([(self.root / name).read_text() for name in ('a.qmd', 'a.qmd.new')], ['text', 'mine'], 'a file of the course stays')

    @unittest.skipIf(os.name == 'nt', 'links and file modes')
    def test_a_link_stays_a_link_and_the_file_keeps_its_mode(self):
        page = self.write('real/page.qmd', '```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n')
        page.chmod(0o664)
        link = self.root / 'link.qmd'
        link.symlink_to(page)
        self.run_on(link)
        self.assertTrue(link.is_symlink())
        self.assertIn('{.choice-exercise}', page.read_text(encoding='utf-8'))
        self.assertEqual(page.stat().st_mode & 0o777, 0o664)

    def test_a_report_in_an_old_encoding_shows_the_number_of_a_letter(self):
        self.write('λ.qmd', '```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n')
        run = subprocess.run([sys.executable, str(EXTENSION / 'convert-quizdown.py'), str(self.root), '--write'], capture_output=True, env={**os.environ, 'PYTHONIOENCODING': 'cp1252'})
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn(rb'\u03bb.qmd: 1 converted, 0 left', run.stdout)

    def test_what_the_author_has_to_correct_is_named(self):
        page, report = self.convert('Text\n\n```quizdown\n# Q\n1. [x] a\n2. [x] b\n3. [ ] c\n\n# R\n- [x] a\n- [x] b\n```\n')
        self.assertEqual(report.count('several right options'), 1, 'bullets can have several')
        self.assertRegex(report, r'matrices\.qmd:4 \(now matrices-1\): a numbered list with several right options\. Mark one, or write - in place of the numbers')
        self.assertIn('1. [x] a\n2. [x] b\n3. [ ] c\n', page, 'only the author knows which one is right')
        page, report = self.convert('```{.quizdown #my-quiz}\n# Q\n1. [x] a\n2. [ ] b\n```\n\n```{.quizdown}\n# R\n1. [x] a\n2. [ ] b\n```\n')
        self.assertRegex(report, r'matrices\.qmd:1: the id of the block \(#my-quiz\) was dropped\.')
        self.assertEqual(report.count('was dropped'), 1)
        self.assertNotIn('my-quiz', page)

    def test_a_question_in_a_comment_stays_in_the_comment(self):
        page, _ = self.convert('```quizdown\n<!-- before\n# Old\n1. [x] c\n-->\n# Q `<!--`\n1. [x] a\n2. [ ] b\n```\n')
        self.assertTrue(page.startswith('<!-- before\n# Old\n1. [x] c\n-->\n\n```{.choice-exercise}\n'), page)
        self.assertEqual(len(self.blocks(page)), 1, page)
        page, _ = self.convert('```quizdown\n# Q\n1. [x] a\n2. [ ] b\n\n<!--\n# Old\n1. [x] c\n2. [ ] d\n-->\n```\n')
        self.assertEqual(len(self.blocks(page)), 1, page)

    def test_folders_are_searched_for_pages_but_not_for_built_or_installed_files(self):
        question = '```quizdown\n# Q\n1. [x] a\n2. [ ] b\n```\n'
        for name in ('a.qmd', 'sub/b.Rmd', 'sub/c.md', 'd.txt', '_site/e.qmd', '_extensions/x/f.md', 'sub/_freeze/g.md', '.quarto/h.md', 'node_modules/i.md'):
            self.write(name, question)
        self.assertIn('3 questions in 3 pages converted.', self.run_on(self.root))
        changed = {str(p.relative_to(self.root).as_posix()) for p in self.root.rglob('*') if p.is_file() and p.read_text(encoding='utf-8') != question}
        self.assertEqual(changed, {'a.qmd', 'sub/b.Rmd', 'sub/c.md'})
        with self.assertRaisesRegex(SystemExit, 'missing.qmd does not exist'):
            self.run_on(self.root / 'missing.qmd')

    def read(self, page, order=False):
        """What question.lua finds in the blocks of a converted page."""
        blocks = [body for _, body in self.blocks(page)]
        script = self.write('read.lua', '''
            local questions = dofile(arg[1])
            local out = {}
            for _, name in ipairs({table.unpack(arg, 2)}) do
              local file = assert(io.open(name))
              local question = questions.read((file:read("a"):gsub("#| label: [^\\n]*\\n", "")), ORDER)
              file:close()
              local options, notes = {}, {}
              for i, option in ipairs(question.options) do
                options[i] = (option.correct and "+" or "-") .. option.text
                notes[i] = option.note or ""
              end
              out[#out + 1] = {stem = question.stem, multiple = question.multiple, options = options, notes = notes,
                hints = question.hints, problems = #question.problems, warnings = #question.warnings}
            end
            print(pandoc.json.encode(out))
        '''.replace('ORDER', str(order).lower()))
        files = [self.write(f'block-{i}.txt', body) for i, body in enumerate(blocks)]
        result = subprocess.run([QUARTO, 'pandoc', 'lua', script, EXTENSION / 'question.lua', *files], capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        return [dict(question, hints=list(question['hints'])) for question in json.loads(result.stdout)]  # Lua writes an empty list as {}

    @unittest.skipUnless(QUARTO, 'Quarto required')
    def test_question_lua_reads_the_converted_questions_as_quizdown_did(self):
        page, _ = self.convert(PAGE.replace('3. [ ] a rotation', '3. [ ] a rotation\n    > Hint: which has determinant 0?'))
        self.assertEqual(self.read(page), [
            {'stem': '# Which matrix is singular?', 'multiple': False, 'options': ['-the identity matrix', '+the zero matrix', '-a rotation'],
             'notes': ['Its determinant is 1.', '', ''], 'hints': ['Look at the columns.', 'Hint: which has determinant 0?'], 'problems': 0, 'warnings': 0},
            {'stem': '# Which numbers are prime?\nRead:\n\n- only divisors 1 and itself\n- greater than 1', 'multiple': True, 'options': ['+2', '+3', '-`4`'],
             'notes': ['', '', ''], 'hints': [], 'problems': 0, 'warnings': 0}])

    @unittest.skipUnless(QUARTO, 'Quarto required')
    def test_question_lua_reads_a_converted_ordering(self):
        page, _ = self.convert('```quizdown\n# Order\n\n1. one\n   > Why?\n2. two\n3. three\n   > Hint: count.\n\nBecause.\n```\n')
        [question] = self.read(page, order=True)
        self.assertEqual(question, {'stem': '# Order', 'multiple': False, 'options': ['+one', '+two', '+three'], 'notes': ['', '', ''],
                                    'hints': ['Hint: count.'], 'problems': 0, 'warnings': 0})

    @unittest.skipUnless(QUARTO, 'Quarto required')
    def test_a_moved_hint_is_one_for_question_lua_too(self):
        page, _ = self.convert('```quizdown\n# Q\n1. [ ] a\n\n> its note\n\n2. [x] b\n    > Hint: think.\n```\n')
        [question] = self.read(page)
        self.assertEqual([question['notes'], question['hints'], question['problems']], [['its note', ''], ['Hint: think.'], 0])


if __name__ == '__main__':
    unittest.main()
