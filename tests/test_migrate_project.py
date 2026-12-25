"""`_extensions/ctm-assessment/migrate-project.py`: moves a legacy project's separately added CTM
components aside and rewrites its `filters:` for the package.

Every project here is a small synthetic one, modelled on the layout `quarto add Erasmus-CTM/<name>`
leaves behind: the components under `_extensions/Erasmus-CTM/`, next to a JSXGraph under
`_extensions/jsxgraph/jsxgraph`, and the package's own folders directly under `_extensions/`.
"""
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / '_extensions/ctm-assessment/migrate-project.py'
spec = importlib.util.spec_from_file_location('migrate_project', SCRIPT)
migrate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migrate)

PACKAGE_FOLDERS = ['ctm-assessment', 'choice-exercise', 'ctm-libs', 'ctm-checkers', 'ctm-stack', 'jsxgraph', 'math-exercise', 'py-exercise', 'pyodide-interaktiv']
# ctm-assessment holds choice-exercise too; every other folder is a repository of its own.
REPOSITORIES = {name: [name] for name in PACKAGE_FOLDERS if name != 'choice-exercise'} | {'ctm-assessment': ['ctm-assessment', 'choice-exercise']}
OLD_FOLDERS = ['Erasmus-CTM/ctm-libs', 'Erasmus-CTM/ai-feedback', 'Erasmus-CTM/math-exercise', 'Erasmus-CTM/py-exercise',
               'Erasmus-CTM/pyodide-interaktiv', 'jsxgraph/jsxgraph']


def write(path, text, newline=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode('utf-8') if isinstance(text, str) else text
    path.write_bytes(data)


def extension(folder, name, version='1.0.0', author='CTM team'):
    write(folder / '_extension.yml', f'title: {name}\nauthor: {author}\nversion: {version}\n' if author else f'title: {name}\nversion: {version}\n')
    write(folder / 'lua' / f'{name}.lua', f'-- {name} {version}\n')


def make_project(root, legacy=True, package=True):
    """A project with the package, and (legacy) the components added one by one."""
    root.mkdir(parents=True, exist_ok=True)
    write(root / '_quarto.yml', 'project:\n  type: default\n')
    extensions = root / '_extensions'
    if package:
        for name in PACKAGE_FOLDERS:
            extension(extensions / name, name, '2.0.0')
        record = {'version': '0.13.0', 'repositories': {name: {'repository': 'x/' + name, 'extensions': folders} for name, folders in REPOSITORIES.items()}}
        write(extensions / 'ctm-assessment' / 'resolved-repos.json', json.dumps(record))
    if legacy:
        for folder in OLD_FOLDERS:
            extension(extensions / folder, folder.split('/')[-1], '0.9.0')
        extension(extensions / 'parmsam' / 'quizdown', 'quizdown')
        extension(extensions / 'Erasmus-CTM' / 'unrelated-ext', 'unrelated-ext')
    return root


def snapshot(root):
    """Every file and folder under root with the hash of its bytes."""
    return {str(p.relative_to(root)): (hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None)
            for p in sorted(root.rglob('*'))}


def run(root, *flags):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = migrate.main(['--project', str(root), *flags])
    return code, out.getvalue(), err.getvalue()


def backups(root):
    folder = root / '.ctm-migration-backup'
    return sorted(folder.iterdir()) if folder.is_dir() else []




def without_backup(root):
    return {path: digest for path, digest in snapshot(root).items() if not path.startswith('.ctm-migration-backup')}


def can_link(temp):
    try:
        (Path(temp) / '_probe').symlink_to(Path(temp), target_is_directory=True)
        (Path(temp) / '_probe').unlink()
        return True
    except (OSError, NotImplementedError):
        return False


class Moves(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self.temp.name) / 'course')
        self.addCleanup(self.temp.cleanup)

    def test_old_installs_are_moved_with_their_paths_and_nothing_else(self):
        extensions = self.root / '_extensions'
        before = snapshot(self.root)
        code, out, err = run(self.root)
        self.assertEqual((code, err), (0, ''), out)
        backup, = backups(self.root)
        self.assertRegex(backup.name, r'^\d{8}T\d{6}Z$')
        mirror = backup / 'files'
        for folder in OLD_FOLDERS:
            self.assertFalse((extensions / folder).exists(), folder + ' stayed')
            for relative, digest in before.items():
                if relative.startswith('_extensions/' + folder + '/') and digest:
                    self.assertEqual(hashlib.sha256((mirror / relative).read_bytes()).hexdigest(), digest)
        # Never deleted: every file of the project is somewhere, byte for byte.
        after = snapshot(self.root)
        for relative, digest in before.items():
            if digest:
                found = after.get(relative) or after.get('.ctm-migration-backup/' + backup.name + '/files/' + relative)
                self.assertEqual(found, digest, relative + ' is lost')
        note = (backup / 'README.txt').read_text()
        self.assertIn('moved (done): _extensions/Erasmus-CTM/math-exercise', note)
        self.assertIn('--undo', note)
        self.assertIn('Nothing was deleted', out)
        self.assertIn('git add -A _extensions', out)
        self.assertIn('.gitignore', out)
        self.assertIn('--undo', out)
        self.assertNotIn('cp -a', out)
        self.assertIn(backup.name, out)

    def test_a_choice_exercise_under_an_owner_folder_moves_and_a_quizdown_next_to_it_stays(self):
        # `quarto add Erasmus-CTM/ctm-assessment` (the repository, not the archive) leaves such a copy.
        extension(self.root / '_extensions/Erasmus-CTM/choice-exercise', 'choice-exercise', '0.1.0')
        write(self.root / 'page.qmd', '---\ntitle: T\nfilters:\n  - Erasmus-CTM/choice-exercise\n  - quizdown\n---\n\nText.\n')
        self.assertEqual(run(self.root, '--check')[0], 1)
        code, out, err = run(self.root)
        self.assertEqual((code, err), (0, ''), out)
        backup, = backups(self.root)
        self.assertTrue((backup / 'files/_extensions/Erasmus-CTM/choice-exercise/_extension.yml').is_file())
        self.assertFalse((self.root / '_extensions/Erasmus-CTM/choice-exercise').exists())
        self.assertTrue((self.root / '_extensions/choice-exercise/_extension.yml').is_file(), 'the folder of the package')
        self.assertTrue((self.root / '_extensions/parmsam/quizdown/_extension.yml').is_file())
        self.assertEqual((self.root / 'page.qmd').read_text(), '---\ntitle: T\nfilters:\n  - choice-exercise\n  - quizdown\n---\n\nText.\n')

    def test_the_packages_own_folders_and_other_extensions_stay(self):
        before = snapshot(self.root)
        run(self.root)
        after = snapshot(self.root)
        stay = [p for p in before if p.startswith('_extensions/') and not any(
            p == '_extensions/' + old or p.startswith('_extensions/' + old + '/') for old in OLD_FOLDERS)]
        self.assertIn('_extensions/jsxgraph/_extension.yml', stay)
        self.assertIn('_extensions/ctm-assessment/resolved-repos.json', stay)
        self.assertIn('_extensions/parmsam/quizdown/_extension.yml', stay)
        self.assertIn('_extensions/Erasmus-CTM/unrelated-ext/_extension.yml', stay)
        for path in stay:
            self.assertEqual(after.get(path, 'missing'), before[path], path + ' changed')
        for name in PACKAGE_FOLDERS:
            self.assertTrue((self.root / '_extensions' / name / '_extension.yml').is_file())

    def test_an_emptied_owner_folder_is_removed_but_not_a_shared_one(self):
        owner = self.root / '_extensions' / 'Erasmus-CTM' / 'unrelated-ext'
        run(self.root)
        self.assertTrue(owner.is_dir(), 'an owner folder with other extensions must stay')
        other = make_project(Path(self.temp.name) / 'other', legacy=False)
        extension(other / '_extensions/someone/math-exercise', 'math-exercise', '0.5.0')
        run(other)
        self.assertFalse((other / '_extensions/someone').exists())
        self.assertTrue((backups(other)[0] / 'files/_extensions/someone/math-exercise/_extension.yml').is_file())

    def test_any_owner_and_an_old_top_level_ai_feedback(self):
        project = make_project(Path(self.temp.name) / 'other', legacy=False)
        extension(project / '_extensions/some-fork/ctm-stack', 'ctm-stack')
        extension(project / '_extensions/some-fork/ctm-checkers', 'ctm-checkers')
        extension(project / '_extensions/ai-feedback', 'ai-feedback', '0.8.1')
        code, out, _ = run(project)
        self.assertEqual(code, 0, out)
        backup, = backups(project)
        for moved in ('some-fork/ctm-stack', 'some-fork/ctm-checkers', 'ai-feedback'):
            self.assertTrue((backup / 'files/_extensions' / moved / '_extension.yml').is_file(), moved)
            self.assertFalse((project / '_extensions' / moved).exists(), moved)
        for name in PACKAGE_FOLDERS:  # the package's ctm-stack and ctm-checkers are not the ones under some-fork/
            self.assertTrue((project / '_extensions' / name / '_extension.yml').is_file(), name)

    def test_a_component_the_package_does_not_ship_is_reported_and_its_folder_stays(self):
        project = make_project(Path(self.temp.name) / 'other', legacy=False)
        extension(project / '_extensions/Erasmus-CTM/stack-sympy', 'stack-sympy')
        extension(project / '_extensions/Erasmus-CTM/math-exercise', 'math-exercise')
        code, out, _ = run(project)
        self.assertEqual(code, 3, 'the folder that stays needs your attention')
        self.assertTrue((project / '_extensions/Erasmus-CTM/stack-sympy/_extension.yml').is_file())
        self.assertFalse((project / '_extensions/Erasmus-CTM/math-exercise').exists())
        self.assertIn('Needs your attention: _extensions/Erasmus-CTM/stack-sympy', out)
        self.assertIn('not shipped', out)
        code, out, _ = run(project, '--check')
        self.assertEqual(code, 1, 'an old install that stays is still to do')
        self.assertIn('stack-sympy', out)

    def test_a_component_name_inside_another_extension_is_not_an_old_install(self):
        project = make_project(Path(self.temp.name) / 'other', legacy=False)
        extension(project / '_extensions/quizdown', 'quizdown')
        extension(project / '_extensions/quizdown/math-exercise', 'math-exercise')
        self.assertEqual(run(project)[0], 0)
        self.assertTrue((project / '_extensions/quizdown/math-exercise/_extension.yml').is_file())
        self.assertEqual(backups(project), [])

    def test_a_jsxgraph_that_the_package_does_not_provide_is_not_moved(self):
        project = make_project(Path(self.temp.name) / 'other', legacy=False)
        (project / '_extensions/jsxgraph/_extension.yml').unlink()
        extension(project / '_extensions/jsxgraph/jsxgraph', 'jsxgraph')
        run(project)
        self.assertTrue((project / '_extensions/jsxgraph/jsxgraph/_extension.yml').is_file())

    def test_what_the_record_names_decides_which_folders_are_the_packages(self):
        project = make_project(Path(self.temp.name) / 'other', legacy=False)
        record = project / '_extensions/ctm-assessment/resolved-repos.json'
        data = json.loads(record.read_text())
        data['repositories']['ai-feedback'] = {'extensions': ['ai-feedback']}
        record.write_text(json.dumps(data))
        extension(project / '_extensions/ai-feedback', 'ai-feedback', '0.8.1')
        self.assertEqual(run(project)[0], 0)
        self.assertTrue((project / '_extensions/ai-feedback/_extension.yml').is_file(), 'a package folder was moved')

    def test_no_old_installs_leaves_no_backup_folder(self):
        project = make_project(Path(self.temp.name) / 'clean', legacy=False)
        before = snapshot(project)
        code, out, _ = run(project)
        self.assertEqual(code, 0)
        self.assertIn('Nothing to do', out)
        self.assertEqual(snapshot(project), before)

    def test_a_dry_run_with_nothing_to_do_says_only_that(self):
        project = make_project(Path(self.temp.name) / 'clean', legacy=False)
        code, out, _ = run(project, '--dry-run')
        self.assertEqual((code, out.strip()), (0, 'Nothing to do.'))


