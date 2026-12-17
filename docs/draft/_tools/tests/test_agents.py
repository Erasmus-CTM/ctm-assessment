"""The agent guide, and the AGENTS.md that the package carries, say what the installed code does."""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import EXTENSIONS, PROJECT, ROOT, TOOLS, need

sys.path.insert(0, str(TOOLS))
import generate  # noqa: E402
import llms  # noqa: E402

SOURCE_AGENTS = ROOT / '_extensions' / 'ctm-assessment' / 'AGENTS.md'
RECIPES = PROJECT / 'agents' / 'recipes.qmd'
SOURCE_SUFFIXES = {'.lua', '.py', '.ts', '.js', '.mjs', '.cjs', '.yml'}
# Things the guide mentions that a project does not hold: a folder an old project may still have.
NOT_IN_A_PROJECT = {'_extensions/ai-feedback', '_extensions/jsxgraph/jsxgraph', '_extensions/', '_ctm-stack-native', '_ctm-stack-native/'}


def package_text():
    parts = []
    for path in sorted(EXTENSIONS.rglob('*')):
        if path.is_file() and path.suffix in SOURCE_SUFFIXES and 'node_modules' not in path.parts and path.stat().st_size < 3_000_000:
            parts.append(path.read_text(encoding='utf-8', errors='replace'))
    return '\n'.join(parts)


def in_code(part, code):
    """A message is in the code as it stands, or without the component's name that the failure helper puts in front of it."""
    part = re.sub(r'(src|title)=$', '', part)  # the code writes the attribute name from a variable
    return part in code or re.sub(r'^[a-z-]+: ', '', part) in code


def table_messages(text):
    """The first column of a table whose header starts 'The render says' or 'Message starts with': its code spans."""
    found = []
    capture = False
    for line in text.splitlines():
        if re.match(r'^\|\s*(The render says|Message starts with)\s*\|', line):
            capture = True
            continue
        if capture and not line.startswith('|'):
            capture = False
        if capture and not line.startswith('|---'):
            first = line.split('|')[1]
            found += re.findall(r'`([^`]+)`', first)
    return found


class PackageFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        need(EXTENSIONS / 'ctm-assessment' / '_extension.yml', 'the installed package')
        cls.text = SOURCE_AGENTS.read_text(encoding='utf-8')

    def test_the_file_is_in_the_package_folder_and_the_install_copied_it_unchanged(self):
        self.assertTrue(SOURCE_AGENTS.is_file())
        installed = EXTENSIONS / 'ctm-assessment' / 'AGENTS.md'
        self.assertTrue(installed.is_file(), 'the package must carry AGENTS.md')
        self.assertEqual(installed.read_bytes(), SOURCE_AGENTS.read_bytes())

    def test_the_file_record_of_the_package_lists_it_with_its_hash(self):
        record = json.loads((PROJECT / '.private-extensions' / 'resolved-repos.json').read_text(encoding='utf-8'))
        listed = record['extension_sha256']['ctm-assessment']['AGENTS.md']
        self.assertEqual(listed, hashlib.sha256(SOURCE_AGENTS.read_bytes()).hexdigest())

    def test_every_path_it_names_exists_in_a_project(self):
        names = set(re.findall(r'`(_extensions/[A-Za-z0-9_./-]+)`', self.text)) | set(re.findall(r'(_extensions/[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+\.[a-z]+)', self.text))
        self.assertGreater(len(names), 8)
        for name in names - NOT_IN_A_PROJECT:
            self.assertTrue((PROJECT / name).exists(), name)

    def test_the_four_option_files_are_the_ones_the_reference_generator_names(self):
        for name, _, _ in generate.OPTION_FILES:
            self.assertIn('`_extensions/%s/options.yml`' % name, self.text)

    def test_the_commands_exist_in_the_scripts(self):
        math = (EXTENSIONS / 'math-exercise' / 'question-variants.py').read_text(encoding='utf-8')
        stack = (EXTENSIONS / 'ctm-stack' / 'question-variants.py').read_text(encoding='utf-8')
        review = (EXTENSIONS / 'math-exercise' / 'variants-review.py').read_text(encoding='utf-8')
        for command in ('generate25more',):
            self.assertIn(command, math)
            self.assertIn(command, stack)
        for command in ('agent-export', 'agent-decide'):
            self.assertIn('"%s"' % command, stack)
            self.assertIn(command, self.text)
        for flag in ('--agent-export', '--decisions', '--agent'):
            self.assertIn('"%s"' % flag, review)
            self.assertIn(flag, self.text)
        stage = (EXTENSIONS / 'ctm-stack' / 'stage-native.py').read_text(encoding='utf-8')
        for flag in ('--download', '--output'):
            self.assertIn(flag, stage)
        migrate = (EXTENSIONS / 'ctm-assessment' / 'migrate-project.py').read_text(encoding='utf-8')
        for flag in ('--check', '--filters'):
            self.assertIn("'%s'" % flag, migrate)
        self.assertIn('No old CTM installs found.', migrate)

    def test_the_messages_in_its_table_come_from_the_code(self):
        code = package_text()
        messages = table_messages(self.text)
        self.assertGreater(len(messages), 10)
        for message in messages:
            for part in [p.strip() for p in message.split('...') if len(p.strip()) > 8]:
                self.assertTrue(in_code(part, code), 'AGENTS.md quotes a message that the package does not contain: ' + part)

    def test_it_names_the_same_credential_keys_and_approval_levels_as_the_code(self):
        settings = (EXTENSIONS / 'ctm-libs' / 'read-settings.ts').read_text(encoding='utf-8')
        keys = re.search(r'const CREDENTIAL = /\^\((.*?)\)\$/', settings).group(1)
        for key in ('api-key', 'key', 'token', 'secret', 'password', 'authorization'):
            self.assertIn(key.replace('-', '[-_]?') if key == 'api-key' else key, keys)
            self.assertIn('`%s`' % key, self.text)
        history = (EXTENSIONS / 'ctm-checkers' / 'native-authoring' / 'ctm_variants' / 'history.py').read_text(encoding='utf-8')
        levels = re.search(r'APPROVAL_LEVELS\s*=\s*\(([^)]*)\)', history).group(1)
        for level in ('required', 'agent', 'optional'):
            self.assertIn(level, levels)
            self.assertIn('`%s`' % level, self.text)

    def test_the_rules_the_agent_pages_give_are_in_it(self):
        for needed in ('filters: [ctm-assessment]', '#| label:', 'strict: true', 'markdown-lint: true', '## RIGHT ##', '## WRONG ##',
                       'tab-ids.lua', 'agent-decide', 'approval:', 'resolved-repos.json'):
            self.assertIn(needed, self.text)
        self.assertIn(llms.BASE_URL + 'llms-full.txt', self.text)
        self.assertIn(llms.BASE_URL + 'llms.txt', self.text)

    def test_it_uses_none_of_the_words_the_documentation_does_not_use(self):
        for word in ('audit', 'umbrella', 'roadmap', 'for now', 'maths '):
            self.assertNotIn(word, self.text.lower(), word)
        self.assertIsNone(re.search(r'\b[0-9a-f]{40}\b', self.text))
        self.assertIsNone(re.search(r'\bP\d{1,3}\b|\bF\d{1,3}\b', self.text))


