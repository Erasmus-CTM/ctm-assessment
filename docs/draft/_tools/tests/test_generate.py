"""The generated reference matches the package it describes."""
import ast
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

from helpers import EXTENSIONS, PROJECT, ROOT, TOOLS, need

sys.path.insert(0, str(TOOLS))
import generate  # noqa: E402

GEN = PROJECT / '_generated'
# Fields the documentation names that the key lists of feedback-core.js do not hold: `extends` is read before the keys are checked.
READ_BEFORE_KEYS = {'extends'}


class Parts(unittest.TestCase):
    """Which repository an extension folder comes from. Needs no installed package."""
    RECORD = {'repositories': {
        'ctm-libs': {'repository': 'Erasmus-CTM/ctm-libs', 'commit': 'a' * 40, 'extensions': ['ctm-libs']},
        'py-exercise': {'repository': 'Erasmus-CTM/py-exercise', 'commit': 'b' * 40},
        'ctm-assessment': {'repository': 'Erasmus-CTM/ctm-assessment', 'commit': 'c' * 40, 'extensions': ['ctm-assessment', 'choice-exercise']}}}

    def test_a_folder_without_a_repository_of_its_own_belongs_to_the_one_that_ships_it(self):
        parts = generate.package_parts(self.RECORD)
        self.assertEqual(list(parts), ['ctm-libs', 'py-exercise', 'ctm-assessment', 'choice-exercise'])
        self.assertEqual(parts['choice-exercise'], self.RECORD['repositories']['ctm-assessment'])
        self.assertEqual(parts['py-exercise']['commit'], 'b' * 40)

    def test_the_components_table_has_a_row_for_every_folder(self):
        table = generate.components_table(self.RECORD)
        self.assertIn('| choice-exercise | Erasmus-CTM/ctm-assessment | `ccccccc` |', table)
        self.assertEqual(table.count('| ctm-assessment | Erasmus-CTM/ctm-assessment | `ccccccc` |'), 1)

    def test_a_part_that_no_repository_ships_is_named(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / '.private-extensions').mkdir()
            (Path(folder) / '.private-extensions' / 'resolved-repos.json').write_text(json.dumps({'repositories': {}}), encoding='utf-8')
            with self.assertRaisesRegex(SystemExit, 'math-exercise'):
                generate.option_files(Path(folder))


class Cells(unittest.TestCase):
    def test_a_pipe_gets_a_backslash_only_outside_code(self):
        self.assertEqual(generate.cell('a | b and `#| label:`\nmore'), 'a \\| b and `#| label:` more')


