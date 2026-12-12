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
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / '_extensions/ctm-assessment/migrate-project.py'
spec = importlib.util.spec_from_file_location('migrate_project', SCRIPT)
migrate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migrate)

PACKAGE_FOLDERS = ['ctm-assessment', 'ctm-libs', 'ctm-checkers', 'ctm-stack', 'jsxgraph', 'math-exercise', 'py-exercise', 'pyodide-interaktiv']
OLD_FOLDERS = ['Erasmus-CTM/ctm-libs', 'Erasmus-CTM/ai-feedback', 'Erasmus-CTM/math-exercise', 'Erasmus-CTM/py-exercise',
               'Erasmus-CTM/pyodide-interaktiv', 'jsxgraph/jsxgraph']


def write(path, text, newline=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode('utf-8') if isinstance(text, str) else text
    path.write_bytes(data)


def extension(folder, name, version='1.0.0'):
    write(folder / '_extension.yml', f'title: {name}\nversion: {version}\n')
    write(folder / 'lua' / f'{name}.lua', f'-- {name} {version}\n')


def make_project(root, legacy=True, package=True):
    """A project with the package, and (legacy) the components added one by one."""
    root.mkdir(parents=True, exist_ok=True)
    write(root / '_quarto.yml', 'project:\n  type: default\n')
    extensions = root / '_extensions'
    if package:
        for name in PACKAGE_FOLDERS:
            extension(extensions / name, name, '2.0.0')
        record = {'version': '0.13.0', 'repositories': {name: {'repository': 'x/' + name, 'extensions': [name]} for name in PACKAGE_FOLDERS}}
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
        for folder in OLD_FOLDERS:
            self.assertFalse((extensions / folder).exists(), folder + ' stayed')
            for relative, digest in before.items():
                if relative.startswith('_extensions/' + folder + '/') and digest:
                    self.assertEqual(hashlib.sha256((backup / relative).read_bytes()).hexdigest(), digest)
        # Never deleted: every file of the project is somewhere, byte for byte.
        after = snapshot(self.root)
        for relative, digest in before.items():
            if digest:
                found = after.get(relative) or after.get('.ctm-migration-backup/' + backup.name + '/' + relative)
                self.assertEqual(found, digest, relative + ' is lost')
        self.assertTrue((backup / 'README.txt').is_file())
        self.assertIn('moved: _extensions/Erasmus-CTM/math-exercise', (backup / 'README.txt').read_text())
        self.assertIn('Nothing was deleted', out)
        self.assertIn('git add -A _extensions', out)
        self.assertIn(backup.name, out)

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
        self.assertTrue((backups(other)[0] / '_extensions/someone/math-exercise/_extension.yml').is_file())

    def test_any_owner_and_an_old_top_level_ai_feedback(self):
        project = make_project(Path(self.temp.name) / 'other', legacy=False)
        extension(project / '_extensions/some-fork/ctm-stack', 'ctm-stack')
        extension(project / '_extensions/some-fork/stack-sympy', 'stack-sympy')
        extension(project / '_extensions/some-fork/ctm-checkers', 'ctm-checkers')
        extension(project / '_extensions/ai-feedback', 'ai-feedback', '0.8.1')
        code, out, _ = run(project)
        self.assertEqual(code, 0, out)
        backup, = backups(project)
        for moved in ('some-fork/ctm-stack', 'some-fork/stack-sympy', 'some-fork/ctm-checkers', 'ai-feedback'):
            self.assertTrue((backup / '_extensions' / moved / '_extension.yml').is_file(), moved)
            self.assertFalse((project / '_extensions' / moved).exists(), moved)
        for name in PACKAGE_FOLDERS:  # the package's ctm-stack and ctm-checkers are not the ones under some-fork/
            self.assertTrue((project / '_extensions' / name / '_extension.yml').is_file(), name)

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

    def test_it_runs_as_a_script_with_the_default_project(self):
        with tempfile.TemporaryDirectory() as temp:
            project = make_project(Path(temp) / 'course')
            result = subprocess.run([sys.executable, str(SCRIPT), '--check'], cwd=project, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn('Erasmus-CTM/math-exercise', result.stdout)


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
        self.assertNotIn('page.qmd', out, 'without --filters the pages are not checked')

    def test_check_passes_after_the_migration_and_with_filters_only_when_pages_are_clean(self):
        run(self.root)
        self.assertEqual(run(self.root, '--check')[0], 0)
        code, out, _ = run(self.root, '--check', '--filters')
        self.assertEqual(code, 1)
        self.assertIn('old filter entries: page.qmd', out)
        run(self.root, '--filters')
        self.assertEqual(run(self.root, '--check', '--filters')[0], 0)

    def test_a_second_run_does_nothing(self):
        self.assertEqual(run(self.root, '--filters')[0], 0)
        first = snapshot(self.root)
        code, out, _ = run(self.root, '--filters')
        self.assertEqual(code, 0)
        self.assertIn('Nothing to do', out)
        self.assertEqual(snapshot(self.root), first)
        self.assertEqual(len(backups(self.root)), 1)

    def test_without_filters_the_pages_stay_and_the_stale_ones_are_named(self):
        write(self.root / 'plain.qmd', '---\nfilters: [pyodide-interaktiv, math-exercise]\n---\n')
        before = (self.root / 'page.qmd').read_bytes(), (self.root / 'plain.qmd').read_bytes()
        code, out, _ = run(self.root)
        self.assertEqual(code, 0)
        self.assertEqual(((self.root / 'page.qmd').read_bytes(), (self.root / 'plain.qmd').read_bytes()), before)
        self.assertIn('WARNING', out)
        self.assertIn('page.qmd: Erasmus-CTM/pyodide-interaktiv', out)
        self.assertNotIn('plain.qmd:', out.split('WARNING')[1], 'plain names still resolve to the package')

    def test_filters_saves_the_originals_in_the_backup(self):
        original = (self.root / 'page.qmd').read_bytes()
        run(self.root, '--filters')
        backup, = backups(self.root)
        self.assertEqual((backup / 'page.qmd').read_bytes(), original)
        self.assertEqual((self.root / 'page.qmd').read_text(), '---\ntitle: T\nfilters:\n  - ctm-assessment\n  - quizdown\n---\n\nText.\n')
        # Undo: the backup copied back over the project restores the old state.
        for path in backup.rglob('*'):
            if path.is_file() and path.name != 'README.txt':
                target = self.root / path.relative_to(backup)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(path.read_bytes())
        self.assertEqual((self.root / 'page.qmd').read_bytes(), original)
        self.assertTrue((self.root / '_extensions/Erasmus-CTM/math-exercise/_extension.yml').is_file())

    def test_files_the_quarto_project_does_not_render_are_left_alone(self):
        for relative in ('_site/a.qmd', '.hidden/a.qmd', '_includes/a.qmd', 'node_modules/p/a.qmd'):
            write(self.root / relative, '---\nfilters: [pyodide-interaktiv]\n---\n')
        run(self.root, '--filters')
        for relative in ('_site/a.qmd', '.hidden/a.qmd', '_includes/a.qmd', 'node_modules/p/a.qmd'):
            self.assertIn('pyodide-interaktiv', (self.root / relative).read_text(), relative)
        backup, = backups(self.root)
        self.assertFalse((backup / '_site').exists() or (backup / '.hidden').exists(), 'untouched files are not copied to the backup')


class Rewrites(unittest.TestCase):
    """rewrite_text on its own: what a filters list becomes."""

    def check(self, before, after, front_matter=False):
        text, changes, unsure = migrate.rewrite_text(before, front_matter)
        self.assertEqual(text, after)
        self.assertEqual(unsure, [])
        return changes

    def test_old_names_with_and_without_owner_become_one_at_the_first_place(self):
        changes = self.check('filters:\n  - pyodide-interaktiv\n  - math-exercise\n',
                             'filters:\n  - ctm-assessment\n')
        self.assertEqual(changes, [['pyodide-interaktiv', 'math-exercise']])
        self.check('filters:\n  - Erasmus-CTM/pyodide-interaktiv\n  - Erasmus-CTM/math-exercise\n  - Erasmus-CTM/py-exercise\n',
                   'filters:\n  - ctm-assessment\n')
        self.check('filters:\n  - someone-else/math-exercise\n  - ctm-libs\n', 'filters:\n  - ctm-assessment\n')

    def test_ai_feedback_is_a_component_name(self):
        self.check('filters:\n  - Erasmus-CTM/ai-feedback\n  - math-exercise\n', 'filters:\n  - ctm-assessment\n')
        self.check('filters:\n  - ai-feedback\n', 'filters:\n  - ctm-assessment\n')

    def test_every_component_name_is_replaced(self):
        for name in migrate.COMPONENTS:
            self.check(f'filters:\n  - {name}\n', 'filters:\n  - ctm-assessment\n')
            self.check(f'filters:\n  - Erasmus-CTM/{name}\n', 'filters:\n  - ctm-assessment\n')

    def test_other_filters_and_the_order_stay_in_a_mixed_list(self):
        self.check('filters:\n  - local.lua\n  - quizdown\n  - math-exercise\n  - jsxgraph\n  - Erasmus-CTM/pyodide-interaktiv\n  - other.lua\n',
                   'filters:\n  - local.lua\n  - quizdown\n  - ctm-assessment\n  - jsxgraph\n  - other.lua\n')
        self.check('filters:\n  - quizdown\n  - Erasmus-CTM/py-exercise\n  - quarto\n  - pyodide-interaktiv\n',
                   'filters:\n  - quizdown\n  - ctm-assessment\n  - quarto\n')
        self.check('filters:\n  - math-exercise\n  - quizdown\n  - pyodide-interaktiv\n',
                   'filters:\n  - ctm-assessment\n  - quizdown\n')

    def test_an_existing_ctm_assessment_is_the_one(self):
        self.check('filters:\n  - quizdown\n  - ctm-assessment\n  - math-exercise\n', 'filters:\n  - quizdown\n  - ctm-assessment\n')
        self.check('filters:\n  - math-exercise\n  - ctm-assessment\n', 'filters:\n  - ctm-assessment\n')
        text = 'filters:\n  - quizdown\n  - ctm-assessment\n'
        self.assertEqual(migrate.rewrite_text(text, False), (text, [], []))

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

    def test_lists_it_cannot_edit_are_reported_and_left_alone(self):
        for text, reason in (
                ('filters: [math-exercise,\n  quizdown]\n', 'several lines'),
                ('filters:\n  - {path: math-exercise}\n', 'not a plain name'),
                ('filters:\n  - path: _extensions/Erasmus-CTM/math-exercise/math-exercise.lua\n    at: pre-ast\n', 'not a plain name'),
                ('filters: math-exercise\n', 'does not edit'),
                ('filters: [[math-exercise], quizdown]\n', 'nested'),
        ):
            result, changes, unsure = migrate.rewrite_text(text, False)
            self.assertEqual(result, text)
            self.assertEqual(changes, [])
            self.assertEqual(len(unsure), 1, text)
            self.assertIn(reason, unsure[0])

    def test_a_list_without_component_names_is_neither_changed_nor_reported(self):
        for text in ('filters: [quizdown, {a: b}]\n', 'filters:\n  - quizdown\n  - path: local.lua\n    at: pre-ast\n', 'filters: []\n', 'filters:\n'):
            self.assertEqual(migrate.rewrite_text(text, False), (text, [], []))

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

    def test_skipped_files_are_reported_and_untouched(self):
        write(self.root / 'multi.qmd', '---\nfilters: [math-exercise,\n  quizdown]\n---\n')
        write(self.root / 'meta.yml', 'x: 1\n')
        write(self.root / 'inc.qmd', '---\nfilters: !include filters.yml\n---\n')
        write(self.root / 'filters.yml', '- math-exercise\n- quizdown\n')
        write(self.root / 'nb.ipynb', '{"cells": [{"source": ["---\\n", "filters:\\n", "  - math-exercise\\n"]}]}')
        write(self.root / 'latin.qmd', b'---\nfilters: [math-exercise]\n---\n\xe4\n')
        before = {name: (self.root / name).read_bytes() for name in ('multi.qmd', 'inc.qmd', 'nb.ipynb', 'latin.qmd')}
        code, out, _ = run(self.root, '--filters')
        self.assertEqual(code, 0)
        for name, data in before.items():
            self.assertEqual((self.root / name).read_bytes(), data)
            self.assertIn('Left alone, edit by hand: ' + name, out)
        self.assertIn('several lines', out)
        self.assertIn('filters.yml', out)
        self.assertNotIn('meta.yml', out)

    def test_an_include_without_component_names_is_not_reported(self):
        write(self.root / 'inc.qmd', '---\nfilters: !include filters.yml\n---\n')
        write(self.root / 'filters.yml', '- quizdown\n')
        self.assertNotIn('inc.qmd', run(self.root, '--filters')[1])


class Sources(unittest.TestCase):
    def test_python_39_syntax_and_standard_library_only(self):
        source = SCRIPT.read_text(encoding='utf-8')
        tree = ast.parse(source, feature_version=(3, 9))
        modules = {alias.name.split('.')[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        modules |= {node.module.split('.')[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        self.assertFalse(modules - {'argparse', 'datetime', 'json', 'os', 're', 'shutil', 'sys', 'pathlib', '__future__'}, modules)

    def test_the_script_is_part_of_the_package_folder(self):
        # The package build copies _extensions/ctm-assessment whole; it must stay a plain file next to the manifest.
        self.assertTrue((SCRIPT.parent / '_extension.yml').is_file())
        self.assertEqual(SCRIPT.name, 'migrate-project.py')


if __name__ == '__main__':
    unittest.main()
