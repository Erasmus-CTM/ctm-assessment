"""A pin change in a mixed file requires an explicit grading review."""
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest

builder = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/setup-feedback-integration.py'))


class GradingReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.manifest = self.root / 'ctm-assessment' / 'grading.json'
        self.manifest.parent.mkdir()
        self.revisions = {}
        self.records = {}
        for name in builder['MIXED_FILES']:
            self.revisions[name.split('/')[0]] = {'pinned': True}
            file = self.root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b'old\r\n')
            digest = hashlib.sha1(b'old\n').hexdigest()
            self.records[name] = {'content': digest, 'grading': digest}

    def check(self):
        self.manifest.write_text(json.dumps(self.records), encoding='utf-8')
        builder['check_grading'](self.root, self.revisions)

    def test_review_required_for_each_changed_pin(self):
        self.check()
        for name, record in self.records.items():
            with self.subTest(file=name):
                file = self.root / name
                file.write_bytes(b'changed')
                content = hashlib.sha1(file.read_bytes()).hexdigest()
                with self.assertRaisesRegex(SystemExit, name + '  ' + content):
                    self.check()
                record['content'] = content
                self.check()  # presentation only
                record['grading'] = content
                self.check()  # new grader

    def test_override_does_not_excuse_other_pins(self):
        self.revisions['py-exercise']['pinned'] = False
        (self.root / 'py-exercise/py-exercise.js').write_bytes(b'local')
        self.check()
        (self.root / 'math-exercise/math-exercise.js').write_bytes(b'changed')
        with self.assertRaisesRegex(SystemExit, 'math-exercise.js'):
            self.check()

    def test_missing_or_malformed_review_names_the_file(self):
        name = 'math-exercise/math-exercise.lua'
        self.records[name]['grading'] = ''
        with self.assertRaisesRegex(SystemExit, name):
            self.check()
        del self.records[name]
        with self.assertRaisesRegex(SystemExit, name):
            self.check()