class Generated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        need(EXTENSIONS / 'ctm-assessment' / '_extension.yml', 'the installed package')
        need(GEN / 'package-version.md', 'the generated pages')

    def test_the_package_version_line_names_the_installed_version_and_quarto(self):
        meta = yaml.safe_load((EXTENSIONS / 'ctm-assessment' / '_extension.yml').read_text(encoding='utf-8'))
        text = (GEN / 'package-version.md').read_text(encoding='utf-8')
        self.assertIn(str(meta['version']), text)
        self.assertIn(str(meta['quarto-required']).lstrip('>='), text)

    def test_the_components_table_lists_every_resolved_part_with_its_commit(self):
        record = json.loads((EXTENSIONS / 'ctm-assessment' / 'resolved-repos.json').read_text(encoding='utf-8')) \
            if (EXTENSIONS / 'ctm-assessment' / 'resolved-repos.json').exists() else json.loads((PROJECT / '.private-extensions' / 'resolved-repos.json').read_text(encoding='utf-8'))
        text = (GEN / 'package-components.md').read_text(encoding='utf-8')
        for name, info in record['repositories'].items():
            for part in {name, *(info.get('extensions') or [])}:
                self.assertIn('| %s | %s | `%s` |' % (part, info['repository'], info['commit'][:7]), text)

    def test_migrate_exit_codes_are_the_ones_the_script_returns(self):
        source = (EXTENSIONS / 'ctm-assessment' / 'migrate-project.py').read_text(encoding='utf-8')
        returned = {n.value.value for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Return) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, int)}
        returned |= {int(m) for m in re.findall(r'exit status (\d)', source)}
        documented = {code for code, _ in generate.MIGRATE_EXIT_CODES}
        self.assertEqual(documented, returned)
        for code, _ in generate.MIGRATE_EXIT_CODES:
            self.assertRegex((GEN / 'migrate-exit-codes.md').read_text(encoding='utf-8'), r'\| %d \|' % code)

    def test_policy_fields_are_the_keys_feedback_core_accepts(self):
        core = (EXTENSIONS / 'ctm-libs' / 'feedback' / 'feedback-core.js').read_text(encoding='utf-8')
        keys = {name: set(re.findall(r"'([a-z-]+)'", re.search(r'const %s = \[(.*?)\]' % name, core).group(1))) for name in ('policyKeys', 'stepKeys')}
        data = yaml.safe_load((TOOLS / 'data' / 'policy-fields.yml').read_text(encoding='utf-8'))
        self.assertEqual({i['field'] for i in data['policy']} - READ_BEFORE_KEYS, keys['policyKeys'])
        self.assertEqual({i['field'] for i in data['step']}, keys['stepKeys'])

    def test_every_option_of_every_component_is_in_a_generated_table(self):
        everything = ''.join(p.read_text(encoding='utf-8') for p in GEN.glob('*-options.md'))
        for name, data in generate.load_all(PROJECT).items():
            for option in data['options']:
                self.assertIn('`%s`' % option['key'], everything, '%s: %s' % (name, option['key']))

    def test_reveal_titles_are_the_ui_catalogue_texts(self):
        text = (GEN / 'reveal-titles.md').read_text(encoding='utf-8')
        for title in ('Hinweis', 'Løsningsforslag', 'Detaljar', 'Gå i djupna'):
            self.assertIn(title, text)

    def test_the_pinned_versions_box_has_what_the_package_pins(self):
        text = (GEN / 'agents-pinned-versions.md').read_text(encoding='utf-8')
        meta = yaml.safe_load((EXTENSIONS / 'ctm-assessment' / '_extension.yml').read_text(encoding='utf-8'))
        runtime = json.loads((EXTENSIONS / 'ctm-libs' / 'runtime' / 'pyodide-sympy.json').read_text(encoding='utf-8'))
        release = json.loads((EXTENSIONS / 'ctm-stack' / 'native' / 'release.json').read_text(encoding='utf-8'))
        checkers = json.loads((EXTENSIONS / 'ctm-checkers' / 'checkers.json').read_text(encoding='utf-8'))
        record = json.loads((PROJECT / '.private-extensions' / 'resolved-repos.json').read_text(encoding='utf-8'))
        for value in (str(meta['version']), runtime['pyodide'], runtime['sympy'], release['tag'], checkers['version']):
            self.assertIn('`%s`' % value, text)
        for name, info in record['repositories'].items():
            if name != 'ctm-assessment':
                self.assertIn('%s `%s`' % (name, info['commit'][:7]), text)
        self.assertRegex(text, r'\| JSXGraph \| `\d+\.\d+\.\d+` \|')
        self.assertIn('resolved-repos.json', text)

    def test_the_option_files_table_names_every_file_the_package_carries_and_links_the_pinned_source(self):
        text = (GEN / 'agents-option-files.md').read_text(encoding='utf-8')
        installed = sorted(p.parent.name for p in EXTENSIONS.glob('*/options.yml'))
        for name in installed:
            self.assertIn('`_extensions/%s/options.yml`' % name, text)
        record = json.loads((PROJECT / '.private-extensions' / 'resolved-repos.json').read_text(encoding='utf-8'))
        for name in installed:
            # An extension folder can come from a repository with another name (choice-exercise is in ctm-assessment).
            owners = [info for repository, info in record['repositories'].items() if name in (repository, *(info.get('extensions') or []))]
            self.assertEqual(len(owners), 1, name)
            info = owners[0]
            self.assertIn('https://github.com/%s/blob/%s/_extensions/%s/options.yml' % (info['repository'], info['commit'], name), text)
        for _, _, link in generate.OPTION_FILES:
            self.assertTrue((PROJECT / 'agents' / link).resolve().is_file(), link)

    def test_the_settings_overview_lists_every_settings_key_of_every_section(self):
        text = (GEN / 'settings-overview.md').read_text(encoding='utf-8')
        sections = set()
        for name, data in generate.load_all(PROJECT).items():
            for option in data['options']:
                if option['where'] == 'settings':
                    sections.add(option['section'])
                    self.assertIn('| `%s:` | `%s` |' % (option['section'], option['key']), text, '%s: %s' % (option['section'], option['key']))
        self.assertEqual(sections, set(generate.SECTION_ORDER))

    def test_the_repository_reference_lists_the_package_settings_too(self):
        # The Markdown reference has a hand-written example outside the generated guide.
        text = (ROOT / 'docs' / 'reference.md').read_text(encoding='utf-8')
        example = re.search(r'```yaml\n(ctm-assessment:.*?\n)```', text, re.S)
        self.assertIsNotNone(example)
        shown = yaml.safe_load(example.group(1))['ctm-assessment']
        expected = {option['key'] for option in generate.load_all(PROJECT)['ctm-libs']['options']
                    if option['where'] == 'settings' and option['section'] == 'ctm-assessment'}
        self.assertEqual(set(shown), expected)

    def test_the_overview_marks_settings_that_an_exercise_can_also_set(self):
        text = (GEN / 'settings-overview.md').read_text(encoding='utf-8')
        self.assertRegex(text, r'\| `ctm-assessment:` \| `save` \| answers \| project, folder, page, exercise')
        self.assertRegex(text, r'\| `ctm-assessment:` \| `variants` \| – \| project, folder, page \|')

    def test_the_build_message_index_only_names_messages_the_code_still_has(self):
        text = (GEN / 'build-messages.md').read_text(encoding='utf-8')
        self.assertIn('duplicate question id', text)
        data = yaml.safe_load((TOOLS / 'data' / 'build-messages.yml').read_text(encoding='utf-8'))
        code = ''.join(p.read_text(encoding='utf-8', errors='replace') for p in EXTENSIONS.rglob('*') if p.suffix in generate.MESSAGE_SOURCES and p.is_file() and p.stat().st_size < 3_000_000)
        for group in data['groups']:
            for entry in group['messages']:
                self.assertIn(entry['find'], code, entry['shown'])

    def test_the_version_table_names_the_runtimes_in_plain_words(self):
        text = (GEN / 'versions-and-sources.md').read_text(encoding='utf-8')
        pin = json.loads((EXTENSIONS / 'ctm-libs' / 'runtime' / 'pyodide-sympy.json').read_text(encoding='utf-8'))
        self.assertIn('| Pyodide (Python in the browser) | `%s` |' % pin['pyodide'], text)
        self.assertIn('| SymPy in the browser | `%s` |' % pin['sympy'], text)
        self.assertNotIn('assets.json', text)
        self.assertNotIn('.yml', text)

    def test_generated_files_say_they_are_generated(self):
        for path in GEN.glob('*.md'):
            if path.name != 'package-version.md':
                self.assertIn('Generated by', path.read_text(encoding='utf-8'), path.name)


if __name__ == '__main__':
    unittest.main()
