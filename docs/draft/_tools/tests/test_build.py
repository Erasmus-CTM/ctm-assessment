"""The build fails on warnings, except the ones the allow-list names."""
import sys
import unittest

import yaml

from helpers import TOOLS

sys.path.insert(0, str(TOOLS))
import build  # noqa: E402

LOG = '''
[1/2] feedback/without-ai-demo.qmd
WARN: AI feedback is off for this build, so the activity shows no feedback.

[2/2] math/index.qmd
\x1b[33mWARN: Unknown option `colour` in a math-exercise block.\x1b[0m
  It was ignored.
(W) another message
'''


class Warnings(unittest.TestCase):
    def test_warnings_are_found_with_their_page_and_continued_lines(self):
        found = build.parse_warnings(LOG)
        self.assertEqual(len(found), 3)
        self.assertEqual(found[0][0], 'feedback/without-ai-demo.qmd')
        self.assertEqual(found[1][0], 'math/index.qmd')
        self.assertIn('It was ignored.', found[1][1])

    def test_only_the_named_page_and_text_are_allowed(self):
        allowed = build.load_allowed()
        left = build.unallowed(build.parse_warnings(LOG), allowed)
        self.assertEqual([page for page, _ in left], ['math/index.qmd', 'math/index.qmd'])

    def test_the_allowed_message_on_another_page_still_fails(self):
        allowed = build.load_allowed()
        text = 'WARN: AI feedback is off for this build, so nothing shows.'
        self.assertEqual(len(build.unallowed([('pages/embed.qmd', text)], allowed)), 1)

    def test_the_allow_list_has_one_narrow_entry_with_a_reason(self):
        data = yaml.safe_load((TOOLS / 'allowed-warnings.yml').read_text(encoding='utf-8'))['allowed']
        self.assertEqual([e['page'] for e in data], ['feedback/without-ai-demo.qmd'])
        self.assertTrue(all(e['reason'] and e['contains'] for e in data))


if __name__ == '__main__':
    unittest.main()