class Lookalikes(unittest.TestCase):
    """A folder moves only when it is a CTM component."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self.temp.name) / 'course', legacy=False)
        self.addCleanup(self.temp.cleanup)

    def test_a_third_party_folder_with_a_components_name_is_reported_and_left(self):
        extension(self.root / '_extensions/someone/math-exercise', 'math-exercise', author='Someone Else')
        extension(self.root / '_extensions/Erasmus-CTM/py-exercise', 'py-exercise')
        before = snapshot(self.root / '_extensions/someone')
        code, out, _ = run(self.root)
        self.assertEqual(code, 0, out)
        self.assertEqual(snapshot(self.root / '_extensions/someone'), before)
        self.assertIn('Left in place: _extensions/someone/math-exercise', out)
        self.assertIn('not a CTM extension', out)
        self.assertFalse((self.root / '_extensions/Erasmus-CTM/py-exercise').exists())
        self.assertEqual(run(self.root, '--check')[0], 0, 'a look-alike is not a CTM install to move')

    def test_a_manifest_without_author_moves_when_it_is_the_one_the_package_ships(self):
        folder = self.root / '_extensions/Erasmus-CTM/math-exercise'
        extension(folder, 'math-exercise', author=None)
        self.assertEqual(run(self.root, '--dry-run')[0], 0)
        self.assertTrue(folder.is_dir())
        self.assertIn('Left in place', run(self.root, '--dry-run')[1])
        record = self.root / '_extensions/ctm-assessment/resolved-repos.json'
        data = json.loads(record.read_text())
        data['extension_sha256'] = {'math-exercise': {'_extension.yml': hashlib.sha256((folder / '_extension.yml').read_bytes()).hexdigest()}}
        record.write_text(json.dumps(data))
        self.assertEqual(run(self.root)[0], 0)
        self.assertFalse(folder.exists())

    def test_a_ctm_title_is_enough(self):
        folder = self.root / '_extensions/Erasmus-CTM/ctm-libs'
        write(folder / '_extension.yml', 'title: CTM libraries\nversion: 0.9.0\n')
        run(self.root)
        self.assertFalse(folder.exists())

    def test_the_word_ctm_inside_another_word_or_in_the_description_is_not_enough(self):
        folder = self.root / '_extensions/Erasmus-CTM/ctm-libs'
        write(folder / '_extension.yml', 'title: ctm-libs\nauthor: Someone\ncontributes:\n  note: CTM\n')
        run(self.root)
        self.assertTrue(folder.is_dir())


@unittest.skipUnless(hasattr(os, 'symlink'), 'needs symbolic links')
class Links(unittest.TestCase):
    """Nothing is moved or removed through a symbolic link, or from outside the project."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        if not can_link(self.temp.name):
            self.skipTest('cannot make symbolic links here')
        self.base = Path(self.temp.name)
        self.root = make_project(self.base / 'course', legacy=False)
        self.shared = self.base / 'shared'
        extension(self.shared / 'math-exercise', 'math-exercise')
        extension(self.shared / 'py-exercise', 'py-exercise')

    def test_a_symlinked_owner_folder_is_reported_and_neither_its_target_nor_the_link_changes(self):
        (self.root / '_extensions/Erasmus-CTM').symlink_to(self.shared, target_is_directory=True)
        before = snapshot(self.shared)
        code, out, _ = run(self.root, '--filters')
        self.assertEqual(code, 0, out)
        self.assertEqual(snapshot(self.shared), before)
        self.assertTrue((self.root / '_extensions/Erasmus-CTM').is_symlink())
        self.assertIn('Left in place: _extensions/Erasmus-CTM', out)
        self.assertEqual(backups(self.root), [])

    def test_a_symlinked_component_is_left_and_does_not_empty_its_owner_folder(self):
        owner = self.root / '_extensions/Erasmus-CTM'
        owner.mkdir()
        (owner / 'math-exercise').symlink_to(self.shared / 'math-exercise', target_is_directory=True)
        extension(owner / 'py-exercise', 'py-exercise')
        before = snapshot(self.shared)
        code, out, _ = run(self.root)
        self.assertEqual(code, 0, out)
        self.assertEqual(snapshot(self.shared), before)
        self.assertTrue((owner / 'math-exercise').is_symlink())
        self.assertFalse((owner / 'py-exercise').exists())
        self.assertTrue(owner.is_dir(), 'the owner folder still holds a link')
        self.assertIn('Left in place: _extensions/Erasmus-CTM/math-exercise', out)

    def test_a_component_linked_to_a_folder_inside_the_project_is_left_too(self):
        real = self.root / 'vendor' / 'math-exercise'
        extension(real, 'math-exercise')
        owner = self.root / '_extensions/Erasmus-CTM'
        owner.mkdir()
        (owner / 'math-exercise').symlink_to(real, target_is_directory=True)
        before = snapshot(self.root / 'vendor')
        code, out, _ = run(self.root)
        self.assertEqual(code, 0, out)
        self.assertTrue((owner / 'math-exercise').is_symlink())
        self.assertEqual(snapshot(self.root / 'vendor'), before)
        self.assertIn('a symbolic link', out)
        self.assertEqual(backups(self.root), [])

    def test_an_owner_folder_that_only_holds_a_link_is_never_removed(self):
        owner = self.root / '_extensions/Erasmus-CTM'
        owner.mkdir()
        (owner / 'math-exercise').symlink_to(self.shared / 'math-exercise', target_is_directory=True)
        run(self.root)
        self.assertTrue((owner / 'math-exercise').is_symlink())

    def test_a_symlinked_extensions_folder_is_refused(self):
        project = self.base / 'linked'
        project.mkdir()
        real = make_project(self.base / 'real')
        (project / '_extensions').symlink_to(real / '_extensions', target_is_directory=True)
        before = snapshot(real)
        code, _, err = run(project)
        self.assertEqual(code, 2)
        self.assertIn('symbolic link', err)
        self.assertEqual(snapshot(real), before)

    def test_a_symlinked_page_is_not_rewritten_through_the_link(self):
        outside = self.base / 'outside.qmd'
        write(outside, '---\nfilters: [math-exercise]\n---\n')
        (self.root / 'linked.qmd').symlink_to(outside)
        code, out, _ = run(self.root, '--filters')
        self.assertEqual(code, 3, out)
        self.assertEqual(outside.read_text(), '---\nfilters: [math-exercise]\n---\n')
        self.assertTrue((self.root / 'linked.qmd').is_symlink())
        self.assertIn('linked.qmd', out)
        self.assertEqual(run(self.root, '--check', '--filters')[0], 1)

    def test_a_symlinked_nested_jsxgraph_is_left(self):
        (self.root / '_extensions/jsxgraph/jsxgraph').symlink_to(self.shared / 'math-exercise', target_is_directory=True)
        before = snapshot(self.shared)
        run(self.root)
        self.assertEqual(snapshot(self.shared), before)
        self.assertTrue((self.root / '_extensions/jsxgraph/jsxgraph').is_symlink())

    def test_undo_never_writes_through_a_link(self):
        extension(self.root / '_extensions/Erasmus-CTM/math-exercise', 'math-exercise')
        run(self.root)
        (self.root / '_extensions/Erasmus-CTM').symlink_to(self.shared, target_is_directory=True)
        before = snapshot(self.shared)
        code, _, err = run(self.root, '--undo')
        self.assertEqual(code, 1, err)
        self.assertEqual(snapshot(self.shared), before)


