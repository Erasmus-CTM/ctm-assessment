"""tools/ci/review-dependencies.py, the one copy every CTM repository's CI uses."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'tools/ci/review-dependencies.py'
SHA = {'ctm-libs': '1' * 40, 'ctm-checkers': '2' * 40}


class ReviewDependencies(unittest.TestCase):
    def run_script(self, message, ref='refs/pull/1/merge', locale=None):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / 'repo'
            subprocess.run(['git', 'init', '-q', str(repo)], check=True)
            subprocess.run(['git', '-C', str(repo), '-c', 'user.name=t', '-c', 'user.email=t@example.org',
                            'commit', '-q', '--allow-empty', '-m', message], check=True)
            env_file, output_file = Path(temp) / 'env', Path(temp) / 'output'
            env = dict(os.environ, GITHUB_ENV=str(env_file), GITHUB_OUTPUT=str(output_file), GITHUB_REF=ref)
            env.pop('REVIEW_COMMIT', None)
            result = subprocess.run([sys.executable, str(SCRIPT)], cwd=repo, env=dict(env, **(locale or {})),
                                    capture_output=True, encoding='utf-8', errors='replace')
            written = env_file.read_text(encoding='utf-8') if env_file.exists() else ''
            outputs = output_file.read_text(encoding='utf-8') if output_file.exists() else ''
            return result, written, outputs

    def test_a_trailer_names_dependency_commits_including_ctm_checkers(self):
        result, env, outputs = self.run_script('Change\n\nCTM-Review-Refs: ' + json.dumps(SHA))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(env.split('=', 1)[1]), SHA)
        self.assertIn('ctm-checkers=' + SHA['ctm-checkers'], outputs)

    def test_the_old_name_ai_feedback_is_refused(self):
        # Accepted until CTM Assessment 0.13 (L8).
        result, _, _ = self.run_script('Change\n\nCTM-Review-Refs: {"ai-feedback": "%s"}' % SHA['ctm-libs'])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('known dependencies', result.stderr)

    def test_a_commit_message_with_characters_outside_the_code_page_is_read(self):
        # Windows reads a program's output with its code page unless told otherwise; the C locale stands in for it here.
        result, env, _ = self.run_script('Rett \u201dsitat\u201d i \u00d8ving\n\nCTM-Review-Refs: ' + json.dumps(SHA),
                                         locale={'LC_ALL': 'C', 'PYTHONUTF8': '0', 'PYTHONCOERCECLOCALE': '0'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(env.split('=', 1)[1]), SHA)

    def test_main_ignores_the_trailer(self):
        result, env, _ = self.run_script('Change\n\nCTM-Review-Refs: ' + json.dumps(SHA), ref='refs/heads/main')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(env.split('=', 1)[1]), {})

    def test_unknown_names_and_short_shas_stop(self):
        for refs in ({'stack-sympy': '3' * 40}, {'ctm-libs': 'abc1234'}):
            with self.subTest(refs=refs):
                result, _, _ = self.run_script('Change\n\nCTM-Review-Refs: ' + json.dumps(refs))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Review refs must map known dependencies to full commit SHAs', result.stderr)


if __name__ == '__main__':
    unittest.main()
