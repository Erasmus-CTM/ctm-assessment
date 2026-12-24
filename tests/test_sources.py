"""Every component is pinned by commit; branch tips are only an explicit choice."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('setup_feedback', Path(__file__).resolve().parents[1] / 'scripts/setup-feedback-integration.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def tree_of(archive):
    """What GitHub lists for a commit: {path: blob id} of the archive's files, without its top folder."""
    import io, tarfile
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        return {member.name.partition('/')[2]: builder.blob_id(tar.extractfile(member).read()) for member in tar.getmembers() if member.isfile()}


class SourceSelection(unittest.TestCase):
    def test_manifest_pins_every_component_by_commit(self):
        repositories = json.loads((builder.TEMPLATE / 'repos.json').read_text())['repositories']
        self.assertEqual(set(repositories), {'ctm-libs', 'py-exercise', 'math-exercise', 'ctm-stack', 'ctm-checkers', 'pyodide-interaktiv', 'jsxgraph', 'ctm-assessment'})
        self.assertEqual(repositories['ctm-stack']['repository'], 'Erasmus-CTM/ctm-stack')
        # Upstream merged the fork's fixes (jsxgraph-quarto#2); 5cd0d1e has the fork pin 49a1c7d's tree (D8).
        self.assertEqual(repositories['jsxgraph']['repository'], 'jsxgraph/jsxgraph-quarto')
        self.assertNotIn('pin-outside-branch', repositories['jsxgraph'])
        # ctm-checkers, the Python checker library math-exercise grades with: its generated extension folder.
        self.assertEqual(repositories['ctm-checkers']['repository'], 'Erasmus-CTM/ctm-checkers')
        self.assertEqual(repositories['jsxgraph']['extension'], 'jsxgraph')
        # ai-feedback became ctm-libs: the extension alias is removed (L3x),
        # while the repository name stays a review-ref alias.
        self.assertEqual(repositories['ctm-libs']['repository'], 'Erasmus-CTM/ctm-libs')
        self.assertEqual(repositories['ctm-libs']['extensions'], ['ctm-libs'])
        self.assertNotIn('ships-copies', repositories['ctm-libs'])
        self.assertNotIn('review-ref-aliases', repositories['ctm-libs'])  # removed in 1.0 (L8)
        for name, source in repositories.items():
            with self.subTest(repository=name):
                self.assertTrue(source['branch'])
                if name == 'ctm-assessment':
                    self.assertNotIn('commit', source)
                else:
                    self.assertRegex(source['commit'], r'^[0-9a-f]{40}$')

    def test_branch_tips_are_resolved_only_when_following_branches(self):
        source = {'repository': 'Erasmus-CTM/ctm-libs', 'branch': 'main', 'commit': 'c' * 40}
        with patch.object(builder.subprocess, 'check_output', side_effect=[
            'a' * 40 + '\trefs/heads/main\n', 'b' * 40 + '\trefs/heads/main\n'
        ]) as remote:
            self.assertEqual(builder.remote_revision('ctm-libs', source), 'c' * 40)
            remote.assert_not_called()
            self.assertEqual(builder.remote_revision('ctm-libs', source, follow=True), 'a' * 40)
            self.assertEqual(builder.remote_revision('ctm-libs', source, follow=True), 'b' * 40)
            self.assertEqual(remote.call_count, 2)

    def test_migration_pin_does_not_follow_its_branch(self):
        source = {'repository': 'Erasmus-CTM/pyodide-interaktiv', 'branch': 'release/1.10', 'commit': 'c' * 40}
        with patch.object(builder.subprocess, 'check_output') as remote:
            self.assertEqual(builder.remote_revision('pyodide-interaktiv', source), 'c' * 40)
            remote.assert_not_called()

    def test_explicit_review_sha_is_used_without_resolving_a_branch(self):
        source = {'repository': 'Erasmus-CTM/ctm-libs', 'branch': 'main'}
        with patch.object(builder.subprocess, 'check_output') as remote:
            self.assertEqual(builder.remote_revision('ctm-libs', source, 'd' * 40), 'd' * 40)
            remote.assert_not_called()

    def test_review_branch_is_explicit_and_does_not_change_defaults(self):
        source = {'repository': 'Erasmus-CTM/ctm-libs', 'branch': 'main'}
        with patch.object(builder.subprocess, 'check_output', return_value='d' * 40 + '\trefs/heads/review\n') as remote:
            self.assertEqual(builder.remote_revision('ctm-libs', source, 'review'), 'd' * 40)
            self.assertEqual(remote.call_args.args[0][-1], 'refs/heads/review')
            self.assertEqual(source['branch'], 'main')

    def test_vendored_copies_are_found_in_every_layout(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for path in ['_extensions/math-exercise/_extension.yml', '_extensions/math-exercise/math-exercise.lua',
                         '_extensions/Erasmus-CTM/ai-feedback/_extension.yml', '_extensions/jsxgraph/_extension.yml',
                         '_extensions/math-exercise/_extensions/jsxgraph/lua/jsxgraph.lua']:
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text('x')
            shipped = builder.tracked_extensions(root, False, 'math-exercise')
            self.assertEqual(shipped - {'math-exercise'}, {'ai-feedback', 'jsxgraph', 'nested-_extensions-in-math-exercise'})

    def test_only_declared_distribution_copies_are_allowed(self):
        repositories = json.loads((builder.TEMPLATE / 'repos.json').read_text())['repositories']
        declared = {name: spec['ships-copies'] for name, spec in repositories.items() if 'ships-copies' in spec}
        # pyodide-interaktiv 1.9 ships a generated ctm-libs and the ai-feedback
        # forwarder (N1: kept through U3b and U3c).
        self.assertEqual(declared, {'pyodide-interaktiv': ['ai-feedback', 'ctm-libs']})

    def test_check_pins_names_the_pins_not_on_their_branch(self):
        # A stacked set pins reviewed heads; after its merges each is on its branch.
        # The reviewed Git runtime fork pin must also be on its declared branch.
        checked = []
        def tip(name, spec, review_ref=None, follow=False):
            checked.append(name)
            return 'f' * 40
        with patch.object(builder, 'remote_revision', side_effect=tip), \
             patch.object(builder, 'descends', side_effect=lambda repository, ancestor, head: 'math-exercise' not in repository and 'jsxgraph' not in repository), \
             patch.object(builder.Path, 'write_text') as write, \
             patch('sys.argv', ['setup', '--check-pins']):
            with self.assertRaises(SystemExit) as stop:
                builder.main()
            self.assertEqual(str(stop.exception),
                             'Pins not on their branch: math-exercise, jsxgraph (merge the set, or pin commits of the branch).')
            self.assertIn('jsxgraph', checked)
            write.assert_not_called()
        with patch.object(builder, 'remote_revision', side_effect=tip), patch.object(builder, 'descends', return_value=True), \
             patch('sys.argv', ['setup', '--check-pins']):
            builder.main()

    def test_update_pins_refuses_a_tip_without_the_pinned_commit(self):
        with patch.object(builder, 'remote_revision', return_value='f' * 40), \
             patch.object(builder, 'descends', return_value=False), \
             patch.object(builder.Path, 'write_text') as write, \
             patch('sys.argv', ['setup', '--update-pins']):
            with self.assertRaises(SystemExit) as stop:
                builder.main()
            self.assertIn('does not contain the pinned', str(stop.exception))
            write.assert_not_called()

    def test_update_pins_only_repins_the_named_repositories(self):
        # After the consolidation merges: re-pin ctm-libs, math-exercise and
        # py-exercise; the JSXGraph fork pin (not on upstream main) and
        # pyodide-interaktiv stay as they are.
        before = json.loads((builder.TEMPLATE / 'repos.json').read_text())
        tips = {'ctm-libs': 'a' * 40, 'math-exercise': 'b' * 40, 'py-exercise': 'c' * 40}
        resolved = []
        def tip(name, spec, review_ref=None, follow=False):
            resolved.append(name)
            return tips[name]
        with patch.object(builder, 'remote_revision', side_effect=tip), \
             patch.object(builder, 'descends', return_value=True), \
             patch.object(builder.Path, 'write_text') as write, \
             patch('sys.argv', ['setup', '--update-pins', '--only', 'ctm-libs, math-exercise,py-exercise']):
            builder.main()
        self.assertEqual(sorted(resolved), sorted(tips))
        written = json.loads(write.call_args.args[0])['repositories']
        for name, spec in before['repositories'].items():
            with self.subTest(repository=name):
                self.assertEqual(written[name].get('commit'), tips.get(name, spec.get('commit')))
                self.assertEqual({k: v for k, v in written[name].items() if k != 'commit'},
                                 {k: v for k, v in spec.items() if k != 'commit'})

    def test_following_branches_keeps_a_pin_outside_its_branch(self):
        # The JSXGraph pin is the fork commit of upstream pull request #2, not
        # on upstream main: the weekly tracking build keeps it, with a log line.
        import contextlib, io
        spec = {'repository': 'jsxgraph/jsxgraph-quarto', 'branch': 'main', 'commit': 'c' * 40}
        out = io.StringIO()
        with patch.object(builder, 'remote_revision', return_value='a' * 40) as remote, \
             patch.object(builder, 'descends', return_value=False) as descends, contextlib.redirect_stdout(out):
            self.assertEqual(builder.followed_revision('jsxgraph', spec), ('c' * 40, True))
        remote.assert_called_once_with('jsxgraph', spec, follow=True)
        descends.assert_called_once_with('jsxgraph/jsxgraph-quarto', 'c' * 40, 'a' * 40)
        self.assertIn(f'jsxgraph: main @ {"a" * 40} does not contain the pinned {"c" * 40}; following keeps the pin', out.getvalue())
        # A branch that contains its pin is followed; a tip equal to the pin needs no check.
        with patch.object(builder, 'remote_revision', return_value='a' * 40), patch.object(builder, 'descends', return_value=True):
            self.assertEqual(builder.followed_revision('ctm-libs', dict(spec, repository='Erasmus-CTM/ctm-libs')), ('a' * 40, False))
        with patch.object(builder, 'remote_revision', return_value='c' * 40), patch.object(builder, 'descends') as descends:
            self.assertEqual(builder.followed_revision('jsxgraph', spec), ('c' * 40, False))
            descends.assert_not_called()

    def test_follow_branches_builds_the_tips_and_the_kept_pin(self):
        import tempfile
        config = json.loads((builder.TEMPLATE / 'repos.json').read_text())['repositories']
        built = {}

        class Resolved(Exception):
            pass

        def followed(name, spec):
            return (spec['commit'], True) if name == 'jsxgraph' else ('a' * 40, False)

        def snapshot(repository, sha, cache):
            built[repository] = sha
            if len(built) == len(config) - 1:  # every repository but this checkout
                raise Resolved()
            return Path(cache)
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(builder, 'followed_revision', side_effect=followed) as follow, \
             patch.object(builder, 'remote_revision') as remote, \
             patch.object(builder, 'snapshot', side_effect=snapshot), \
             patch.object(builder.subprocess, 'check_output', return_value='1.8.27'), \
             patch('sys.argv', ['setup', '--follow-branches', '--workspace', temp]):
            with self.assertRaises(Resolved):
                builder.main()
        remote.assert_not_called()
        self.assertEqual(sorted(call.args[0] for call in follow.call_args_list), sorted(set(config) - {'ctm-assessment'}))
        self.assertEqual(built[config['jsxgraph']['repository']], config['jsxgraph']['commit'])
        self.assertEqual(built['Erasmus-CTM/ctm-libs'], 'a' * 40)

    def test_keep_pins_leaves_the_named_repository_at_its_pin_while_the_others_follow(self):
        import tempfile
        config = json.loads((builder.TEMPLATE / 'repos.json').read_text())['repositories']
        built = {}

        class Resolved(Exception):
            pass

        def snapshot(repository, sha, cache):
            built[repository] = sha
            if len(built) == len(config) - 1:
                raise Resolved()
            return Path(cache)
        # The branch tip of jsxgraph contains its pin, so without --keep-pins it would be followed.
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(builder, 'remote_revision', return_value='b' * 40) as remote, \
             patch.object(builder, 'descends', return_value=True), \
             patch.object(builder, 'snapshot', side_effect=snapshot), \
             patch.object(builder.subprocess, 'check_output', return_value='1.8.27'), \
             patch('sys.argv', ['setup', '--follow-branches', '--keep-pins', 'jsxgraph', '--workspace', temp]):
            with self.assertRaises(Resolved):
                builder.main()
        self.assertEqual(built[config['jsxgraph']['repository']], config['jsxgraph']['commit'])
        self.assertEqual(built['Erasmus-CTM/ctm-libs'], 'b' * 40)
        self.assertNotIn('jsxgraph', [call.args[0] for call in remote.call_args_list])

    def test_keep_pins_needs_follow_branches_and_known_pinned_names(self):
        for argv, message in ((['--keep-pins', 'jsxgraph'], 'use it with --follow-branches'),
                              (['--follow-branches', '--keep-pins', 'nonesuch'], 'nonesuch'),
                              (['--follow-branches', '--keep-pins', ','], 'none given'),
                              (['--follow-branches', '--keep-pins', 'jsxgraph', '--keep-pins', 'ctm-libs'], 'given once')):
            with self.subTest(argv=argv), patch.object(builder, 'remote_revision') as remote, patch('sys.argv', ['setup', *argv]):
                with self.assertRaises(SystemExit) as stop:
                    builder.main()
                self.assertIn(message, str(stop.exception))
                remote.assert_not_called()

    def test_only_needs_update_pins_and_known_names(self):
        for argv, message in ((['--only', 'ctm-libs'], 'use it with --update-pins'),
                              (['--update-pins', '--only', 'jsxgraph-fork'], 'jsxgraph-fork'),
                              (['--update-pins', '--only', 'ctm-assessment'], 'ctm-assessment'),
                              (['--update-pins', '--only', ','], 'none given')):
            with self.subTest(argv=argv), patch.object(builder, 'remote_revision') as remote, \
                    patch.object(builder.Path, 'write_text') as write, patch('sys.argv', ['setup', *argv]):
                with self.assertRaises(SystemExit) as stop:
                    builder.main()
                self.assertIn(message, str(stop.exception))
                remote.assert_not_called()
                write.assert_not_called()

    def test_ctm_libs_owns_its_library_only(self):
        config = json.loads((builder.TEMPLATE / 'repos.json').read_text())
        folders = builder.extension_folders(config)
        self.assertEqual(folders['ctm-libs'], ['ctm-libs'])
        self.assertEqual(folders['pyodide-interaktiv'], ['pyodide-interaktiv'])
        self.assertEqual(folders['jsxgraph'], ['jsxgraph'])
        self.assertEqual(folders['math-exercise'], ['math-exercise'])
        self.assertEqual(folders['ctm-checkers'], ['ctm-checkers'])
        # choice-exercise lives in this repository. The package's own folder stays the first (main) one.
        self.assertEqual(folders['ctm-assessment'], ['ctm-assessment', 'choice-exercise'])
        clash = {'repositories': {'a': {'extensions': ['x', 'y']}, 'b': {'extension': 'y'}}}
        with self.assertRaisesRegex(SystemExit, 'both own the extension folder y'):
            builder.extension_folders(clash)

    def test_nested_copies_are_found_in_every_own_folder(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for path in ['_extensions/ctm-libs/_extension.yml', '_extensions/ai-feedback/_extension.yml',
                         '_extensions/ai-feedback/_extensions/math-exercise/_extension.yml']:
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text('x')
            shipped = builder.tracked_extensions(root, False, ['ctm-libs', 'ai-feedback'])
            self.assertEqual(shipped - {'ctm-libs', 'ai-feedback'}, {'math-exercise', 'nested-_extensions-in-ai-feedback'})


    def test_snapshot_uses_short_names_and_drops_the_archive_root(self):
        # A GitHub archive has one top folder, <repo>-<sha>/; the snapshot keeps
        # only its contents under <repo>-<sha[:12]> (Windows path length).
        import io, shutil, tarfile, tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sha, other = 'ab' * 20, 'ab' * 6 + 'cd' * 14
            def archive(commit):
                data = io.BytesIO()
                with tarfile.open(fileobj=data, mode='w:gz') as tar:
                    for name, text in ((f'repo-{commit}/_extensions/x/_extension.yml', commit), (f'repo-{commit}/LICENSE', 'L')):
                        info = tarfile.TarInfo(name)
                        info.size = len(text)
                        tar.addfile(info, io.BytesIO(text.encode()))
                return data.getvalue()
            archives = {sha: archive(sha), other: archive(other)}
            fetched = []
            def download(url, target):
                fetched.append(url)
                target.write_bytes(archives[url.rsplit('/', 1)[1]])
            cache = root / 'src'
            cache.mkdir()
            listed = lambda repo, commit: tree_of(archives[commit])
            with patch.object(builder, 'download', side_effect=download), patch.object(builder, 'commit_inventory', side_effect=listed):
                target = builder.snapshot('Org/repo', sha, cache)
                self.assertEqual(target, cache / ('repo-' + sha[:12]))
                self.assertEqual((target / '_extensions/x/_extension.yml').read_text(), sha)
                self.assertEqual(json.loads((target / '.integration-source.json').read_text())['commit'], sha)
                self.assertEqual(sorted(p.name for p in cache.iterdir()), [target.name])
                builder.snapshot('Org/repo', sha, cache)
                self.assertEqual(len(fetched), 1)  # cached
                # Same short name, other commit: replaced, never reused.
                self.assertEqual(builder.snapshot('Org/repo', other, cache), target)
                self.assertEqual((target / '_extensions/x/_extension.yml').read_text(), other)
                self.assertEqual(len(fetched), 2)
            listed_before = tree_of(archives[sha])
            archives[sha] = archive(sha)[:-40]  # truncated download
            shutil.rmtree(target)
            with patch.object(builder, 'download', side_effect=download), \
                    patch.object(builder, 'commit_inventory', return_value=listed_before), self.assertRaises(Exception):
                builder.snapshot('Org/repo', sha, cache)
            self.assertEqual(list(cache.iterdir()), [])


class SharedFiles(unittest.TestCase):
    """ctm-bootstrap.lua is byte-identical everywhere; retired copies are gone."""

    def setUp(self):
        import hashlib, tempfile
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        libs = Path(temp.name) / 'ctm-libs'
        (libs / 'bootstrap').mkdir(parents=True)
        (libs / 'bootstrap' / 'ctm-bootstrap.lua').write_text('-- canonical\n')
        self.digest = hashlib.sha256(b'-- canonical\n').hexdigest()
        self.config = json.loads((builder.TEMPLATE / 'repos.json').read_text())
        self.folders = builder.extension_folders(self.config)
        self.sources = {'ctm-libs': libs}
        self.hashes = {folder: {'_extension.yml': 'x'} for folders in self.folders.values() for folder in folders}
        for name in ('math-exercise', 'py-exercise', 'pyodide-interaktiv', 'ctm-stack', 'choice-exercise'):
            self.hashes[name]['ctm-bootstrap.lua'] = self.digest

    def check(self, pinned_libs=None):
        builder.check_shared_files(self.config, self.sources, self.folders, self.hashes, pinned_libs)

    def test_identical_copies_pass(self):
        self.check()

    def test_a_different_or_missing_copy_fails(self):
        self.hashes['py-exercise']['ctm-bootstrap.lua'] = 'f' * 64
        with self.assertRaisesRegex(SystemExit, r'py-exercise/ctm-bootstrap.lua=ffffffffffff'):
            self.check()
        del self.hashes['py-exercise']['ctm-bootstrap.lua']
        with self.assertRaisesRegex(SystemExit, r'py-exercise/ctm-bootstrap.lua=missing'):
            self.check()

    def test_any_other_copy_must_match_too(self):
        self.hashes['pyodide-interaktiv']['lua/ctm-bootstrap.lua'] = 'e' * 64
        with self.assertRaisesRegex(SystemExit, r'pyodide-interaktiv/lua/ctm-bootstrap.lua'):
            self.check()

    def test_following_branches_a_copy_may_equal_the_pinned_canonical(self):
        # Step 3: ctm-libs' tip has a new bootstrap; a component's tip that has
        # not taken it yet still equals the pinned one. Any other copy fails.
        import hashlib, tempfile
        with tempfile.TemporaryDirectory() as temp:
            pinned = Path(temp) / 'ctm-libs-pinned'
            (pinned / 'bootstrap').mkdir(parents=True)
            (pinned / 'bootstrap' / 'ctm-bootstrap.lua').write_text('-- pinned\n')
            old = hashlib.sha256(b'-- pinned\n').hexdigest()
            self.hashes['py-exercise']['ctm-bootstrap.lua'] = old
            with self.assertRaisesRegex(SystemExit, r'py-exercise/ctm-bootstrap.lua='):
                self.check()
            self.check(pinned)
            self.hashes['pyodide-interaktiv']['ctm-bootstrap.lua'] = old
            self.check(pinned)
            self.hashes['math-exercise']['ctm-bootstrap.lua'] = 'f' * 64
            with self.assertRaisesRegex(SystemExit, r'or the pinned ' + old[:12] + r'.*math-exercise/ctm-bootstrap.lua=ffffffffffff'):
                self.check(pinned)

    def test_pyodide_interaktiv_needs_the_bootstrap_too(self):
        # From 1.9 (step 3) pyodide-interaktiv loads ctm-libs through the bootstrap.
        del self.hashes['pyodide-interaktiv']['ctm-bootstrap.lua']
        with self.assertRaisesRegex(SystemExit, r'pyodide-interaktiv/ctm-bootstrap.lua=missing'):
            self.check()

    def test_stack_needs_the_canonical_bootstrap(self):
        del self.hashes['ctm-stack']['ctm-bootstrap.lua']
        with self.assertRaisesRegex(SystemExit, r'ctm-stack/ctm-bootstrap.lua=missing'):
            self.check()

    def test_a_component_in_this_repository_needs_the_bootstrap_too(self):
        # choice-exercise is a second folder of ctm-assessment, not a repository of repos.json.
        self.assertNotIn('choice-exercise', self.config['repositories'])
        self.hashes['choice-exercise']['ctm-bootstrap.lua'] = 'f' * 64
        with self.assertRaisesRegex(SystemExit, r'choice-exercise/ctm-bootstrap.lua=ffffffffffff'):
            self.check()
        del self.hashes['choice-exercise']['ctm-bootstrap.lua']
        with self.assertRaisesRegex(SystemExit, r'choice-exercise/ctm-bootstrap.lua=missing'):
            self.check()

    def test_every_component_that_needs_the_bootstrap_is_packaged(self):
        # check_shared_files passes over a folder that no repository owns: a renamed one would go unchecked.
        packaged = {folder for folders in self.folders.values() for folder in folders}
        self.assertEqual(set(builder.BOOTSTRAP_COMPONENTS) - packaged, set())

    def test_retired_copies_fail_everywhere(self):
        for name, path in (('math-exercise', 'feedback-loader.lua'), ('py-exercise', 'shared/pyodide-runtime.js'),
                           ('pyodide-interaktiv', 'feedback-loader.lua')):
            with self.subTest(component=name):
                self.hashes[name][path] = 'x'
                with self.assertRaisesRegex(SystemExit, f'{name} still ships {name}/{path}'):
                    self.check()
                del self.hashes[name][path]


class SnapshotCache(unittest.TestCase):
    """A cached snapshot is reused only while its files
    match the commit's own file list from GitHub; nothing stored in the cache
    (the marker included) decides what the pinned source is."""

    def setUp(self):
        import io, tarfile, tempfile
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = Path(temp.name)
        payload = io.BytesIO()
        with tarfile.open(fileobj=payload, mode='w:gz') as tar:
            for name, data in (('repo-abc/_extensions/x/_extension.yml', b'title: x\n'), ('repo-abc/lib.lua', b'return 1\n')):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        self.archive = payload.getvalue()
        self.tree = tree_of(self.archive)
        self.downloads = 0
        self.listing = patch.object(builder, 'commit_inventory', side_effect=lambda repo, sha: self.tree)
        self.listing.start()
        self.addCleanup(self.listing.stop)

    def download(self, url, destination):
        self.downloads += 1
        Path(destination).write_bytes(self.archive)

    def test_changed_cached_bytes_are_fetched_again(self):
        sha = 'c' * 40
        with patch.object(builder, 'download', side_effect=self.download):
            target = builder.snapshot('Org/repo', sha, self.cache)
            self.assertEqual((target / 'lib.lua').read_text(), 'return 1\n')
            self.assertEqual(builder.snapshot('Org/repo', sha, self.cache), target)
            self.assertEqual(self.downloads, 1, 'an unchanged snapshot is reused')
            (target / '__pycache__').mkdir()
            (target / '__pycache__' / 'x.pyc').write_bytes(b'bytecode')
            builder.snapshot('Org/repo', sha, self.cache)
            self.assertEqual(self.downloads, 1, 'test bytecode is not source')
            (target / 'lib.lua').write_text('return 2\n')
            target = builder.snapshot('Org/repo', sha, self.cache)
            self.assertEqual(self.downloads, 2, 'a changed file is fetched again')
            self.assertEqual((target / 'lib.lua').read_text(), 'return 1\n')
            (target / 'extra.lua').write_text('injected')
            target = builder.snapshot('Org/repo', sha, self.cache)
            self.assertEqual(self.downloads, 3, 'an added file is fetched again')
            self.assertFalse((target / 'extra.lua').exists())

    def test_planted_bytecode_is_removed_from_a_reused_snapshot(self):
        # The inventory leaves bytecode out, and PYTHONDONTWRITEBYTECODE stops
        # writing it, not reading it: bytecode planted in the cache would run
        # instead of the pinned source.
        import io, importlib.util, marshal, os, subprocess, sys, tarfile
        payload = io.BytesIO()
        with tarfile.open(fileobj=payload, mode='w:gz') as tar:
            for name, data in (('repo-abc/lib.lua', b'return 1\n'), ('repo-abc/mod.py', b'VALUE = 1\n')):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        self.archive = payload.getvalue()
        self.tree = tree_of(self.archive)
        sha = '9' * 40

        def value(folder):
            # -I: no PYTHON* variables (no cache prefix), -B: write nothing.
            code = 'import sys; sys.path.insert(0, sys.argv[1]); import mod; print(mod.VALUE)'
            return subprocess.run([sys.executable, '-I', '-B', '-c', code, str(folder)], check=True,
                                  capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1')).stdout.strip()

        with patch.object(builder, 'download', side_effect=self.download):
            target = builder.snapshot('Org/repo', sha, self.cache)
            source = (target / 'mod.py').stat()
            planted = compile('VALUE = 2\n', str(target / 'mod.py'), 'exec')
            header = importlib.util.MAGIC_NUMBER + (0).to_bytes(4, 'little') \
                + (int(source.st_mtime) & 0xFFFFFFFF).to_bytes(4, 'little') + (source.st_size & 0xFFFFFFFF).to_bytes(4, 'little')
            cached = target / '__pycache__' / Path(importlib.util.cache_from_source(str(target / 'mod.py'))).name
            cached.parent.mkdir()
            cached.write_bytes(header + marshal.dumps(planted))
            (target / 'nested' / '__pycache__').mkdir(parents=True)
            (target / 'nested' / '__pycache__' / 'other.pyc').write_bytes(b'bytecode')
            (target / 'sourceless.pyc').write_bytes(importlib.util.MAGIC_NUMBER + bytes(12) + marshal.dumps(planted))
            self.assertEqual(value(target), '2', 'the planted bytecode runs when it is left in place')
            self.assertEqual(builder.snapshot('Org/repo', sha, self.cache), target)
        self.assertEqual(self.downloads, 1, 'the source still matches, so the snapshot is reused')
        self.assertEqual([p for p in target.rglob('*') if p.name == '__pycache__' or p.suffix == '.pyc'], [])
        self.assertEqual(value(target), '1', 'the pinned source runs')

    def test_edited_bytes_with_a_rewritten_marker_are_fetched_again(self):
        # A file list in the marker, rewritten to fit the edited bytes, does not make them the pinned source.
        sha = 'e' * 40
        with patch.object(builder, 'download', side_effect=self.download):
            target = builder.snapshot('Org/repo', sha, self.cache)
            (target / 'lib.lua').write_text('return "tampered"\n')
            marker = target / builder.SNAPSHOT_MARKER
            marker.write_text(json.dumps({'repository': 'Org/repo', 'commit': sha, 'files': builder.source_inventory(target)}))
            target = builder.snapshot('Org/repo', sha, self.cache)
            self.assertEqual(self.downloads, 2)
            self.assertEqual((target / 'lib.lua').read_text(), 'return 1\n')

    def test_a_marker_without_an_inventory_is_still_checked_against_the_commit(self):
        sha = 'd' * 40
        with patch.object(builder, 'download', side_effect=self.download):
            target = builder.snapshot('Org/repo', sha, self.cache)
            (target / builder.SNAPSHOT_MARKER).write_text(json.dumps({'repository': 'Org/repo', 'commit': sha}))
            self.assertEqual(builder.snapshot('Org/repo', sha, self.cache), target)
            self.assertEqual(self.downloads, 1, 'unchanged bytes match the commit whatever the marker lists')

    def test_without_the_commit_file_list_nothing_cached_is_trusted(self):
        sha = 'f' * 40
        with patch.object(builder, 'download', side_effect=self.download):
            target = builder.snapshot('Org/repo', sha, self.cache)
            self.listing.stop()
            self.addCleanup(self.listing.start)
            with patch.object(builder, 'commit_inventory', return_value=None), patch('builtins.print') as printed:
                builder.snapshot('Org/repo', sha, self.cache)
            self.assertEqual(self.downloads, 2, 'an unchecked cache is fetched again, not trusted')
            self.assertIn('not trusted', ' '.join(str(call.args[0]) for call in printed.call_args_list))

    def test_the_cached_copy_stays_until_the_new_one_is_complete(self):
        sha = 'b' * 40
        with patch.object(builder, 'download', side_effect=self.download):
            target = builder.snapshot('Org/repo', sha, self.cache)
        (target / 'lib.lua').write_text('return 2\n')
        with patch.object(builder, 'commit_inventory', return_value=None), \
                patch.object(builder, 'download', side_effect=OSError('offline')), patch('builtins.print'), self.assertRaises(OSError):
            builder.snapshot('Org/repo', sha, self.cache)
        self.assertEqual((target / 'lib.lua').read_text(), 'return 2\n', 'the old copy is not removed by a failed fetch')
        self.assertEqual([p.name for p in self.cache.iterdir()], [target.name])

    def test_a_download_that_differs_from_the_commit_is_refused(self):
        sha = 'a' * 40
        self.tree = dict(self.tree, **{'lib.lua': builder.blob_id(b'return 2\n')})
        with patch.object(builder, 'download', side_effect=self.download), self.assertRaisesRegex(RuntimeError, 'does not match'):
            builder.snapshot('Org/repo', sha, self.cache)
        self.assertEqual(list(self.cache.iterdir()), [], 'nothing is left behind')

    def test_commit_inventory_lists_blobs_and_gives_up_cleanly(self):
        import io, urllib.error
        listing = json.dumps({'truncated': False, 'tree': [{'path': 'a/b.txt', 'type': 'blob', 'sha': '1' * 40}, {'path': 'a', 'type': 'tree', 'sha': '2' * 40}]})
        with patch.object(builder.urllib.request, 'urlopen', return_value=io.BytesIO(listing.encode())) as opened:
            self.listing.stop()
            self.addCleanup(self.listing.start)
            self.assertEqual(builder.commit_inventory('Org/repo', 'a' * 40), {'a/b.txt': '1' * 40})
            self.assertIn('/repos/Org/repo/git/trees/' + 'a' * 40, opened.call_args.args[0].full_url)
        with patch.object(builder.urllib.request, 'urlopen', side_effect=urllib.error.URLError('offline')):
            self.assertIsNone(builder.commit_inventory('Org/repo', 'a' * 40))
        truncated = json.dumps({'truncated': True, 'tree': []})
        with patch.object(builder.urllib.request, 'urlopen', return_value=io.BytesIO(truncated.encode())):
            self.assertIsNone(builder.commit_inventory('Org/repo', 'a' * 40))


if __name__ == '__main__':
    unittest.main()