class Undo(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self.temp.name) / 'course')
        write(self.root / 'page.qmd', '---\ntitle: T\nfilters:\n  - Erasmus-CTM/ai-feedback\n  - quizdown\n---\n\nText.\n')
        write(self.root / 'README.txt', 'The course readme.\n')
        write(self.root / 'README.md', '---\nfilters: [math-exercise]\n---\nA readme.\n')
        write(self.root / '_extensions/Erasmus-CTM/math-exercise/README.txt', 'the component readme\n')
        self.addCleanup(self.temp.cleanup)

    def test_undo_brings_everything_back(self):
        before = snapshot(self.root)
        self.assertEqual(run(self.root, '--filters')[0], 0)
        self.assertNotEqual(without_backup(self.root), before)
        code, out, err = run(self.root, '--undo')
        self.assertEqual((code, err), (0, ''), out)
        self.assertEqual(without_backup(self.root), before)
        self.assertEqual((self.root / 'README.txt').read_text(), 'The course readme.\n')
        self.assertIn('moved back 6 folders', out)
        self.assertIn('restored 2 files', out)
        backup, = backups(self.root)
        self.assertIn('undone', (backup / 'README.txt').read_text())

    def test_a_backup_that_is_undone_is_not_the_newest_any_more(self):
        run(self.root)
        run(self.root, '--undo')
        code, out, _ = run(self.root, '--undo')
        self.assertEqual(code, 0)
        self.assertIn('Nothing to undo', out)

    def test_undo_works_for_the_default_run_too(self):
        before = snapshot(self.root)
        run(self.root)
        self.assertEqual(run(self.root, '--undo')[0], 0)
        self.assertEqual(without_backup(self.root), before)

    def test_undo_by_stamp_and_unknown_stamp(self):
        before = snapshot(self.root)
        run(self.root)
        stamp = backups(self.root)[0].name
        code, _, _ = run(self.root, '--undo', 'no-such-stamp')
        self.assertEqual(code, 1)
        self.assertEqual(run(self.root, '--undo', stamp)[0], 0)
        self.assertEqual(without_backup(self.root), before)

    def test_undo_refuses_when_a_target_exists_and_changes_nothing(self):
        run(self.root)
        extension(self.root / '_extensions/Erasmus-CTM/math-exercise', 'math-exercise', '9.9.9')
        before = snapshot(self.root)
        code, out, err = run(self.root, '--undo')
        self.assertEqual(code, 1)
        self.assertIn('_extensions/Erasmus-CTM/math-exercise', err)
        self.assertIn('exists in the project already', err)
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual((self.root / '_extensions/Erasmus-CTM/math-exercise/_extension.yml').read_text().count('9.9.9'), 1)

    def test_undo_refuses_to_overwrite_a_page_edited_since(self):
        run(self.root, '--filters')
        (self.root / 'page.qmd').write_text('---\ntitle: Edited since\n---\n')
        before = snapshot(self.root)
        code, _, err = run(self.root, '--undo')
        self.assertEqual(code, 1)
        self.assertIn('page.qmd', err)
        self.assertIn('not overwritten', err)
        self.assertEqual(snapshot(self.root), before)

    def test_undo_refuses_a_tampered_record(self):
        run(self.root)
        backup, = backups(self.root)
        manifest = json.loads((backup / 'manifest.json').read_text())
        manifest['moved'][0]['path'] = '../escape'
        (backup / 'manifest.json').write_text(json.dumps(manifest))
        before = snapshot(self.root)
        code, _, err = run(self.root, '--undo')
        self.assertEqual(code, 1)
        self.assertIn('unusable', err)
        self.assertEqual(snapshot(self.root), before)

    def test_undo_dry_run_changes_nothing(self):
        run(self.root, '--filters')
        before = snapshot(self.root)
        code, out, _ = run(self.root, '--undo', '--dry-run')
        self.assertEqual(code, 0)
        self.assertIn('Would undo', out)
        self.assertEqual(snapshot(self.root), before)

    def test_undo_is_not_combined_with_other_modes(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            run(self.root, '--undo', '--check')

    def test_undo_without_a_backup_says_so(self):
        code, out, _ = run(self.root, '--undo')
        self.assertEqual(code, 0)
        self.assertIn('Nothing to undo', out)

    def test_without_a_stamp_the_newest_backup_is_undone(self):
        run(self.root)                                 # backup 1: the folders, page.qmd
        extension(self.root / '_extensions/someone/py-exercise', 'py-exercise')
        write(self.root / 'late.qmd', '---\nfilters: [ai-feedback]\n---\n')
        run(self.root)                                 # backup 2: someone/py-exercise, late.qmd
        self.assertEqual(len(backups(self.root)), 2)
        self.assertEqual(run(self.root, '--undo')[0], 0)
        self.assertTrue((self.root / '_extensions/someone/py-exercise/_extension.yml').is_file())
        self.assertIn('ai-feedback', (self.root / 'late.qmd').read_text())
        self.assertFalse((self.root / '_extensions/Erasmus-CTM/math-exercise').exists(), 'the older backup stays in effect')
        self.assertEqual(run(self.root, '--undo')[0], 0)
        self.assertTrue((self.root / '_extensions/Erasmus-CTM/math-exercise/_extension.yml').is_file())

    def test_a_second_migration_after_the_undo_works(self):
        run(self.root, '--filters')
        run(self.root, '--undo')
        self.assertEqual(run(self.root, '--filters')[0], 0)
        self.assertEqual(len(backups(self.root)), 2)
        self.assertEqual(run(self.root, '--undo')[0], 0)


class UndoBookkeeping(unittest.TestCase):
    """What an undo does when the project changed, stops halfway, or is interrupted."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self.temp.name) / 'course')
        write(self.root / 'page.qmd', '---\nfilters:\n  - Erasmus-CTM/ai-feedback\n---\n')
        write(self.root / 'Qmd/deep.qmd', '---\nfilters: [ai-feedback]\n---\n')
        self.addCleanup(self.temp.cleanup)
        self.before = snapshot(self.root)

    def count_calls(self, real, fail_at, error=OSError):
        calls = [0]

        def wrapper(*args, **kwargs):
            calls[0] += 1
            if calls[0] == fail_at:
                raise error(13, 'Access is denied (injected)')
            return real(*args, **kwargs)
        return wrapper

    def test_a_rewritten_page_that_is_gone_stops_the_undo_before_anything_moves(self):  # U3
        run(self.root)
        (self.root / 'Qmd/deep.qmd').unlink()
        shutil.rmtree(str(self.root / 'Qmd'))
        after_loss = snapshot(self.root)
        code, _, err = run(self.root, '--undo')
        self.assertEqual(code, 1)
        self.assertIn('Qmd/deep.qmd: missing in the project', err)
        self.assertEqual(snapshot(self.root), after_loss, 'nothing may change')
        self.assertFalse((self.root / '_extensions/Erasmus-CTM/math-exercise').exists())
        # The page is back (as migrated): the same undo now goes through.
        write(self.root / 'Qmd/deep.qmd', '---\nfilters: [ctm-libs]\n---\n')
        self.assertEqual(run(self.root, '--undo')[0], 0)
        self.assertEqual(without_backup(self.root), self.before)

    def test_the_refusal_says_how_to_continue_and_the_advice_works(self):
        run(self.root)
        backup, = backups(self.root)
        shutil.rmtree(str(self.root / 'Qmd'))
        before = snapshot(self.root)
        code, _, err = run(self.root, '--undo')
        self.assertEqual(code, 1)
        advice = f'copy the saved original from .ctm-migration-backup/{backup.name}/files/Qmd/deep.qmd back to Qmd/deep.qmd'
        self.assertIn(advice, err)
        self.assertIn('then run', err)
        self.assertIn('--undo ' + backup.name + ' again', err)
        self.assertEqual(snapshot(self.root), before)
        # Follow it: create the folder, copy the saved original back, undo again.
        (self.root / 'Qmd').mkdir()
        shutil.copy(str(backup / 'files/Qmd/deep.qmd'), str(self.root / 'Qmd/deep.qmd'))
        code, out, err = run(self.root, '--undo', backup.name)
        self.assertEqual((code, err), (0, ''), out)
        self.assertEqual(without_backup(self.root), self.before)

    def test_a_second_undo_resumes_where_the_first_stopped(self):
        run(self.root, '--filters')
        with mock.patch.object(migrate.shutil, 'move', self.count_calls(shutil.move, 3)):
            code, _, err = run(self.root, '--undo')
        self.assertEqual(code, 1)
        self.assertIn('Undo stopped', err)
        backup, = backups(self.root)
        manifest = json.loads((backup / 'manifest.json').read_text())
        self.assertEqual([m.get('undone', False) for m in manifest['moved']], [True, True, False, False, False, False])
        self.assertEqual(manifest['state'], 'undo in progress')
        self.assertTrue((self.root / '_extensions/Erasmus-CTM/ai-feedback/_extension.yml').is_file())
        code, out, err = run(self.root, '--undo')
        self.assertEqual((code, err), (0, ''), out)
        self.assertEqual(without_backup(self.root), self.before)
        self.assertEqual(json.loads((backup / 'manifest.json').read_text())['state'], 'undone')

    def test_a_failed_page_restore_is_resumed_too(self):
        run(self.root, '--filters')
        with mock.patch.object(migrate, 'write_atomic', self.count_calls(migrate.write_atomic, 2)):
            self.assertEqual(run(self.root, '--undo')[0], 1)
        self.assertEqual(run(self.root, '--undo')[0], 0)
        self.assertEqual(without_backup(self.root), self.before)

    def test_ctrl_c_after_a_move_but_before_its_record_loses_no_folder(self):  # U8
        real, calls = shutil.move, [0]

        def move_then_interrupt(src, dst):
            result = real(src, dst)
            calls[0] += 1
            if calls[0] == 2:
                raise KeyboardInterrupt
            return result
        with mock.patch.object(migrate.shutil, 'move', move_then_interrupt):
            with self.assertRaises(KeyboardInterrupt):
                run(self.root)
        backup, = backups(self.root)
        manifest = json.loads((backup / 'manifest.json').read_text())
        self.assertEqual([(m['started'], m['done']) for m in manifest['moved']][:3], [(True, True), (True, False), (False, False)])
        self.assertEqual(manifest['state'], 'interrupted')
        self.assertTrue((backup / 'files' / manifest['moved'][1]['path']).is_dir(), 'the folder is in the backup')
        code, out, _ = run(self.root, '--undo')
        self.assertEqual(code, 0, out)
        self.assertEqual(without_backup(self.root), self.before)

    def test_ctrl_c_while_a_page_is_written_is_undone_too(self):
        real, calls = migrate.write_atomic, [0]

        def write_then_interrupt(path, data, root):
            real(path, data, root)
            calls[0] += 1
            raise KeyboardInterrupt
        with mock.patch.object(migrate, 'write_atomic', write_then_interrupt):
            with self.assertRaises(KeyboardInterrupt):
                run(self.root)
        self.assertEqual(run(self.root, '--undo')[0], 0)
        self.assertEqual(without_backup(self.root), self.before)

    def test_a_failed_write_leaves_no_temporary_file(self):  # U9
        real, calls = os.replace, [0]

        def replace(a, b):
            calls[0] += 1
            if calls[0] == 2:
                raise PermissionError(13, 'Access is denied', b)
            return real(a, b)
        with mock.patch.object(migrate.os, 'replace', replace):
            code, _, err = run(self.root)
        self.assertEqual(code, 1)
        self.assertIn('Stopped by an error', err)
        self.assertEqual(list(self.root.rglob('*.ctm-migrate.tmp')), [])
        self.assertEqual(run(self.root, '--undo')[0], 0)
        self.assertEqual(without_backup(self.root), self.before)
        self.assertEqual(list(self.root.rglob('*.ctm-migrate.tmp')), [])

    def test_undo_still_works_when_the_package_is_gone(self):
        run(self.root)
        shutil.rmtree(str(self.root / '_extensions/ctm-assessment'))
        code, out, err = run(self.root, '--undo')
        self.assertEqual((code, err), (0, ''), out)
        self.assertTrue((self.root / '_extensions/Erasmus-CTM/math-exercise/_extension.yml').is_file())
        self.assertEqual(run(self.root, '--check')[0], 2, 'the other modes still need the package')


class UndoRecord(unittest.TestCase):
    """A manifest that is missing, damaged or hostile is an error, never a traceback or a silent no-op."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self.temp.name) / 'course')
        write(self.root / 'page.qmd', '---\nfilters: [ai-feedback]\n---\n')
        self.addCleanup(self.temp.cleanup)
        run(self.root)
        self.backup, = backups(self.root)
        self.manifest = self.backup / 'manifest.json'

    def damaged(self, change):
        record = json.loads(self.manifest.read_text())
        change(record)
        self.manifest.write_text(json.dumps(record))
        before = snapshot(self.root)
        code, out, err = run(self.root, '--undo')
        self.assertEqual(code, 1, out + err)
        self.assertIn('unusable', err)
        self.assertNotIn('Traceback', err)
        self.assertEqual(snapshot(self.root), before)
        return err

    def test_invalid_json_and_a_missing_manifest(self):
        self.manifest.write_text('{not json')
        before = snapshot(self.root)
        code, out, err = run(self.root, '--undo')
        self.assertEqual((code, 'unusable' in err, 'Nothing to undo' in out), (1, True, False))
        self.assertEqual(run(self.root, '--undo', self.backup.name)[0], 1)
        self.assertEqual(snapshot(self.root), before)
        self.manifest.unlink()
        self.assertEqual(run(self.root, '--undo')[0], 1)

    def test_a_record_without_new_sha256(self):
        err = self.damaged(lambda r: r['rewritten'][0].pop('new_sha256'))
        self.assertIn('new_sha256', err)

    def test_other_damage(self):
        self.damaged(lambda r: r.pop('moved'))
        self.damaged(lambda r: r.update(moved=['not a dict']))
        self.damaged(lambda r: r['rewritten'][0].update(original_sha256='abc'))
        self.damaged(lambda r: r.update(state=3))

    def test_unsafe_paths_are_refused(self):
        for bad in ('../escape', '/etc/passwd', 'C:\\Windows', '\\\\server\\share\\x', 'a\\..\\b', 'C:relative', ''):
            self.damaged(lambda r, bad=bad: r['moved'][0].update(path=bad))

    def test_safe_relative(self):
        for good in ('page.qmd', '_extensions/Erasmus-CTM/math-exercise', 'a b/c.qmd'):
            self.assertTrue(migrate.safe_relative(good), good)
        for bad in ('', '..', 'a/../b', '/abs', 'C:/x', 'C:x', '\\\\host\\share', 'a\\..\\b', None, 3):
            self.assertFalse(migrate.safe_relative(bad), bad)

    def test_a_damaged_record_does_not_hide_behind_an_older_good_one(self):
        # The newest backup is the one that is looked at; if it is unusable, say so.
        run(self.root, '--undo')
        write(self.root / '_extensions/someone/py-exercise/_extension.yml', 'title: py-exercise\nauthor: CTM team\n')
        run(self.root)
        newest = backups(self.root)[-1]
        (newest / 'manifest.json').write_text('[]')
        code, _, err = run(self.root, '--undo')
        self.assertEqual(code, 1)
        self.assertIn(newest.name, err)

    def test_a_named_backup_that_is_not_a_folder_is_not_found(self):
        code, out, _ = run(self.root, '--undo', '../course')
        self.assertEqual(code, 1)
        self.assertIn('no backup', out)


class PrefixedEntries(unittest.TestCase):
    """`<prefix>/<component>` is rewritten only when that folder moves or is absent (K1, K2)."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self.temp.name) / 'course', legacy=False)
        self.addCleanup(self.temp.cleanup)

    def test_owner_prefixed_assessment_is_moved_and_filter_repaired(self):
        old = self.root / '_extensions/Erasmus-CTM/ctm-assessment'
        third_party = self.root / '_extensions/other/ctm-assessment'
        extension(old, 'CTM Assessment')
        extension(third_party, 'CTM Assessment', author='Other teacher')
        config = self.root / '_quarto.yml'
        write(config, 'filters: [Erasmus-CTM/ctm-assessment, other/ctm-assessment]\n')
        self.assertEqual(run(self.root, '--check')[0], 1)
        code, report, _ = run(self.root)
        self.assertEqual(code, 0, report)
        self.assertFalse(old.exists())
        self.assertTrue((third_party / '_extension.yml').is_file())
        self.assertTrue((backups(self.root)[0] / 'files/_extensions/Erasmus-CTM/ctm-assessment/_extension.yml').is_file())
        self.assertEqual(config.read_text(), 'filters: [ctm-assessment, other/ctm-assessment]\n')
        self.assertEqual(run(self.root, '--check')[0], 0)

    def test_an_executable_filter_of_that_name_is_left(self):  # K1
        write(self.root / 'filters/math-exercise', '#!/bin/sh\ncat\n')
        write(self.root / 'Qmd/filters/pyodide-interaktiv', '#!/bin/sh\ncat\n')
        page = '---\nfilters: [filters/math-exercise]\n---\n'
        local = '---\nfilters: [filters/pyodide-interaktiv]\n---\n'
        write(self.root / 'page.qmd', page)
        write(self.root / 'Qmd/local.qmd', local)
        for flags in ((), ('--filters',)):
            code, out, _ = run(self.root, *flags)
            self.assertEqual(code, 3, out)
            self.assertEqual((self.root / 'page.qmd').read_text(), page)
            self.assertEqual((self.root / 'Qmd/local.qmd').read_text(), local)
            self.assertIn('filters/math-exercise is left in the list', out)
            self.assertIn('a file filters/math-exercise exists', out)
            self.assertIn('Qmd/local.qmd', out)
            self.assertEqual(run(self.root, '--check', *flags)[0], 1)

    def test_only_a_file_blocks_a_folder_of_that_name_does_not(self):  # D1
        (self.root / 'ai-feedback').mkdir()
        write(self.root / 'ai-feedback/notes.qmd', 'A content section.\n')
        (self.root / 'Qmd').mkdir()
        (self.root / 'Qmd/ai-feedback').mkdir()
        write(self.root / 'p.qmd', '---\nfilters: [pyodide-interaktiv, ai-feedback]\n---\n')
        write(self.root / 'Qmd/q.qmd', '---\nfilters: [Erasmus-CTM/pyodide-interaktiv]\n---\n')
        code, out, _ = run(self.root)
        self.assertEqual(code, 0, out)
        self.assertEqual((self.root / 'p.qmd').read_text(), '---\nfilters: [pyodide-interaktiv, ctm-libs]\n---\n')
        self.assertTrue((self.root / 'ai-feedback/notes.qmd').is_file())

    @unittest.skipUnless(hasattr(os, 'symlink'), 'needs symbolic links')
    def test_a_regular_file_and_a_link_to_a_file_block(self):
        write(self.root / 'real-file', '#!/bin/sh\ncat\n')
        try:
            (self.root / 'ai-feedback').symlink_to(self.root / 'real-file')
        except (OSError, NotImplementedError):
            self.skipTest('cannot make symbolic links here')
        write(self.root / 'filters/math-exercise', '#!/bin/sh\ncat\n')
        page = '---\nfilters: [ai-feedback, filters/math-exercise]\n---\n'
        write(self.root / 'p.qmd', page)
        code, out, _ = run(self.root)
        self.assertEqual(code, 3, out)
        self.assertEqual((self.root / 'p.qmd').read_text(), page)
        self.assertIn('a file ai-feedback exists', out)
        self.assertIn('a file filters/math-exercise exists', out)

    def test_a_third_party_folder_that_stays_is_left(self):  # K2
        extension(self.root / '_extensions/acme/math-exercise', 'math-exercise', author='Acme University')
        page = '---\nfilters: [acme/math-exercise, Erasmus-CTM/py-exercise]\n---\n'
        write(self.root / 'page.qmd', page)
        for flags, expected in (((), '[acme/math-exercise, py-exercise]'), (('--filters',), '[acme/math-exercise, ctm-assessment]')):
            write(self.root / 'page.qmd', page)
            code, out, _ = run(self.root, *flags)
            self.assertEqual(code, 3, out)
            self.assertEqual((self.root / 'page.qmd').read_text(), f'---\nfilters: {expected}\n---\n', flags)
            self.assertIn('_extensions/acme/math-exercise is not moved and stays', out)
            self.assertTrue((self.root / '_extensions/acme/math-exercise/_extension.yml').is_file())
            run(self.root, '--undo')

    def test_the_same_in_a_block_list(self):
        extension(self.root / '_extensions/acme/py-exercise', 'py-exercise', author='Acme')
        text = 'filters:\n  - acme/py-exercise\n  - Erasmus-CTM/math-exercise\n'
        write(self.root / '_quarto.yml', text)
        run(self.root)
        self.assertEqual((self.root / '_quarto.yml').read_text(), 'filters:\n  - acme/py-exercise\n  - math-exercise\n')

    def test_a_folder_that_moves_or_is_absent_is_rewritten(self):
        extension(self.root / '_extensions/Erasmus-CTM/math-exercise', 'math-exercise')
        write(self.root / 'page.qmd', '---\nfilters: [Erasmus-CTM/math-exercise, Erasmus-CTM/pyodide-interaktiv]\n---\n')
        code, out, _ = run(self.root)
        self.assertEqual(code, 0, out)
        self.assertEqual((self.root / 'page.qmd').read_text(), '---\nfilters: [math-exercise, pyodide-interaktiv]\n---\n')

    def test_a_retired_name_follows_the_same_rule(self):
        extension(self.root / '_extensions/ai-feedback', 'ai-feedback', author='Someone Else')  # a fork that stays
        write(self.root / 'page.qmd', '---\nfilters: [ai-feedback]\n---\n')
        code, out, _ = run(self.root)
        self.assertEqual(code, 3, out)
        self.assertIn('ai-feedback', (self.root / 'page.qmd').read_text())
        self.assertIn('_extensions/ai-feedback is not moved and stays', out)

    def test_policy_without_a_project_does_not_check(self):
        text = 'filters: [Erasmus-CTM/math-exercise]\n'
        self.assertEqual(migrate.rewrite_text(text, False, policy=migrate.Policy(collapse=False))[0], 'filters: [math-exercise]\n')

    def test_policy_blocked(self):
        extension(self.root / '_extensions/Erasmus-CTM/math-exercise', 'math-exercise')
        stays = migrate.Policy(collapse=False, root=self.root, moving=())
        moves = migrate.Policy(collapse=False, root=self.root, moving={'_extensions/Erasmus-CTM/math-exercise'})
        self.assertIn('stays', stays.blocked('Erasmus-CTM/math-exercise', None))
        self.assertIsNone(moves.blocked('Erasmus-CTM/math-exercise', None))
        self.assertIsNone(moves.blocked('math-exercise', None), 'a plain name is the extension itself')
        self.assertIsNone(stays.blocked('Erasmus-CTM/py-exercise', None), 'absent')


class ExitStatus(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self.temp.name) / 'course')
        self.addCleanup(self.temp.cleanup)

    def test_hand_edits_after_the_safe_work_exit_three(self):
        write(self.root / 'multi.qmd', '---\nfilters: [ai-feedback,\n  quizdown]\n---\n')
        code, out, _ = run(self.root)
        self.assertEqual(code, 3)
        self.assertFalse((self.root / '_extensions/Erasmus-CTM/math-exercise').exists(), 'the safe work was done')
        self.assertIn('exit status 3', out)
        self.assertIn('Needs your attention, edit by hand: multi.qmd', out)

    def test_dry_run_and_clean_runs_exit_zero(self):
        write(self.root / 'multi.qmd', '---\nfilters: [ai-feedback,\n  quizdown]\n---\n')
        self.assertEqual(run(self.root, '--dry-run')[0], 0)
        (self.root / 'multi.qmd').unlink()
        self.assertEqual(run(self.root)[0], 0)

    def test_nothing_to_move_but_something_to_edit_exits_three(self):
        run(self.root)
        write(self.root / 'q.qmd', '---\n"filters": [ai-feedback]\n---\n')
        code, out, _ = run(self.root)
        self.assertEqual(code, 3)
        self.assertIn('Nothing to move or rewrite', out)

    def test_the_check_hint_for_a_nested_install_says_to_move_it_by_hand(self):
        run(self.root)
        extension(self.root / 'unit/_extensions/Erasmus-CTM/math-exercise', 'math-exercise')
        code, out, _ = run(self.root, '--check')
        self.assertEqual(code, 1)
        self.assertNotIn('Run:', out)
        self.assertIn('by hand', out)
        extension(self.root / '_extensions/Erasmus-CTM/py-exercise', 'py-exercise')
        out = run(self.root, '--check')[1]
        self.assertIn('Run: ', out)
        self.assertIn('by hand', out)


class PartialFailure(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self.temp.name) / 'course')
        write(self.root / 'page.qmd', '---\nfilters:\n  - Erasmus-CTM/ai-feedback\n---\n')
        self.addCleanup(self.temp.cleanup)

    def fail_on(self, name, call, error=None):
        real, count = getattr(migrate, name) if name != 'move' else shutil.move, [0]

        def flaky(*args, **kwargs):
            count[0] += 1
            if count[0] == call:
                raise OSError(13, 'Permission denied (injected)') if error is None else error()
            return real(*args, **kwargs)
        return flaky

    def test_a_failed_move_stops_names_what_moved_and_the_way_back(self):
        before = snapshot(self.root)
        with mock.patch.object(migrate.shutil, 'move', self.fail_on('move', 3)):
            code, out, err = run(self.root, '--filters')
        self.assertEqual(code, 1)
        self.assertIn('Stopped by an error', err)
        self.assertIn('Permission denied (injected)', err)
        self.assertIn('--undo', err)
        backup, = backups(self.root)
        self.assertIn(backup.name, err)
        self.assertEqual((self.root / 'page.qmd').read_bytes(), b'---\nfilters:\n  - Erasmus-CTM/ai-feedback\n---\n', 'no page is rewritten after a failed move')
        manifest = json.loads((backup / 'manifest.json').read_text())
        self.assertEqual([m['done'] for m in manifest['moved']], [True, True, False, False, False, False])
        note = (backup / 'README.txt').read_text()
        self.assertIn('stopped by an error', note)
        self.assertIn('moved (done): ' + manifest['moved'][0]['path'], note)
        self.assertIn('moved (started, not finished): ' + manifest['moved'][2]['path'], note)
        self.assertIn('moved (not yet): ' + manifest['moved'][3]['path'], note)
        for entry in manifest['moved']:
            self.assertEqual((self.root / entry['path']).exists(), not entry['done'], entry['path'])
        self.assertEqual(run(self.root, '--undo')[0], 0)
        self.assertEqual(without_backup(self.root), {k: v for k, v in before.items()})

    def test_the_record_follows_every_move_even_when_the_run_is_killed(self):
        # An interrupt (Ctrl-C) is not an OSError: only what was saved after each step is left.
        with mock.patch.object(migrate.shutil, 'move', self.fail_on('move', 3, KeyboardInterrupt)):
            with self.assertRaises(KeyboardInterrupt):
                run(self.root)
        backup, = backups(self.root)
        manifest = json.loads((backup / 'manifest.json').read_text())
        self.assertEqual([m['done'] for m in manifest['moved']], [True, True, False, False, False, False])
        self.assertEqual(run(self.root, '--undo')[0], 0)
        self.assertTrue((self.root / '_extensions/Erasmus-CTM/ai-feedback/_extension.yml').is_file())

    def test_the_record_is_written_before_the_first_move(self):
        seen = []
        real = shutil.move

        def look(*args, **kwargs):
            if not seen:
                backup, = backups(self.root)
                seen.append(((backup / 'README.txt').is_file(), (backup / 'manifest.json').is_file()))
            return real(*args, **kwargs)
        with mock.patch.object(migrate.shutil, 'move', look):
            run(self.root)
        self.assertEqual(seen, [(True, True)])

    def test_a_failed_rewrite_stops_and_the_undo_restores_the_pages_already_written(self):
        write(self.root / 'a.qmd', '---\nfilters: [math-exercise]\n---\n')
        write(self.root / 'b.qmd', '---\nfilters: [math-exercise]\n---\n')
        before = snapshot(self.root)
        with mock.patch.object(migrate, 'write_atomic', self.fail_on('write_atomic', 2)):
            code, _, err = run(self.root, '--filters')
        self.assertEqual(code, 1)
        self.assertIn('Rewritten so far: a.qmd', err)
        self.assertEqual(run(self.root, '--undo')[0], 0)
        self.assertEqual(without_backup(self.root), before)


@unittest.skipUnless(hasattr(os, 'symlink'), 'needs symbolic links')
class TemporaryName(unittest.TestCase):
    """A page is rewritten through a temporary file that is created new: nothing already on disk is
    written to, replaced or consumed, whatever its name, and a target that changed is not replaced."""

    PAGE = '---\ntitle: T\nfilters:\n  - Erasmus-CTM/math-exercise\n---\n\nText.\n'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        if not can_link(self.temp.name):
            self.skipTest('cannot make symbolic links here')
        self.base = Path(self.temp.name)
        self.root = make_project(self.base / 'course')
        write(self.root / 'index.qmd', self.PAGE)
        self.outside = self.base / 'outside'
        write(self.outside / 'victim.txt', 'not part of the project\n')

    def test_a_link_in_the_place_of_the_old_fixed_name_is_not_followed_and_undo_works(self):
        trap = self.root / 'index.qmd.ctm-migrate.tmp'
        trap.symlink_to(self.outside / 'victim.txt')
        before = snapshot(self.outside)
        code, out, err = run(self.root, '--filters')
        self.assertEqual((code, err), (0, ''), out)
        self.assertEqual(snapshot(self.outside), before)
        self.assertEqual((self.outside / 'victim.txt').read_text(), 'not part of the project\n')
        self.assertTrue(trap.is_symlink())
        self.assertEqual(os.readlink(trap), str(self.outside / 'victim.txt'))
        page = self.root / 'index.qmd'
        self.assertFalse(page.is_symlink())
        self.assertIn('ctm-assessment', page.read_text())
        code, out, err = run(self.root, '--undo')
        self.assertEqual((code, err), (0, ''), out)
        self.assertEqual(page.read_text(), self.PAGE)
        self.assertFalse(page.is_symlink())
        self.assertEqual(snapshot(self.outside), before)

    def test_a_users_file_with_the_old_temporary_name_is_kept_and_undo_works(self):
        mine = self.root / '_quarto.yml.ctm-migrate.tmp'
        write(mine, 'my notes, keep\n')
        write(self.root / '_quarto.yml', 'project:\n  type: default\nfilters:\n  - Erasmus-CTM/py-exercise\n')
        original = (self.root / '_quarto.yml').read_text()
        code, out, err = run(self.root, '--filters')
        self.assertEqual((code, err), (0, ''), out)
        self.assertEqual(mine.read_text(), 'my notes, keep\n')
        self.assertIn('ctm-assessment', (self.root / '_quarto.yml').read_text())
        code, out, err = run(self.root, '--undo')
        self.assertEqual((code, err), (0, ''), out)
        self.assertEqual((self.root / '_quarto.yml').read_text(), original)
        self.assertEqual(mine.read_text(), 'my notes, keep\n')

    def test_the_temporary_file_is_new_and_leaves_no_trace(self):
        seen = []
        real = os.replace

        def replace(source, target):
            seen.append(Path(source))
            return real(source, target)
        with mock.patch.object(migrate.os, 'replace', replace):
            self.assertEqual(run(self.root, '--filters')[0], 0)
        self.assertTrue(seen)
        for source in seen:
            self.assertNotEqual(source.name, 'index.qmd.ctm-migrate.tmp')
            self.assertTrue(source.name.endswith('.ctm-migrate.tmp'))
        self.assertEqual(list(self.root.rglob('*.ctm-migrate.tmp')), [])

    def test_a_target_that_became_a_link_before_the_rename_is_not_replaced(self):
        page = self.root / 'index.qmd'
        real = shutil.copymode

        def copymode_then_swap(source, target):
            real(source, target)
            page.unlink()
            page.symlink_to(self.outside / 'victim.txt')
        with mock.patch.object(migrate.shutil, 'copymode', copymode_then_swap):
            with self.assertRaises(OSError):
                migrate.write_atomic(page, b'rewritten\n', self.root)
        self.assertTrue(page.is_symlink())
        self.assertEqual((self.outside / 'victim.txt').read_text(), 'not part of the project\n')
        self.assertEqual(list(self.root.glob('*.ctm-migrate.tmp')), [])

    def test_a_target_that_became_a_link_to_a_file_inside_the_project_is_not_replaced_either(self):
        page = self.root / 'index.qmd'
        other = self.root / 'other.qmd'
        write(other, 'another page\n')
        real = shutil.copymode

        def copymode_then_swap(source, target):
            real(source, target)
            page.unlink()
            page.symlink_to(other)
        with mock.patch.object(migrate.shutil, 'copymode', copymode_then_swap):
            with self.assertRaises(OSError):
                migrate.write_atomic(page, b'rewritten\n', self.root)
        self.assertTrue(page.is_symlink())
        self.assertEqual(other.read_text(), 'another page\n')
        self.assertEqual(list(self.root.glob('*.ctm-migrate.tmp')), [])

    def test_a_target_that_vanished_before_the_rename_is_not_created(self):
        page = self.root / 'index.qmd'
        real = shutil.copymode

        def copymode_then_remove(source, target):
            real(source, target)
            page.unlink()
        with mock.patch.object(migrate.shutil, 'copymode', copymode_then_remove):
            with self.assertRaises(OSError):
                migrate.write_atomic(page, b'rewritten\n', self.root)
        self.assertFalse(page.exists() or page.is_symlink())
        self.assertEqual(list(self.root.glob('*.ctm-migrate.tmp')), [])

    def test_a_target_that_resolves_outside_the_project_is_not_replaced(self):
        (self.root / 'linked').symlink_to(self.outside, target_is_directory=True)
        with self.assertRaises(OSError):
            migrate.write_atomic(self.root / 'linked' / 'victim.txt', b'rewritten\n', self.root)
        self.assertEqual((self.outside / 'victim.txt').read_text(), 'not part of the project\n')
        self.assertEqual(list(self.outside.glob('*.ctm-migrate.tmp')), [])

    def test_no_temporary_file_is_created_for_a_target_that_is_not_in_the_project(self):
        (self.root / 'linked').symlink_to(self.outside, target_is_directory=True)
        (self.root / 'direct.qmd').symlink_to(self.outside / 'victim.txt')
        (self.root / 'missing.qmd').write_text('x')
        (self.root / 'missing.qmd').unlink()
        created = []
        before = snapshot(self.outside)
        real = migrate.tempfile.mkstemp

        def record(*args, **kwargs):
            created.append(kwargs.get('dir'))
            return real(*args, **kwargs)
        with mock.patch.object(migrate.tempfile, 'mkstemp', side_effect=record):
            for target in (self.root / 'linked' / 'victim.txt', self.root / 'direct.qmd', self.root / 'missing.qmd'):
                with self.assertRaises(OSError):
                    migrate.write_atomic(target, b'rewritten\n', self.root)
        self.assertEqual(created, [], 'a temporary file was created before the target was checked')
        self.assertEqual(snapshot(self.outside), before)

    def test_a_target_that_is_not_a_regular_file_is_not_replaced(self):
        folder = self.root / 'folder.qmd'
        folder.mkdir()
        with self.assertRaises(OSError):
            migrate.write_atomic(folder, b'rewritten\n', self.root)
        self.assertTrue(folder.is_dir())
        self.assertEqual(list(self.root.glob('*.ctm-migrate.tmp')), [])

    def test_a_failed_write_of_the_bytes_leaves_no_temporary_file(self):
        page = self.root / 'index.qmd'

        class Broken:
            def __len__(self):
                return 1

        with self.assertRaises(Exception):
            migrate.write_atomic(page, Broken(), self.root)
        self.assertEqual(page.read_text(), self.PAGE)
        self.assertEqual(list(self.root.glob('*.ctm-migrate.tmp')), [])

    def test_a_failed_rename_leaves_no_temporary_file_and_the_page_unchanged(self):
        with mock.patch.object(migrate.os, 'replace', side_effect=PermissionError(13, 'Access is denied')):
            with self.assertRaises(PermissionError):
                migrate.write_atomic(self.root / 'index.qmd', b'rewritten\n', self.root)
        self.assertEqual((self.root / 'index.qmd').read_text(), self.PAGE)
        self.assertEqual(list(self.root.glob('*.ctm-migrate.tmp')), [])


class Modes(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self.temp.name) / 'course')
        write(self.root / 'page.qmd', '---\ntitle: T\nfilters:\n  - Erasmus-CTM/pyodide-interaktiv\n  - quizdown\n---\n\nText.\n')
        self.addCleanup(self.temp.cleanup)

    def test_dry_run_changes_nothing_and_says_what_it_would_do(self):
        before = snapshot(self.root)
        code, out, _ = run(self.root, '--dry-run', '--filters')
        self.assertEqual(code, 0)
        self.assertEqual(snapshot(self.root), before)
        self.assertIn('Would move 6 old installs', out)
        self.assertIn('Would rewrite filters in 1 file', out)
        self.assertIn('page.qmd: Erasmus-CTM/pyodide-interaktiv -> ctm-assessment', out)
        self.assertFalse((self.root / '.ctm-migration-backup').exists())

    def test_check_changes_nothing_and_exits_one_while_old_installs_remain(self):
        before = snapshot(self.root)
        code, out, _ = run(self.root, '--check')
        self.assertEqual(code, 1)
        self.assertEqual(snapshot(self.root), before)
        self.assertIn('old install: _extensions/Erasmus-CTM/py-exercise', out)
        self.assertIn('old install: _extensions/jsxgraph/jsxgraph', out)
        self.assertIn('old filter entries: page.qmd', out, 'a prefixed name is repaired without --filters')

    def test_check_passes_after_the_migration_and_with_filters_only_when_pages_are_clean(self):
        write(self.root / 'plain.qmd', '---\nfilters: [pyodide-interaktiv, math-exercise]\n---\n')
        run(self.root)
        self.assertEqual(run(self.root, '--check')[0], 0, 'plain package names are fine')
        code, out, _ = run(self.root, '--check', '--filters')
        self.assertEqual(code, 1)
        self.assertIn('old filter entries: plain.qmd', out)
        run(self.root, '--filters')
        self.assertEqual(run(self.root, '--check', '--filters')[0], 0)

    def test_check_fails_for_a_retired_name_even_without_filters(self):
        write(self.root / 'af.qmd', '---\nfilters: [ai-feedback]\n---\n')
        run(self.root, '--dry-run')
        code, out, _ = run(self.root, '--check')
        self.assertEqual(code, 1)
        self.assertIn('af.qmd', out)

    def test_a_second_run_does_nothing(self):
        self.assertEqual(run(self.root, '--filters')[0], 0)
        first = snapshot(self.root)
        code, out, _ = run(self.root, '--filters')
        self.assertEqual(code, 0)
        self.assertIn('Nothing to do', out)
        self.assertEqual(snapshot(self.root), first)
        self.assertEqual(len(backups(self.root)), 1)

    def test_without_filters_only_what_would_break_or_relies_on_the_fallback_changes(self):
        write(self.root / 'plain.qmd', '---\nfilters: [pyodide-interaktiv, math-exercise]\n---\n')
        write(self.root / 'af.qmd', '---\nfilters:\n  - Erasmus-CTM/pyodide-interaktiv\n  - Erasmus-CTM/ai-feedback\n---\n')
        plain = (self.root / 'plain.qmd').read_bytes()
        code, out, _ = run(self.root)
        self.assertEqual(code, 0, out)
        self.assertEqual((self.root / 'plain.qmd').read_bytes(), plain)
        self.assertEqual((self.root / 'page.qmd').read_text(), '---\ntitle: T\nfilters:\n  - pyodide-interaktiv\n  - quizdown\n---\n\nText.\n')
        self.assertEqual((self.root / 'af.qmd').read_text(), '---\nfilters:\n  - pyodide-interaktiv\n  - ctm-libs\n---\n')
        self.assertIn('af.qmd: Erasmus-CTM/pyodide-interaktiv -> pyodide-interaktiv; Erasmus-CTM/ai-feedback -> ctm-libs', out)
        self.assertNotIn('WARNING', out)
        self.assertNotIn('skips such a filter', out)

    def test_filters_saves_the_originals_in_the_backup(self):
        original = (self.root / 'page.qmd').read_bytes()
        run(self.root, '--filters')
        backup, = backups(self.root)
        self.assertEqual((backup / 'files/page.qmd').read_bytes(), original)
        self.assertEqual((self.root / 'page.qmd').read_text(), '---\ntitle: T\nfilters:\n  - ctm-assessment\n  - quizdown\n---\n\nText.\n')

    def test_files_the_quarto_project_does_not_render_are_left_alone(self):
        for relative in ('_site/a.qmd', '.hidden/a.qmd', '_includes/a.qmd', 'node_modules/p/a.qmd'):
            write(self.root / relative, '---\nfilters: [ai-feedback]\n---\n')
        run(self.root, '--filters')
        for relative in ('_site/a.qmd', '.hidden/a.qmd', '_includes/a.qmd', 'node_modules/p/a.qmd'):
            self.assertIn('ai-feedback', (self.root / relative).read_text(), relative)
        backup, = backups(self.root)
        self.assertFalse((backup / 'files/_site').exists() or (backup / 'files/.hidden').exists(), 'untouched files are not copied to the backup')


class DefaultProject(unittest.TestCase):
    """Without --project the script works on the project that holds it."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = make_project(self.base / 'course')
        self.copy = self.root / '_extensions/ctm-assessment/migrate-project.py'
        shutil.copy(SCRIPT, self.copy)

    def call(self, script, cwd, *flags):
        return subprocess.run([sys.executable, '-I', str(script), *flags], cwd=cwd, capture_output=True, text=True)

    def test_from_another_folder_it_works_on_the_project_that_holds_it(self):
        elsewhere = self.base / 'elsewhere'
        elsewhere.mkdir()
        result = self.call(self.copy, elsewhere, '--check')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('Erasmus-CTM/math-exercise', result.stdout)
        result = self.call(self.copy, elsewhere)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.root / '_extensions/Erasmus-CTM/math-exercise').exists())
        self.assertEqual(list(elsewhere.iterdir()), [], 'nothing is written to the current folder')

    def test_a_script_that_is_not_in_an_extensions_folder_uses_the_current_folder(self):
        tools = self.base / 'tools'
        tools.mkdir()
        loose = tools / 'migrate-project.py'
        shutil.copy(SCRIPT, loose)
        result = self.call(loose, self.root, '--check')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('Erasmus-CTM/math-exercise', result.stdout)

    def test_the_refusal_names_the_project_it_looked_at(self):
        lonely = make_project(self.base / 'lonely', legacy=False, package=False)
        (lonely / '_extensions/ctm-assessment').mkdir(parents=True)
        shutil.copy(SCRIPT, lonely / '_extensions/ctm-assessment/migrate-project.py')
        result = self.call(lonely / '_extensions/ctm-assessment/migrate-project.py', self.base)
        self.assertEqual(result.returncode, 2)
        self.assertIn('resolved-repos.json', result.stderr)
        self.assertIn(str(lonely.resolve()), result.stderr)


