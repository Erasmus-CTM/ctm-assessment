"""publish-pages.py writes only its own part of gh-pages, and never rewrites history."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tools' / 'ci' / 'publish-pages.py'


def git(cwd, *args):
    return subprocess.run(['git', *args], cwd=cwd, check=True, text=True, capture_output=True).stdout.strip()


class Publish(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='ctm-pub-')
        self.base = Path(self.tmp.name)
        self.remote = self.base / 'remote.git'
        subprocess.run(['git', 'init', '-q', '--bare', str(self.remote)], check=True)
        self.n = 0

    def tearDown(self):
        self.tmp.cleanup()

    def source(self, **files):
        self.n += 1
        folder = self.base / ('src%d' % self.n)
        for name, text in files.items():
            path = folder / name.replace('__', '/')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
        return folder

    def publish(self, *args, check=True):
        done = subprocess.run([sys.executable, str(SCRIPT), '--remote', str(self.remote), '--workdir', str(self.base / 'w'), *args], text=True, capture_output=True)
        if check and done.returncode:
            raise AssertionError(done.stdout + done.stderr)
        return done

    def files(self):
        return set(git(self.remote, 'ls-tree', '-r', '--name-only', 'gh-pages').splitlines())

    def test_docs_refuse_to_create_the_branch(self):
        done = self.publish('docs', '--source', str(self.source(**{'index.html': 'x'})), check=False)
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(git(self.remote, 'branch', '--list').strip(), '')

    def test_the_parts_do_not_touch_each_other(self):
        self.publish('root', '--source', str(self.source(**{'index.html': 'site', 'ctm-assessment.zip': 'z', 'x__a.html': 'a'})))
        self.publish('docs', '--source', str(self.source(**{'index.html': 'docs'})))
        self.publish('preview', '--pr', '7', '--source', str(self.source(**{'index.html': 'p7'})))
        self.publish('runtime', '--name', 'maxima-runtime-v4', '--source', str(self.source(**{'a.wasm': 'w'})))
        # the examples workflow runs again with fewer files: its own files go, the others stay
        self.publish('root', '--source', str(self.source(**{'index.html': 'site2'})))
        found = self.files()
        self.assertEqual(found - {'.nojekyll'}, {'.ctm-gh-pages', 'index.html', 'docs/index.html', 'preview/pr-7/index.html', 'runtime/maxima-runtime-v4/a.wasm'})

    def test_a_preview_is_deleted_and_only_that_one(self):
        self.publish('root', '--source', str(self.source(**{'index.html': 'site'})))
        for number in ('1', '2'):
            self.publish('preview', '--pr', number, '--source', str(self.source(**{'index.html': number})))
        self.publish('preview', '--pr', '1', '--delete')
        self.assertIn('preview/pr-2/index.html', self.files())
        self.assertNotIn('preview/pr-1/index.html', self.files())

    def test_history_only_grows(self):
        self.publish('root', '--source', str(self.source(**{'index.html': 'a'})))
        first = git(self.remote, 'rev-parse', 'gh-pages')
        self.publish('docs', '--source', str(self.source(**{'index.html': 'b'})))
        self.assertEqual(git(self.remote, 'merge-base', first, 'gh-pages'), first)
        self.assertEqual(git(self.remote, 'rev-list', '--count', 'gh-pages'), '2')

    def test_a_refused_push_is_done_again(self):
        self.publish('root', '--source', str(self.source(**{'index.html': 'a'})))
        # the remote refuses the first push, as it does when another writer was faster
        hook = self.remote / 'hooks' / 'pre-receive'
        counter = self.base / 'count'
        hook.write_text('#!/bin/sh\nif [ ! -e %s ]; then touch %s; echo busy >&2; exit 1; fi\nexit 0\n' % (counter, counter))
        hook.chmod(0o755)
        done = self.publish('docs', '--source', str(self.source(**{'index.html': 'docs'})))
        self.assertIn('Push refused (attempt 1', done.stdout)
        self.assertIn('docs/index.html', self.files())
        self.assertEqual(git(self.remote, 'rev-list', '--count', 'gh-pages'), '2')

    def test_the_script_never_forces_or_rewrites(self):
        text = SCRIPT.read_text(encoding='utf-8')
        code = '\n'.join(line for line in text.splitlines() if not line.lstrip().startswith(('#', '"""')) and 'Normal pushes only' not in line)
        for word in ("'--force'", "'-f'", "'--amend'", "'rebase'", "'reset'", "force-with-lease", "'+refs"):
            self.assertNotIn(word, code)


if __name__ == '__main__':
    unittest.main()
