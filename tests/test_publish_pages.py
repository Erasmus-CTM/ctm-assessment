"""publish-pages.py writes only its own part of gh-pages, and never rewrites history."""
import contextlib
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tools' / 'ci' / 'publish-pages.py'


ROOT_FILES = {'index.html': 'site', 'ctm-assessment.zip': 'z', 'ctm-assessment.tar.gz': 't', 'resolved-repos.json': '{}'}


def load_script():
    spec = importlib.util.spec_from_file_location('publish_pages', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(cwd, *args):
    return subprocess.run(['git', *args], cwd=cwd, check=True, text=True, capture_output=True).stdout.strip()


def package_files(extra=None, wasm='w', salt=1):
    """The files of a small staged package whose package.json lists them with their hashes."""
    spec = {'salt': salt, 'runtimeAssets': [{'path': 'a.wasm', 'sha256': hashlib.sha256(wasm.encode()).hexdigest()}],
            'stackFiles': [{'path': 'b/c.mac', 'sha256': hashlib.sha256(b'm').hexdigest()}]}
    return {'package.json': json.dumps(spec), 'runtime__a.wasm': wasm, 'stack__b__c.mac': 'm', **(extra or {})}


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
        done = subprocess.run([sys.executable, str(SCRIPT), '--remote', str(self.remote), '--workdir', str(self.base / 'w'), '--backoff', '0', *args], text=True, capture_output=True)
        if check and done.returncode:
            raise AssertionError(done.stdout + done.stderr)
        return done

    def files(self):
        return set(git(self.remote, 'ls-tree', '-r', '--name-only', 'gh-pages').splitlines())

    def root(self, **extra):
        return self.publish('root', '--source', str(self.source(**{**ROOT_FILES, **extra})))

    def test_docs_do_not_create_the_branch_and_say_so_without_failing(self):
        done = self.publish('docs', '--source', str(self.source(**{'index.html': 'x'})))
        self.assertEqual(done.returncode, 0)
        self.assertIn('gh-pages does not exist yet', done.stdout)
        self.assertEqual(git(self.remote, 'branch', '--list').strip(), '')

    def test_a_preview_and_its_removal_before_the_branch_exists_are_not_errors(self):
        for args in (('preview', '--pr', '3', '--source', str(self.source(**{'index.html': 'x'}))), ('preview', '--pr', '3', '--delete'),
                     ('runtime', '--source', str(self.source(**package_files())))):
            done = self.publish(*args)
            self.assertIn('gh-pages does not exist yet', done.stdout)
        self.assertEqual(git(self.remote, 'branch', '--list').strip(), '')

    def test_the_root_refuses_a_source_without_the_install_files(self):
        for missing in ROOT_FILES:
            files = {k: v for k, v in ROOT_FILES.items() if k != missing}
            done = self.publish('root', '--source', str(self.source(**files)), check=False)
            self.assertNotEqual(done.returncode, 0, missing)
            self.assertIn(missing, done.stderr)
            self.assertEqual(git(self.remote, 'branch', '--list').strip(), '', missing)

    def test_the_root_refuses_to_delete_the_install_files_of_a_live_branch(self):
        self.root()
        done = self.publish('root', '--source', str(self.source(**{'index.html': 'only'})), check=False)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('ctm-assessment.zip', self.files())

    def test_the_arguments_are_checked(self):
        self.root()
        src = str(self.source(**{'index.html': 'x'}))
        for number in ('1x', '', '-1', '\u0663', '1/../2', ' 1'):
            done = self.publish('preview', '--pr', number, '--source', src, check=False)
            self.assertNotEqual(done.returncode, 0, repr(number))
        package = str(self.source(**package_files()))
        for name in ('..', '.', '../x', 'a/b', 'a b', '.hidden', ''):
            if not name:
                continue
            done = self.publish('runtime', '--name', name, '--source', package, check=False)
            self.assertNotEqual(done.returncode, 0, repr(name))
        self.assertEqual(self.files() - {'.nojekyll'}, {'.ctm-gh-pages', *ROOT_FILES})

    def test_the_parts_do_not_touch_each_other(self):
        self.root(**{'x__a.html': 'a'})
        self.publish('docs', '--source', str(self.source(**{'index.html': 'docs'})))
        self.publish('preview', '--pr', '7', '--source', str(self.source(**{'index.html': 'p7'})))
        self.publish('runtime', '--source', str(self.source(**package_files())))
        # the examples workflow runs again with fewer files: its own files go, the others stay
        self.root(**{'index.html': 'site2'})
        found = self.files()
        name = 'maxima-' + hashlib.sha256(package_files()['package.json'].encode()).hexdigest()[:16]
        self.assertEqual(found - {'.nojekyll'}, {'.ctm-gh-pages', *ROOT_FILES, 'docs/index.html', 'preview/pr-7/index.html', 'runtime/%s/package.json' % name,
                                                 'runtime/%s/runtime/a.wasm' % name, 'runtime/%s/stack/b/c.mac' % name})

    def test_a_preview_is_deleted_and_only_that_one(self):
        self.root()
        for number in ('1', '2'):
            self.publish('preview', '--pr', number, '--source', str(self.source(**{'index.html': number})))
        self.publish('preview', '--pr', '1', '--delete')
        self.assertIn('preview/pr-2/index.html', self.files())
        self.assertNotIn('preview/pr-1/index.html', self.files())

    def test_history_only_grows(self):
        self.root()
        first = git(self.remote, 'rev-parse', 'gh-pages')
        self.publish('docs', '--source', str(self.source(**{'index.html': 'b'})))
        self.assertEqual(git(self.remote, 'merge-base', first, 'gh-pages'), first)
        self.assertEqual(git(self.remote, 'rev-list', '--count', 'gh-pages'), '2')

    def test_a_refused_push_is_done_again_with_a_fresh_tip(self):
        self.root()
        module = load_script()
        rival = self.base / 'rival'
        subprocess.run(['git', 'clone', '-q', '-b', 'gh-pages', str(self.remote), str(rival)], check=True, capture_output=True)
        real_apply, state = module.apply, {'calls': 0}

        def racing_apply(args, tree):
            state['calls'] += 1
            if state['calls'] == 1:  # another writer pushes after our fetch and before our push
                (rival / 'other.txt').write_text('x', encoding='utf-8')
                git(rival, 'add', '-A')
                git(rival, '-c', 'user.name=r', '-c', 'user.email=r@example.org', 'commit', '-q', '-m', 'rival')
                git(rival, 'push', '-q', 'origin', 'HEAD:gh-pages')
            return real_apply(args, tree)
        slept = []
        args = module.parser().parse_args(['--remote', str(self.remote), '--workdir', str(self.base / 'w2'), '--backoff', '4',
                                           'docs', '--source', str(self.source(**{'index.html': 'docs'}))])
        with mock.patch.object(module, 'apply', racing_apply), mock.patch.object(module.time, 'sleep', slept.append), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.run(args), 0)
        self.assertEqual(state['calls'], 2)
        self.assertEqual(len(slept), 1)
        self.assertLessEqual(slept[0], 4)
        self.assertLessEqual({'docs/index.html', 'other.txt'}, self.files())
        self.assertEqual(git(self.remote, 'rev-list', '--count', 'gh-pages'), '3')

    def test_the_wait_between_attempts_is_random_and_grows(self):
        module = load_script()
        for attempt, bound in ((1, 2.0), (2, 4.0), (3, 8.0), (4, 16.0)):
            slept = []
            with mock.patch.object(module.time, 'sleep', slept.append), contextlib.redirect_stdout(io.StringIO()):
                for _ in range(40):
                    module.wait_before_retry(attempt, 2.0)
            self.assertLessEqual(max(slept), bound, attempt)
            self.assertGreater(len(set(slept)), 20, 'jitter: the waits differ')

    def test_only_a_lost_race_is_retried(self):
        self.root()
        hook = self.remote / 'hooks' / 'pre-receive'
        hook.write_text('#!/bin/sh\necho "no thanks" >&2\nexit 1\n')
        hook.chmod(0o755)
        done = self.publish('docs', '--source', str(self.source(**{'index.html': 'docs'})), check=False)
        self.assertNotEqual(done.returncode, 0)
        self.assertNotIn('Push refused (attempt', done.stdout)
        self.assertIn('other than a lost race', done.stderr)

    def test_the_publisher_fetches_one_commit_not_the_history(self):
        text = SCRIPT.read_text(encoding='utf-8')
        self.assertIn("'--depth=1'", text)

    def test_the_runtime_folder_is_named_by_the_hash_of_package_json(self):
        module = load_script()
        package = self.source(**package_files())
        self.assertEqual(module.runtime_name(package), 'maxima-' + hashlib.sha256(package_files()['package.json'].encode()).hexdigest()[:16])
        self.root()
        self.publish('runtime', '--source', str(package))
        self.assertIn('runtime/%s/package.json' % module.runtime_name(package), self.files())
        # a package with other content gets another folder; the first one is kept
        other = self.source(**package_files(salt=2))
        self.publish('runtime', '--source', str(other))
        self.assertEqual({f.split('/')[1] for f in self.files() if f.startswith('runtime/')}, {module.runtime_name(package), module.runtime_name(other)})

    def test_a_runtime_whose_files_do_not_match_package_json_is_refused(self):
        self.root()
        bad = {'a changed file': package_files(extra={'runtime__a.wasm': 'tampered'}),
               'a missing file': {k: v for k, v in package_files().items() if k != 'stack__b__c.mac'},
               'no listed files': {'package.json': '{}'},
               'not json': {'package.json': 'x'}}
        for label, files in bad.items():
            done = self.publish('runtime', '--source', str(self.source(**files)), check=False)
            self.assertNotEqual(done.returncode, 0, label)
            self.assertIn('The runtime is not published', done.stderr, label)
        self.assertFalse([f for f in self.files() if f.startswith('runtime/')])

    def test_delete_is_only_for_a_preview(self):
        self.root()
        for part in ('docs', 'runtime', 'root'):
            done = self.publish(part, '--delete', check=False)
            self.assertNotEqual(done.returncode, 0, part)
            self.assertIn('--delete is only for the preview part', done.stderr)
            self.assertNotIn('Traceback', done.stderr)

    def test_the_script_never_forces_or_rewrites(self):
        text = SCRIPT.read_text(encoding='utf-8')
        code = '\n'.join(line for line in text.splitlines() if not line.lstrip().startswith(('#', '"""')) and 'Normal pushes only' not in line)
        for word in ("'--force'", "'-f'", "'--amend'", "'rebase'", "'reset'", "force-with-lease", "'+refs"):
            self.assertNotIn(word, code)


if __name__ == '__main__':
    unittest.main()