class Refusals(unittest.TestCase):
    def test_without_the_package_it_refuses_and_names_the_install_command(self):
        with tempfile.TemporaryDirectory() as temp:
            project = make_project(Path(temp) / 'course', package=False)
            before = snapshot(project)
            code, out, err = run(project, '--filters')
            self.assertEqual(code, 2)
            self.assertIn('quarto add', err)
            self.assertIn('ctm-assessment', err)
            self.assertEqual(snapshot(project), before)
            self.assertEqual(run(project, '--check')[0], 2)

    def test_a_package_without_its_record_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            project = make_project(Path(temp) / 'course')
            (project / '_extensions/ctm-assessment/resolved-repos.json').write_text('not json')
            before = snapshot(project)
            code, _, err = run(project)
            self.assertEqual(code, 2)
            self.assertIn('resolved-repos.json', err)
            self.assertEqual(snapshot(project), before)


class Rewrites(unittest.TestCase):
    """rewrite_text on its own: what a filters list becomes."""

    def check(self, before, after, front_matter=False, collapse=True):
        text, changes, unsure = migrate.rewrite_text(before, front_matter, policy=migrate.Policy(collapse=collapse))
        self.assertEqual(text, after)
        self.assertEqual(unsure, [])
        return changes

    def fix(self, before, after, **kwargs):
        return self.check(before, after, collapse=False, **kwargs)

    # --filters: one ctm-assessment

    def test_old_names_with_and_without_owner_become_one_at_the_first_place(self):
        changes = self.check('filters:\n  - pyodide-interaktiv\n  - math-exercise\n', 'filters:\n  - ctm-assessment\n')
        self.assertEqual(changes, [['pyodide-interaktiv, math-exercise -> ctm-assessment']])
        self.check('filters:\n  - Erasmus-CTM/pyodide-interaktiv\n  - Erasmus-CTM/math-exercise\n  - Erasmus-CTM/py-exercise\n',
                   'filters:\n  - ctm-assessment\n')
        self.check('filters:\n  - someone-else/math-exercise\n  - ctm-libs\n', 'filters:\n  - ctm-assessment\n')

    def test_ai_feedback_is_a_component_name(self):
        self.check('filters:\n  - Erasmus-CTM/ai-feedback\n  - math-exercise\n', 'filters:\n  - ctm-assessment\n')
        self.check('filters:\n  - ai-feedback\n', 'filters:\n  - ctm-assessment\n')

    def test_every_shipped_component_name_is_replaced(self):
        for name in migrate.COMPONENTS:
            if name == 'stack-sympy':
                continue
            self.check(f'filters:\n  - {name}\n', 'filters:\n  - ctm-assessment\n')
            self.check(f'filters:\n  - Erasmus-CTM/{name}\n', 'filters:\n  - ctm-assessment\n')

    def test_a_component_the_package_does_not_ship_stays_in_the_list_and_is_reported(self):
        for collapse in (True, False):
            text, changes, unsure = migrate.rewrite_text('filters:\n  - Erasmus-CTM/stack-sympy\n  - math-exercise\n  - stack-sympy\n', False,
                                                         policy=migrate.Policy(collapse=collapse))
            expected = ('filters:\n  - Erasmus-CTM/stack-sympy\n  - ctm-assessment\n  - stack-sympy\n' if collapse
                        else 'filters:\n  - Erasmus-CTM/stack-sympy\n  - math-exercise\n  - stack-sympy\n')
            self.assertEqual(text, expected)
            self.assertEqual(len(unsure), 2)
            self.assertIn('does not ship', unsure[0])

    def test_other_filters_and_the_order_stay_in_a_mixed_list(self):
        self.check('filters:\n  - local.lua\n  - quizdown\n  - math-exercise\n  - jsxgraph\n  - Erasmus-CTM/pyodide-interaktiv\n  - other.lua\n',
                   'filters:\n  - local.lua\n  - quizdown\n  - ctm-assessment\n  - jsxgraph\n  - other.lua\n')
        self.check('filters:\n  - quizdown\n  - Erasmus-CTM/py-exercise\n  - quarto\n  - pyodide-interaktiv\n',
                   'filters:\n  - quizdown\n  - ctm-assessment\n  - quarto\n')

    def test_an_existing_ctm_assessment_is_the_one(self):
        self.check('filters:\n  - quizdown\n  - ctm-assessment\n  - math-exercise\n', 'filters:\n  - quizdown\n  - ctm-assessment\n')
        self.check('filters:\n  - math-exercise\n  - ctm-assessment\n', 'filters:\n  - ctm-assessment\n')
        text = 'filters:\n  - quizdown\n  - ctm-assessment\n'
        for collapse in (True, False):
            self.assertEqual(migrate.rewrite_text(text, False, policy=migrate.Policy(collapse=collapse)), (text, [], []))

    # default: only what breaks or relies on the fallback

    def test_default_ai_feedback_becomes_ctm_libs_with_or_without_owner(self):
        changes = self.fix('filters:\n  - Erasmus-CTM/ai-feedback\n', 'filters:\n  - ctm-libs\n')
        self.assertEqual(changes, [['Erasmus-CTM/ai-feedback -> ctm-libs']])
        self.fix('filters: [ai-feedback]\n', 'filters: [ctm-libs]\n')
        self.fix('filters:\n  - "someone/ai-feedback"\n', 'filters:\n  - "ctm-libs"\n')

    def test_default_ai_feedback_is_dropped_when_ctm_libs_or_the_package_is_listed(self):
        self.fix('filters:\n  - ai-feedback\n  - ctm-libs\n', 'filters:\n  - ctm-libs\n')
        self.fix('filters:\n  - ctm-libs\n  - Erasmus-CTM/ai-feedback\n  - quizdown\n', 'filters:\n  - ctm-libs\n  - quizdown\n')
        self.fix('filters:\n  - ctm-assessment\n  - ai-feedback\n', 'filters:\n  - ctm-assessment\n')
        self.fix('filters:\n  - Erasmus-CTM/ctm-libs\n  - ai-feedback\n', 'filters:\n  - ctm-libs\n')
        self.fix('filters:\n  - ai-feedback\n  - Erasmus-CTM/ai-feedback\n', 'filters:\n  - ctm-libs\n')

    def test_default_a_prefixed_package_name_loses_its_prefix(self):
        self.fix('filters:\n  - Erasmus-CTM/pyodide-interaktiv\n  - Erasmus-CTM/math-exercise\n', 'filters:\n  - pyodide-interaktiv\n  - math-exercise\n')
        self.fix('filters:\n  - math-exercise\n  - Erasmus-CTM/math-exercise\n', 'filters:\n  - math-exercise\n')

    def test_default_plain_package_names_and_other_filters_are_not_touched(self):
        for text in ('filters:\n  - pyodide-interaktiv\n  - ctm-libs\n', 'filters: [pyodide-interaktiv, ctm-libs]\n',
                     'filters: [math-exercise, ctm-libs]\n', 'filters:\n  - quizdown\n  - jsxgraph\n  - local.lua\n'):
            self.assertEqual(migrate.rewrite_text(text, False, policy=migrate.Policy(collapse=False)), (text, [], []))

    def test_default_the_comment_of_a_dropped_entry_stays_on_its_own_line(self):
        self.fix('filters:\n  - ctm-libs\n  - ai-feedback   # the old feedback\n  - quizdown\n',
                 'filters:\n  - ctm-libs\n  - # the old feedback\n'.replace('  - # the', '  # the') + '  - quizdown\n')
        self.check('filters:\n  - math-exercise  # grading\n  - py-exercise\n', 'filters:\n  - ctm-assessment  # grading\n')
        self.check('filters:\n  - math-exercise\n  - py-exercise  # more\n', 'filters:\n  - ctm-assessment\n  # more\n')

    def test_trailing_commas_and_spaces_in_a_flow_list(self):
        self.fix('filters: [ai-feedback, ctm-libs,]\n', 'filters: [ctm-libs,]\n')
        self.fix('filters: [ ai-feedback , ctm-libs ]\n', 'filters: [ ctm-libs ]\n')
        self.fix('filters: [quizdown, Erasmus-CTM/ai-feedback, ]\n', 'filters: [quizdown, ctm-libs, ]\n')
        self.check('filters: [math-exercise, py-exercise,]\n', 'filters: [ctm-assessment,]\n')

    def test_a_dropped_last_line_without_a_newline(self):
        self.fix('filters:\n  - ctm-libs\n  - ai-feedback', 'filters:\n  - ctm-libs')

    # layout

    def test_comments_quotes_and_indentation_are_kept(self):
        before = ('# project filters\n'
                  'filters:   # the list\n'
                  '    # first the runtime\n'
                  '    - "Erasmus-CTM/pyodide-interaktiv"   # quoted, with a comment\n'
                  "    - 'quizdown'\n"
                  '    # grading\n'
                  '    - math-exercise\n'
                  '    - local.lua  # mine\n'
                  'other: 1\n')
        after = ('# project filters\n'
                 'filters:   # the list\n'
                 '    # first the runtime\n'
                 '    - "ctm-assessment"   # quoted, with a comment\n'
                 "    - 'quizdown'\n"
                 '    # grading\n'
                 '    - local.lua  # mine\n'
                 'other: 1\n')
        self.check(before, after)

    def test_a_sequence_at_the_indent_of_its_key_and_nested_format_filters(self):
        self.check('format:\n  html:\n    filters:\n    - math-exercise\n    - quizdown\n    theme: x\n',
                   'format:\n  html:\n    filters:\n    - ctm-assessment\n    - quizdown\n    theme: x\n')
        self.check('filters:\n- pyodide-interaktiv\n- math-exercise\nnext: [a]\n', 'filters:\n- ctm-assessment\nnext: [a]\n')

    def test_entries_that_are_mappings_are_kept(self):
        before = 'filters:\n  - path: _extensions/ctm-assessment/tab-ids.lua\n    at: pre-ast\n  - math-exercise\n  - pyodide-interaktiv\n'
        self.check(before, 'filters:\n  - path: _extensions/ctm-assessment/tab-ids.lua\n    at: pre-ast\n  - ctm-assessment\n')

    def test_one_line_flow_lists(self):
        self.check('filters: [pyodide-interaktiv, math-exercise]\n', 'filters: [ctm-assessment]\n')
        self.check('filters: [quizdown,Erasmus-CTM/math-exercise,"py-exercise",local.lua]   # keep\n',
                   'filters: [quizdown,ctm-assessment,local.lua]   # keep\n')
        self.check('filters: [ "Erasmus-CTM/ai-feedback" , quizdown ]\n', 'filters: [ "ctm-assessment" , quizdown ]\n')
        self.check('filters: [ctm-assessment]\n', 'filters: [ctm-assessment]\n')

    def test_front_matter_only_in_a_page(self):
        page = '---\ntitle: T\nfilters: [math-exercise]\n---\n\n```yaml\nfilters:\n  - math-exercise\n```\n'
        expected = '---\ntitle: T\nfilters: [ctm-assessment]\n---\n\n```yaml\nfilters:\n  - math-exercise\n```\n'
        self.assertEqual(migrate.rewrite_text(page, True)[0], expected)
        body = 'No front matter.\n\nfilters:\n  - math-exercise\n'
        self.assertEqual(migrate.rewrite_text(body, True)[0], body)
        self.assertEqual(migrate.rewrite_text('---\n---\n', True)[0], '---\n---\n')

    def test_front_matter_that_does_not_start_the_page_is_not_rewritten(self):
        for page in ('\n---\nfilters: [math-exercise]\n---\n', '<!-- c -->\n---\nfilters: [math-exercise]\n---\n'):
            self.assertEqual(migrate.rewrite_text(page, True)[0], page)

    def test_crlf_bom_and_a_missing_final_newline_are_kept(self):
        page = '﻿---\r\ntitle: "T"  # c\r\nfilters:\r\n  - Erasmus-CTM/pyodide-interaktiv\r\n  - math-exercise\r\n  - quizdown\r\n---\r\nBody\r\n'
        self.assertEqual(migrate.rewrite_text(page, True)[0],
                         '﻿---\r\ntitle: "T"  # c\r\nfilters:\r\n  - ctm-assessment\r\n  - quizdown\r\n---\r\nBody\r\n')
        flow = '---\r\nfilters: [math-exercise, quizdown]\r\n---\r\n'
        self.assertEqual(migrate.rewrite_text(flow, True)[0], '---\r\nfilters: [ctm-assessment, quizdown]\r\n---\r\n')
        tail = 'a: 1\nfilters:\n  - quizdown\n  - math-exercise'
        self.assertEqual(migrate.rewrite_text(tail, False)[0], 'a: 1\nfilters:\n  - quizdown\n  - ctm-assessment')
        tail = 'a: 1\nfilters:\n  - math-exercise\n  - pyodide-interaktiv'
        self.assertEqual(migrate.rewrite_text(tail, False)[0], 'a: 1\nfilters:\n  - ctm-assessment')

    def test_each_filters_list_gets_its_own_one(self):
        before = 'format:\n  html:\n    filters: [math-exercise, py-exercise]\n  pdf:\n    filters:\n      - py-exercise\n      - math-exercise\n'
        after = 'format:\n  html:\n    filters: [ctm-assessment]\n  pdf:\n    filters:\n      - ctm-assessment\n'
        self.check(before, after)

    def test_filters_inside_a_block_scalar_are_text_not_a_key(self):
        before = ('title: T\n'
                  'description: |\n'
                  '  filters:\n'
                  '    - math-exercise\n'
                  '  and filters: [py-exercise]\n'
                  'notes: >-\n'
                  '  filters:\n'
                  '  - math-exercise\n'
                  'items:\n'
                  '  - |\n'
                  '    filters: [math-exercise]\n'
                  'filters:\n'
                  '  - math-exercise\n')
        after = before[:before.rindex('  - math-exercise\n')] + '  - ctm-assessment\n'
        changes = self.check(before, after)
        self.assertEqual(len(changes), 1)
        text = 'description: |\n  filters: [math-exercise]\n'
        self.assertEqual(migrate.rewrite_text(text, False), (text, [], []))

    def test_lists_it_cannot_edit_are_reported_and_left_alone(self):
        for text, reason in (
                ('filters: [math-exercise,\n  quizdown]\n', 'several lines'),
                ('filters:\n  - {path: math-exercise}\n', 'not a plain name'),
                ('filters:\n  - path: _extensions/Erasmus-CTM/math-exercise/math-exercise.lua\n    at: pre-ast\n', 'not a plain name'),
                ('filters:\n  - _extensions/Erasmus-CTM/math-exercise/math-exercise.lua\n', 'explicit path'),
                ('filters: [_extensions/someone/ai-feedback/feedback.lua]\n', 'explicit path'),
                ('filters: math-exercise\n', 'does not edit'),
                ('filters: [[math-exercise], quizdown]\n', 'nested'),
        ):
            for collapse in (True, False):
                result, changes, unsure = migrate.rewrite_text(text, False, policy=migrate.Policy(collapse=collapse))
                self.assertEqual(result, text)
                self.assertEqual(changes, [])
                self.assertEqual(len(unsure), 1, text)
                self.assertIn(reason, unsure[0])

    def test_a_list_without_component_names_is_neither_changed_nor_reported(self):
        for text in ('filters: [quizdown, {a: b}]\n', 'filters:\n  - quizdown\n  - path: local.lua\n    at: pre-ast\n', 'filters: []\n', 'filters:\n'):
            self.assertEqual(migrate.rewrite_text(text, False), (text, [], []))

    def test_a_hash_without_a_space_before_it_is_part_of_the_name_not_a_comment(self):
        text = 'filters:\n  - pyodide-interaktiv#x\n  - quizdown\n'
        self.assertEqual(migrate.rewrite_text(text, False), (text, [], []))
        self.check('filters:\n  - pyodide-interaktiv #x\n', 'filters:\n  - ctm-assessment #x\n')

    def test_a_quoted_filters_key_is_reported_not_rewritten(self):
        for text in ('"filters": [math-exercise]\n', "'filters':\n  - Erasmus-CTM/math-exercise\n  - quizdown\n",
                     '---\n"filters":\n- ai-feedback\n---\n'):
            result, changes, unsure = migrate.rewrite_text(text, text.startswith('---'))
            self.assertEqual((result, changes), (text, []))
            self.assertEqual(len(unsure), 1, text)
            self.assertIn('quoted "filters" key', unsure[0])
        for text in ('"filters": [quizdown]\n', '"filters": []\nnext: math-exercise\n', '"filters":\n  - local.lua\nother: ai-feedback\n'):
            self.assertEqual(migrate.rewrite_text(text, False), (text, [], []), text)

    def test_a_yaml_alias_is_reported(self):
        text = 'x-common: &ctm [pyodide-interaktiv, math-exercise]\nfilters: *ctm\n'
        result, changes, unsure = migrate.rewrite_text(text, False)
        self.assertEqual((result, changes), (text, []))
        self.assertEqual(len(unsure), 1)
        self.assertIn('alias', unsure[0])

    def test_names_inside_other_words_are_not_components(self):
        text = 'filters:\n  - my-math-exercise-helper.lua\n  - math-exercise-extra\n'
        self.assertEqual(migrate.rewrite_text(text, False), (text, [], []))