class Renders(unittest.TestCase):
    """What the package file shows works when an agent copies it into a fresh project."""

    def test_the_example_of_agents_md_renders_with_strict_and_its_python_sections_pass(self):
        need(EXTENSIONS / 'ctm-assessment' / '_extension.yml', 'the installed package')
        if shutil.which('quarto') is None:
            need(Path('/nonexistent/quarto'), 'quarto')
        text = SOURCE_AGENTS.read_text(encoding='utf-8')
        example = re.search(r'````markdown\n(.*?)\n````', text, re.S).group(1)
        yaml_block = re.search(r'```yaml\nfilters:.*?```', text, re.S).group(0).strip('`').removeprefix('yaml\n')
        work = Path(tempfile.mkdtemp(prefix='ctm-docs-agents-'))
        try:
            shutil.copytree(EXTENSIONS, work / '_extensions')
            config = yaml_block.replace('stack:\n  cas: maxima           # only if a page has STACK cards; or sympy\n', '')
            (work / '_quarto.yml').write_text('project:\n  type: default\n' + config, encoding='utf-8')
            (work / 'week-1.qmd').write_text('---\ntitle: Week 1\n---\n\n' + example + '\n', encoding='utf-8')
            done = subprocess.run(['quarto', 'render', 'week-1.qmd', '--to', 'html'], cwd=work, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            html = (work / 'week-1.html').read_text(encoding='utf-8')
            self.assertIn('week1-derivative', html)
            self.assertIn('week1-mean', html)
            self.assertNotIn('## RIGHT ##', html, 'the model answer must stay out of the page')
        finally:
            shutil.rmtree(work, ignore_errors=True)


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        need(EXTENSIONS / 'ctm-assessment' / '_extension.yml', 'the installed package')

    def test_the_messages_in_the_recipes_table_come_from_the_code(self):
        code = package_text()
        messages = table_messages(RECIPES.read_text(encoding='utf-8'))
        self.assertGreater(len(messages), 20)
        for message in messages:
            for part in [p.strip() for p in message.split('...') if len(p.strip()) > 8]:
                self.assertTrue(in_code(part, code), 'the recipes quote a message that the package does not contain: ' + part)

    def test_the_agent_pages_and_the_course_page_name_the_package_file(self):
        index = (PROJECT / 'agents' / 'index.qmd').read_text(encoding='utf-8')
        course = (PROJECT / 'start' / 'course-repo.qmd').read_text(encoding='utf-8')
        for text in (index, course):
            self.assertIn('_extensions/ctm-assessment/AGENTS.md', text)
        self.assertIn(llms.BASE_URL + 'llms.txt', course)
        self.assertIn(llms.BASE_URL + 'llms.txt', index)
        self.assertIn(llms.BASE_URL + 'llms-full.txt', index)

    def test_the_course_template_file_is_short(self):
        course = (PROJECT / 'start' / 'course-repo.qmd').read_text(encoding='utf-8')
        block = re.search(r'```\{\.markdown filename="AGENTS.md"\}\n(.*?)\n```', course, re.S).group(1)
        self.assertLessEqual(len(block.splitlines()), 14)

    def test_the_pinned_versions_box_is_on_the_first_page_and_the_option_files_on_the_rules(self):
        self.assertIn('agents-pinned-versions.md', (PROJECT / 'agents' / 'index.qmd').read_text(encoding='utf-8'))
        self.assertIn('agents-option-files.md', (PROJECT / 'agents' / 'rules.qmd').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
