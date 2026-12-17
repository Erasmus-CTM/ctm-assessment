"""The generated reference matches the package it describes."""
import ast
import json
import re
import sys
import unittest

import yaml

from helpers import EXTENSIONS, PROJECT, TOOLS, need

sys.path.insert(0, str(TOOLS))
import generate  # noqa: E402

GEN = PROJECT / '_generated'
# Fields the documentation names that the key lists of feedback-core.js do not hold: `extends` is read before the keys are checked.
READ_BEFORE_KEYS = {'extends'}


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
            self.assertIn('| %s |' % name, text)
            if info.get('commit'):
                self.assertIn(info['commit'][:7], text)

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
            info = record['repositories'][name]
            self.assertIn('https://github.com/%s/blob/%s/_extensions/%s/options.yml' % (info['repository'], info['commit'], name), text)
        for _, _, link in generate.OPTION_FILES:
            self.assertTrue((PROJECT / 'agents' / link).resolve().is_file(), link)

    def test_generated_files_say_they_are_generated(self):
        for path in GEN.glob('*.md'):
            if path.name != 'package-version.md':
                self.assertIn('Generated by', path.read_text(encoding='utf-8'), path.name)


if __name__ == '__main__':
    unittest.main()