class Files(unittest.TestCase):
    """Which files of a project are read, and what is reported."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self.temp.name) / 'course')
        self.addCleanup(self.temp.cleanup)

    def test_pages_project_files_profiles_and_metadata_are_rewritten(self):
        write(self.root / '_quarto.yml', '# site\nproject:\n  type: website\n\nfilters:\n  - Erasmus-CTM/pyodide-interaktiv\n  - quizdown\n\nwebsite:\n  title: "X"  # t\n')
        write(self.root / '_quarto-english.yml', 'lang: en\r\nfilters:\r\n  - math-exercise\r\n  - pyodide-interaktiv\r\n')
        write(self.root / 'Qmd/_metadata.yml', 'filters: [py-exercise, local.lua]\n')
        write(self.root / 'Qmd/one.qmd', '---\nformat: html\nfilters:\n  - pyodide-interaktiv\n  - math-exercise\n---\n\n# One\n')
        write(self.root / 'Qmd/two.qmd', '---\nfilters:\n  - Erasmus-CTM/ai-feedback\n  - Erasmus-CTM/py-exercise\n---\n')
        write(self.root / 'Qmd/three.qmd', '---\ntitle: No filters\n---\n')
        write(self.root / 'Qmd/note.md', '---\nfilters: [math-exercise]\n---\n')
        code, out, _ = run(self.root, '--filters')
        self.assertEqual(code, 0, out)
        read = lambda p: (self.root / p).read_bytes().decode()  # noqa: E731
        self.assertEqual(read('_quarto.yml'), '# site\nproject:\n  type: website\n\nfilters:\n  - ctm-assessment\n  - quizdown\n\nwebsite:\n  title: "X"  # t\n')
        self.assertEqual(read('_quarto-english.yml'), 'lang: en\r\nfilters:\r\n  - ctm-assessment\r\n')
        self.assertEqual(read('Qmd/_metadata.yml'), 'filters: [ctm-assessment, local.lua]\n')
        self.assertEqual(read('Qmd/one.qmd'), '---\nformat: html\nfilters:\n  - ctm-assessment\n---\n\n# One\n')
        self.assertEqual(read('Qmd/two.qmd'), '---\nfilters:\n  - ctm-assessment\n---\n')
        self.assertEqual(read('Qmd/three.qmd'), '---\ntitle: No filters\n---\n')
        self.assertEqual(read('Qmd/note.md'), '---\nfilters: [ctm-assessment]\n---\n')
        self.assertIn('Rewrote filters in 6 files', out)
        self.assertNotIn('three.qmd', out)

    def test_quarto_files_below_the_project_folder_are_not_project_files(self):
        write(self.root / 'sub/_quarto.yml', 'filters: [math-exercise]\n')
        run(self.root, '--filters')
        self.assertEqual((self.root / 'sub/_quarto.yml').read_text(), 'filters: [math-exercise]\n')

    def hand(self, name, text, *flags):
        write(self.root / name, text)
        code, out, _ = run(self.root, *flags)
        return code, out

    def test_skipped_files_are_reported_and_untouched(self):
        write(self.root / 'multi.qmd', '---\nfilters: [math-exercise,\n  quizdown]\n---\n')
        write(self.root / 'meta.yml', 'x: 1\n')
        write(self.root / 'inc.qmd', '---\nfilters: !include filters.yml\n---\n')
        write(self.root / 'filters.yml', '- math-exercise\n- quizdown\n')
        write(self.root / 'nb.ipynb', '{"cells": [{"source": ["---\\n", "filters:\\n", "  - math-exercise\\n"]}]}')
        write(self.root / 'latin.qmd', b'---\nfilters: [math-exercise]\n---\n\xe4\n')
        before = {name: (self.root / name).read_bytes() for name in ('multi.qmd', 'inc.qmd', 'nb.ipynb', 'latin.qmd')}
        code, out, _ = run(self.root, '--filters')
        self.assertEqual(code, 3, 'the safe work is done; pages need hand edits')
        self.assertIn('exit status 3', out)
        for name, data in before.items():
            self.assertEqual((self.root / name).read_bytes(), data)
            self.assertIn('Needs your attention, edit by hand: ' + name, out)
        self.assertIn('several lines', out)
        self.assertIn('filters.yml', out)
        self.assertNotIn('meta.yml', out)
        self.assertEqual(run(self.root, '--check', '--filters')[0], 1)

    def test_an_include_without_component_names_is_not_reported(self):
        write(self.root / 'inc.qmd', '---\nfilters: !include filters.yml\n---\n')
        write(self.root / 'filters.yml', '- quizdown\n')
        self.assertNotIn('inc.qmd', run(self.root, '--filters')[1])

    def test_front_matter_after_a_blank_line_or_a_comment_is_reported_not_rewritten(self):
        for name, text in (('blank.qmd', '\n---\nfilters: [ai-feedback]\n---\nBody\n'),
                           ('comment.qmd', '<!-- note -->\n---\nfilters: [Erasmus-CTM/ai-feedback]\n---\nBody\n')):
            code, out = self.hand(name, text)
            self.assertEqual(code, 3)
            self.assertEqual((self.root / name).read_text(), text)
            self.assertIn(f'Needs your attention, edit by hand: {name}', out)
            self.assertIn('front matter after a blank line or a comment', out)
        self.assertEqual(run(self.root, '--check')[0], 1)

    def test_a_second_yaml_block_is_reported_but_code_fences_are_not(self):
        text = '---\ntitle: T\n---\n\nText\n\n---\nfilters: [ai-feedback]\n---\n'
        code, out = self.hand('second.qmd', text)
        self.assertEqual((self.root / 'second.qmd').read_text(), text)
        self.assertIn('a second YAML block', out)
        fenced = '---\ntitle: T\n---\n\n````\n---\nfilters: [ai-feedback]\n---\n````\n\n```yaml\n---\nfilters: [ai-feedback]\n---\n```\n'
        write(self.root / 'second.qmd', fenced)
        self.assertNotIn('second.qmd', run(self.root, '--dry-run')[1])

    def test_metadata_files_are_reported(self):
        write(self.root / 'meta/shared.yml', 'filters:\n  - Erasmus-CTM/ai-feedback\n')
        code, out = self.hand('uses.qmd', '---\nmetadata-files:\n  - meta/shared.yml\n---\n')
        self.assertIn('metadata-files: meta/shared.yml names old filters', out)
        self.assertEqual((self.root / 'meta/shared.yml').read_text(), 'filters:\n  - Erasmus-CTM/ai-feedback\n')
        self.assertEqual(run(self.root, '--check')[0], 1)
        write(self.root / 'uses.qmd', '---\nmetadata-files: [meta/shared.yml]\n---\n')
        self.assertIn('metadata-files: meta/shared.yml', run(self.root, '--dry-run')[1])
        write(self.root / 'meta/shared.yml', 'filters:\n  - quizdown\n')
        self.assertNotIn('uses.qmd', run(self.root, '--dry-run')[1])

    def test_nested_installs_are_reported_and_fail_the_check_but_are_never_moved(self):
        nested = self.root / 'unit/_extensions/Erasmus-CTM/math-exercise'
        extension(nested, 'math-exercise')
        extension(self.root / 'unit2/_extensions/py-exercise', 'py-exercise')
        extension(self.root / '.hidden/_extensions/Erasmus-CTM/py-exercise', 'py-exercise')
        run(self.root)
        self.assertTrue(nested.is_dir())
        self.assertTrue((self.root / 'unit2/_extensions/py-exercise').is_dir())
        code, out, _ = run(self.root, '--check')
        self.assertEqual(code, 1)
        self.assertIn('unit/_extensions/Erasmus-CTM/math-exercise', out)
        self.assertIn('unit2/_extensions/py-exercise', out)
        self.assertNotIn('.hidden', out)
        shutil.rmtree(str(self.root / 'unit'))
        shutil.rmtree(str(self.root / 'unit2'))
        self.assertEqual(run(self.root, '--check')[0], 0)

    def test_no_nested_installs_in_a_clean_project_even_with_other_extensions_nested(self):
        extension(self.root / 'unit/_extensions/parmsam/quizdown', 'quizdown')
        run(self.root)
        self.assertEqual(run(self.root, '--check')[0], 0)


class Sources(unittest.TestCase):
    def test_python_39_syntax_and_standard_library_only(self):
        source = SCRIPT.read_text(encoding='utf-8')
        tree = ast.parse(source, feature_version=(3, 9))
        modules = {alias.name.split('.')[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        modules |= {node.module.split('.')[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        self.assertFalse(modules - {'argparse', 'datetime', 'hashlib', 'json', 'os', 're', 'shutil', 'sys', 'tempfile', 'pathlib', '__future__'}, modules)

    def test_the_script_is_part_of_the_package_folder(self):
        # The package build copies _extensions/ctm-assessment whole; it must stay a plain file next to the manifest.
        self.assertTrue((SCRIPT.parent / '_extension.yml').is_file())
        self.assertEqual(SCRIPT.name, 'migrate-project.py')

    def test_the_wrong_claims_are_gone(self):
        source = SCRIPT.read_text(encoding='utf-8')
        for claim in ('skips such a filter', 'cp -a', 'silently'):
            self.assertNotIn(claim, source)


if __name__ == '__main__':
    unittest.main()
