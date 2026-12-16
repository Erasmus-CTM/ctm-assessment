"""The exam guides tell IT to give every candidate a fresh browser profile: answers are saved in the browser."""
import re
import unittest
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / 'docs'


def it_text():
    """The paragraph that the release workflow copies into the ZIP as README-IT.txt."""
    text = (DOCS / 'exam-site-zip.md').read_text(encoding='utf-8')
    return text.split('<!-- IT -->\n', 1)[1].split('\n<!-- /IT -->', 1)[0]


def flat(text):
    return re.sub(r'\s+', ' ', text)


class FreshProfilePerCandidate(unittest.TestCase):
    def test_the_it_text_in_the_zip_says_every_candidate_needs_a_fresh_browser_profile(self):
        text = flat(it_text())
        for needed in ('fresh browser profile', 'under their own name', 'wiped', 'saved answers'):
            self.assertIn(needed, text)
        self.assertRegex(text, r'second sees the first one.s code and answers')

    def test_the_it_text_does_not_allow_reusing_a_profile_between_candidates(self):
        text = flat(it_text()).lower()
        self.assertNotIn('stay in that browser', text)
        for sentence in re.split(r'(?<=\.) ', text):
            if 'clear' in sentence and 'browsing data' in sentence:
                self.assertIn('during a candidate', sentence, sentence)

    def test_the_seb_guide_says_it_and_tells_it_to_check_it(self):
        text = flat((DOCS / 'exam-seb.md').read_text(encoding='utf-8'))
        self.assertIn('Every candidate starts with a fresh browser profile', text)
        self.assertIn('One candidate, one fresh browser profile', text)
        self.assertIn("none of the previous candidate's code or answers is shown", text)

    def test_the_seb_guide_no_longer_says_to_keep_browsing_data_after_the_first_load(self):
        text = flat((DOCS / 'exam-seb.md').read_text(encoding='utf-8'))
        self.assertNotIn('after the first load of the day', text)
        for sentence in re.split(r'(?<=[.|]) ', text):
            if re.search(r'clear browsing data', sentence, re.I):
                self.assertIn('during a candidate', sentence, sentence)

    def test_shared_ipads_get_a_way_to_clear_the_data_between_candidates(self):
        for name, text in (('exam-seb.md', flat((DOCS / 'exam-seb.md').read_text(encoding='utf-8'))),
                           ('exam-server.md', flat((DOCS / 'exam-server.md').read_text(encoding='utf-8'))),
                           ('README-IT.txt', flat(it_text()))):
            with self.subTest(name):
                self.assertIn('shared iPad', text)
                self.assertRegex(text, r'clear-session setting|clears the browser session')
                self.assertIn('device reset' if name != 'exam-seb.md' else 'resetting the device', text)

    def test_the_zip_guide_says_it_in_its_own_words_too(self):
        text = flat((DOCS / 'exam-site-zip.md').read_text(encoding='utf-8').split('<!-- IT -->', 1)[0])
        self.assertIn('every candidate must start with a fresh browser profile', text)


if __name__ == '__main__':
    unittest.main()
