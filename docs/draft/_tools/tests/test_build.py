"""The build fails on warnings, except the ones the allow-list names."""
import hashlib
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from helpers import ROOT, TOOLS

sys.path.insert(0, str(TOOLS))
import build  # noqa: E402

LOG = '''
[1/2] feedback/without-ai-demo.qmd
WARN: AI feedback is off for this build, so the activity shows no feedback.

[2/2] math/index.qmd
\x1b[33mWARN: Unknown option `colour` in a math-exercise block.\x1b[0m
  It was ignored.
(W) another message
'''


class Warnings(unittest.TestCase):
    def test_warnings_are_found_with_their_page_and_continued_lines(self):
        found = build.parse_warnings(LOG)
        self.assertEqual(len(found), 3)
        self.assertEqual(found[0][0], 'feedback/without-ai-demo.qmd')
        self.assertEqual(found[1][0], 'math/index.qmd')
        self.assertIn('It was ignored.', found[1][1])

    def test_only_the_named_page_and_text_are_allowed(self):
        allowed = build.load_allowed()
        left = build.unallowed(build.parse_warnings(LOG), allowed)
        self.assertEqual([page for page, _ in left], ['math/index.qmd', 'math/index.qmd'])

    def test_the_allowed_message_on_another_page_still_fails(self):
        allowed = build.load_allowed()
        text = 'WARN: AI feedback is off for this build, so nothing shows.'
        self.assertEqual(len(build.unallowed([('pages/embed.qmd', text)], allowed)), 1)

    def test_the_allow_list_has_narrow_entries_with_a_reason(self):
        data = yaml.safe_load((TOOLS / 'allowed-warnings.yml').read_text(encoding='utf-8'))['allowed']
        self.assertEqual(data[0]['page'], 'feedback/without-ai-demo.qmd')
        # The STACK pages publish live cards that an agent approved (approval: agent), and the filter says so once per card.
        # Nothing else about variants is allowed: a card with no approved variant, or a stale one, must still stop the build.
        for entry in data[1:]:
            self.assertTrue(entry['page'].startswith('stack/'), entry)
            self.assertEqual(entry['contains'], 'published variants were approved by an agent only')
        self.assertTrue(all(e['reason'] and e['contains'] for e in data))

    def test_a_card_without_an_approved_variant_still_fails(self):
        allowed = build.load_allowed()
        for text in ['ctm-stack: stack-x: agent variants publishing needs at least one current approved variant (by a person or an agent)',
                     'ctm-stack: stack-x: 3 current approved variants; target 4',
                     'ctm-stack: stack-x: 2 current variants approved by an agent only are not published at approval: required']:
            self.assertEqual(len(build.unallowed([('stack/index.qmd', 'WARN: ' + text)], allowed)), 1, text)

    def test_the_agent_message_is_allowed_only_on_the_stack_pages(self):
        allowed = build.load_allowed()
        text = 'ctm-stack: stack-x: 3 of 3 published variants were approved by an agent only'
        self.assertEqual(build.unallowed([('stack/index.qmd', text)], allowed), [])
        self.assertEqual(len(build.unallowed([('math/variants.qmd', text)], allowed)), 1)

    def test_the_docs_site_uses_agent_approval(self):
        config = yaml.safe_load((TOOLS.parent / '_quarto.yml').read_text(encoding='utf-8'))
        self.assertEqual(config['ctm-assessment']['variants']['approval'], 'agent')


