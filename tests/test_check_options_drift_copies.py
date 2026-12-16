"""tools/ci/check-options-drift-copies.py: the copies of options_drift.py have to be identical."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('check_options_drift_copies', ROOT / 'tools/ci/check-options-drift-copies.py')
copies = importlib.util.module_from_spec(spec)
spec.loader.exec_module(copies)

PACKAGED = {name: {'repository': 'Erasmus-CTM/' + name, 'commit': '1' * 40} for name in copies.COMPONENTS}


class OptionsDriftCopies(unittest.TestCase):
    def test_identical_copies_are_reported_as_such(self):
        found = copies.collect(PACKAGED, lambda repository, commit, path: b'same\n', root=ROOT)
        local = (ROOT / copies.LOCAL[1]).read_bytes()
        self.assertEqual(set(found), {*copies.COMPONENTS, 'ctm-assessment'})
        self.assertEqual(copies.problems({name: local for name in found}), [])

    def test_a_copy_that_differs_by_one_byte_is_reported_by_name(self):
        found = {name: b'def check():\n    pass\n' for name in (*copies.COMPONENTS, 'ctm-assessment')}
        found['py-exercise'] = b'def check():\n    pass \n'
        messages = copies.problems(found)
        self.assertEqual(len(messages), 1, messages)
        self.assertTrue(messages[0].startswith('py-exercise: '), messages)

    def test_the_copies_that_differ_are_the_ones_named_whichever_is_listed_first(self):
        names = (*copies.COMPONENTS, 'ctm-assessment')
        for odd in names:
            found = {name: b'same\n' for name in names}
            found[odd] = b'other\n'
            messages = copies.problems(found)
            self.assertEqual(len(messages), 1, messages)
            self.assertTrue(messages[0].startswith(odd + ': '), messages)
        found = {name: b'same\n' for name in names}
        found['ctm-libs'], found['ctm-stack'] = b'one\n', b'two\n'
        self.assertEqual(sorted(m.split(':')[0] for m in copies.problems(found)), ['ctm-libs', 'ctm-stack'])

    def test_a_copy_that_cannot_be_read_is_an_error(self):
        found = {name: b'x' for name in (*copies.COMPONENTS, 'ctm-assessment')}
        found['ctm-stack'] = None
        self.assertEqual(copies.problems(found), ['ctm-stack: the copy cannot be read'])

    def test_this_repository_keeps_the_copy_the_script_reads(self):
        found = copies.collect({}, lambda *args: None, root=ROOT)
        self.assertIsNotNone(found['ctm-assessment'])
        self.assertIn('def compare(', found['ctm-assessment'].decode())

    def test_the_pins_decide_which_commit_is_read(self):
        asked = []
        copies.collect(PACKAGED, lambda repository, commit, path: asked.append((repository, commit, path)), root=ROOT)
        self.assertEqual(asked, [('Erasmus-CTM/' + name, '1' * 40, 'scripts/options_drift.py') for name in copies.COMPONENTS])


if __name__ == '__main__':
    unittest.main()