class SharedRuntime(unittest.TestCase):
    """The pages and the published folder name the runtime the same way: by the hash of the staged package.json."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='ctm-docs-rt-')
        self.addCleanup(self.tmp.cleanup)
        self.package = Path(self.tmp.name) / 'pkg'
        self.package.mkdir()
        (self.package / 'package.json').write_text('{"releaseRecordSha256": "abc"}\n', encoding='utf-8')
        self.profile = Path(self.tmp.name) / '_quarto-runtime.yml'
        patcher = mock.patch.object(build, 'RUNTIME_PROFILE', self.profile)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_folder_is_named_by_the_first_16_digits_of_the_package_hash(self):
        digest = hashlib.sha256(b'{"releaseRecordSha256": "abc"}\n').hexdigest()
        self.assertEqual(build.runtime_name(self.package), 'maxima-' + digest[:16])

    def test_another_package_gets_another_folder(self):
        first = build.runtime_name(self.package)
        (self.package / 'package.json').write_text('{"stackRevision": "new"}\n', encoding='utf-8')
        self.assertNotEqual(build.runtime_name(self.package), first)

    def test_the_build_and_the_page_assembler_agree_on_the_name(self):
        spec = importlib.util.spec_from_file_location('assemble_pages', ROOT / 'tools' / 'ci' / 'assemble-pages.py')
        publisher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(publisher)
        self.assertEqual(publisher.runtime_name(self.package), build.runtime_name(self.package))

    def test_the_name_is_the_package_hash_that_ctm_stack_reports(self):
        # ctm-stack's native/runtime-resources.py: packageHash = SHA-256 of package.json. Checked when the package is installed.
        path = TOOLS.parent / '_extensions' / 'ctm-stack' / 'native' / 'runtime-resources.py'
        if not path.is_file():
            self.skipTest('the ctm-stack extension is not installed here')
        spec = importlib.util.spec_from_file_location('runtime_resources', path)
        resources = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(resources)
        (self.package / 'package.json').write_text('{"runtimeAssets": [], "stackFiles": []}\n', encoding='utf-8')
        self.assertEqual('maxima-' + resources.resources(self.package)['packageHash'][:16], build.runtime_name(self.package))

    def test_the_generated_profile_carries_the_url_with_that_name(self):
        url = build.write_runtime_profile(self.package)
        self.assertEqual(url, '/ctm-assessment/runtime/%s/' % build.runtime_name(self.package))
        self.assertEqual(yaml.safe_load(self.profile.read_text(encoding='utf-8')), {'stack': {'runtime-url': url}})

    def test_without_a_package_there_is_no_profile(self):
        self.profile.write_text('stale', encoding='utf-8')
        self.assertIsNone(build.write_runtime_profile(None))
        self.assertFalse(self.profile.exists())

    def test_the_package_comes_from_the_environment_or_the_project_folder(self):
        with mock.patch.dict(os.environ, {'CTM_STACK_NATIVE_PACKAGE': str(self.package)}):
            self.assertEqual(build.runtime_package(), self.package)
        with mock.patch.dict(os.environ, {'CTM_STACK_NATIVE_PACKAGE': str(Path(self.tmp.name) / 'none')}):
            self.assertIsNone(build.runtime_package())


class Workflow(unittest.TestCase):
    """The shape of .github/workflows/docs-draft.yml: it builds and checks, and publishes nothing."""

    @classmethod
    def setUpClass(cls):
        cls.text = (ROOT / '.github' / 'workflows' / 'docs-draft.yml').read_text(encoding='utf-8')
        cls.flow = yaml.safe_load(cls.text)

    def test_the_workflow_has_read_only_permissions_and_no_publishing_job(self):
        self.assertEqual(self.flow['permissions'], {'contents': 'read'})
        self.assertEqual(sorted(self.flow['jobs']), ['build', 'current-quarto', 'smoke'])
        for name, job in self.flow['jobs'].items():
            self.assertNotIn('permissions', job, name)
            self.assertNotIn('environment', job, name)
        for forbidden in ('gh-pages', 'publish-pages', 'git push', '--remote', 'github.token'):
            self.assertNotIn(forbidden, self.text)

    def test_main_is_built_by_the_examples_workflow_that_calls_this_one(self):
        self.assertNotIn('push', self.flow[True])
        self.assertIn('workflow_call', self.flow[True])
        examples = yaml.safe_load((ROOT / '.github' / 'workflows' / 'examples-pages.yml').read_text(encoding='utf-8'))
        self.assertEqual(examples['jobs']['docs']['uses'], './.github/workflows/docs-draft.yml')

    def test_only_pull_requests_cancel_runs_and_the_group_tells_event_kinds_apart(self):
        flow_concurrency = self.flow['concurrency']
        self.assertEqual(flow_concurrency['cancel-in-progress'], "${{ github.event_name == 'pull_request' }}")
        self.assertIn('github.event_name', flow_concurrency['group'])
        self.assertIn('github.ref', flow_concurrency['group'])

    def test_a_pull_request_builds_only_while_open_and_a_label_only_for_docs_smoke(self):
        condition = self.flow['jobs']['build']['if']
        for needed in ("github.event.pull_request.state == 'open'", "github.event.label.name == 'docs-smoke'"):
            self.assertIn(needed, condition)
        self.assertEqual(self.flow[True]['pull_request']['types'], ['opened', 'synchronize', 'reopened', 'labeled'])

    def test_every_build_uses_the_draft_profile(self):
        build = next(step for step in self.flow['jobs']['build']['steps'] if str(step.get('name', '')).startswith('Build the documentation'))
        self.assertTrue(build['run'].endswith('--profile draft'))
        self.assertNotIn('preview', '\n'.join(line for line in self.text.splitlines() if not line.lstrip().startswith('#')))

    def test_a_label_gets_its_own_group_that_cannot_be_build(self):
        self.assertIn("format('label-{0}', github.event.label.name)", self.flow['concurrency']['group'])

    def test_only_the_docs_text_tests_of_the_public_text_file_run_here(self):
        self.assertIn("-k text_removed_earlier -k no_text_calls", self.text)

    def test_the_cache_key_covers_the_files_that_decide_the_staged_package(self):
        for needed in ('hashFiles(', 'native/release.json', 'native/stack-pin.json', 'native/stack-files.json', 'native/classified-errcatch.lisp',
                       'native/units-maximalocal.mac', 'stage-native.py'):
            self.assertIn(needed, self.text)
        self.assertNotIn('recordSha256', self.text)
        self.assertNotIn('maxima-runtime-v4', self.text)

    def test_the_public_text_check_and_vale_run_with_a_pinned_vale(self):
        self.assertIn("test_public_text.py", self.text)
        steps = self.flow['jobs']['build']['steps']
        vale = [step for step in steps if str(step.get('uses', '')).startswith('errata-ai/vale-action')]
        self.assertEqual(len(vale), 1)
        self.assertRegex(str(vale[0]['with']['version']), r'^\d+\.\d+\.\d+$')
        order = [step.get('name', '') for step in steps]
        self.assertLess(next(i for i, n in enumerate(order) if n.startswith('Build the documentation')), next(i for i, n in enumerate(order) if n.startswith('Public text')))


class Vale(unittest.TestCase):
    """.vale.ini matches the pages from the repository root (as CI calls Vale) and from docs/draft."""

    @staticmethod
    def expand(pattern):
        """Brace alternatives of a Vale glob, one pattern each."""
        start = pattern.find('{')
        if start < 0:
            return [pattern]
        depth, end = 0, start
        for index in range(start, len(pattern)):
            depth += pattern[index] == '{'
            depth -= pattern[index] == '}'
            if depth == 0:
                end = index
                break
        options = []
        level, current = 0, ''
        for char in pattern[start + 1:end]:
            if char == ',' and level == 0:
                options.append(current)
                current = ''
                continue
            level += char == '{'
            level -= char == '}'
            current += char
        options.append(current)
        return [item for option in options for item in Vale.expand(pattern[:start] + option + pattern[end + 1:])]

    @staticmethod
    def matches(pattern, path):
        import re
        regex = re.escape(pattern).replace(r'\*\*/', '(?:.*/)?').replace(r'\*', '[^/]*')
        return re.fullmatch(regex, path) is not None

    def sections(self):
        found, current = {}, None
        for line in (TOOLS.parent / '.vale.ini').read_text(encoding='utf-8').splitlines():
            if line.startswith('[') and line != '[formats]':
                current = found.setdefault(line.strip('[]'), [])
            elif current is not None and line.strip():
                current.append(line.strip())
        return found

    def test_the_sections_match_every_page_from_either_folder(self):
        from helpers import PROJECT, site_pages
        styled = [pattern for pattern, lines in self.sections().items() if 'BasedOnStyles = CTM' in lines]
        self.assertEqual(len(styled), 1)
        for page in site_pages():
            relative = page.relative_to(PROJECT).as_posix()
            if relative == 'contributing/writing.qmd':
                continue
            for path in (relative, 'docs/draft/' + relative):
                self.assertTrue(any(self.matches(option, path) for option in self.expand(styled[0])), path)

    def test_the_style_guide_page_is_the_one_exception_from_either_folder(self):
        (pattern,) = [p for p, lines in self.sections().items() if 'BasedOnStyles =' in lines]
        for path in ('contributing/writing.qmd', 'docs/draft/contributing/writing.qmd'):
            self.assertTrue(any(self.matches(option, path) for option in self.expand(pattern)), path)

    def test_the_section_names_start_with_the_any_folder_prefix(self):
        for pattern in self.sections():
            self.assertTrue(pattern.startswith('{**/,}'), pattern)


class CleanCheckout(unittest.TestCase):
    """A clean checkout has no _generated/ (it is git-ignored), but `quarto add` in the install step reads every page."""

    def test_the_included_generated_pages_exist_when_the_install_starts(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            (project / 'sub').mkdir()
            (project / 'sub' / 'page.qmd').write_text('Text.\n\n{{< include ../_generated/migrate-exit-codes.md >}}\n', encoding='utf-8')
            seen = []

            def fake_run(command, **kwargs):
                seen.append((project / '_generated' / 'migrate-exit-codes.md').is_file())
                return mock.Mock(returncode=1)  # stop after the install step

            with mock.patch.object(build, 'PROJECT', project), mock.patch.object(build, 'run', fake_run), \
                    mock.patch.object(sys, 'argv', ['build.py']):
                self.assertEqual(build.main(), 1)
            self.assertEqual(seen, [True])

    def test_an_existing_generated_page_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            (project / '_generated').mkdir()
            (project / '_generated' / 'a.md').write_text('real', encoding='utf-8')
            (project / 'page.qmd').write_text('{{< include _generated/a.md >}}\n{{< include _generated/b.md >}}\n', encoding='utf-8')
            self.assertEqual(build.write_placeholders(project), ['b.md'])
            self.assertEqual((project / '_generated' / 'a.md').read_text(encoding='utf-8'), 'real')

    def test_includes_in_md_pages_get_a_placeholder_too(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            (project / 'page.md').write_text('{{< include _generated/c.md >}}\n', encoding='utf-8')
            self.assertEqual(build.write_placeholders(project), ['c.md'])

    def test_a_placeholder_left_after_generate_stops_the_build(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            (project / '_generated').mkdir()
            (project / '_generated' / 'real.md').write_text('| a |\n', encoding='utf-8')
            (project / '_generated' / 'stray.md').write_text(build.PLACEHOLDER + '\n', encoding='utf-8')
            self.assertEqual(build.leftover_placeholders(project), ['stray.md'])

            def fake_run(command, **kwargs):
                return mock.Mock(returncode=0)  # generate.py "succeeds" but leaves stray.md

            with mock.patch.object(build, 'PROJECT', project), mock.patch.object(build, 'run', fake_run), \
                    mock.patch.object(sys, 'argv', ['build.py', '--skip-install']):
                self.assertEqual(build.main(), 1)


if __name__ == '__main__':
    unittest.main()
