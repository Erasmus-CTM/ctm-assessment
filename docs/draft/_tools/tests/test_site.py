"""The skeleton of the site: sections, navigation, banners, the licence line, engine, filters."""
import re
import unittest

import yaml

from helpers import PROJECT, need, site_pages

SECTIONS = ['start', 'math', 'python', 'explore', 'stack', 'inputs', 'feedback', 'jsxgraph', 'pages', 'exams', 'help', 'agents', 'contributing']


def front_matter(path):
    text = path.read_text(encoding='utf-8')
    found = re.match(r'---\n(.*?)\n---\n', text, re.S)
    return yaml.safe_load(found.group(1)) if found else {}


class Site(unittest.TestCase):
    def setUp(self):
        self.config = yaml.safe_load((PROJECT / '_quarto.yml').read_text(encoding='utf-8'))

    def test_every_section_has_an_index_page_with_a_title_and_a_purpose(self):
        for section in SECTIONS:
            path = PROJECT / section / 'index.qmd'
            self.assertTrue(path.is_file(), section)
            data = front_matter(path)
            self.assertTrue(data.get('title'), section)
            self.assertTrue(data.get('description') or data.get('subtitle'), section + ' needs a one-line purpose')

    def test_the_agents_page_has_the_address_the_course_template_points_to(self):
        # https://erasmus-ctm.github.io/ctm-assessment/docs/agents/ : the site is published at /docs/, so this is agents/index.html
        self.assertTrue((PROJECT / 'agents' / 'index.qmd').is_file())

    def test_the_teacher_menu_and_the_developer_menu_are_separate(self):
        navbar = self.config['website']['navbar']
        left = [item['href'] for item in navbar['left']]
        self.assertFalse([h for h in left if h.startswith('contributing/')], 'contributor pages are not in the teacher menu')
        menus = [item for item in navbar['right'] if item.get('text') == 'For developers']
        self.assertEqual(len(menus), 1)
        hrefs = [entry['href'] for entry in menus[0]['menu']]
        self.assertIn('contributing/index.qmd', hrefs)
        self.assertIn('contributing/writing.qmd', hrefs)
        for href in left + hrefs:
            self.assertTrue((PROJECT / href).is_file(), href)

    def test_every_teacher_section_is_in_the_menu(self):
        left = {item['href'].split('/')[0] for item in self.config['website']['navbar']['left']}
        self.assertEqual(left, set(SECTIONS) - {'contributing'})

    def test_draft_and_previews_are_marked_and_kept_from_search_engines(self):
        html = self.config['format']['html']
        self.assertEqual((PROJECT / html['include-in-header']).read_text(encoding='utf-8').strip(), '<meta name="robots" content="noindex, nofollow">')
        self.assertIn('Draft documentation', (PROJECT / html['include-before-body']).read_text(encoding='utf-8'))
        preview = yaml.safe_load((PROJECT / '_quarto-preview.yml').read_text(encoding='utf-8'))
        self.assertIn('preview', (PROJECT / preview['format']['html']['include-before-body']).read_text(encoding='utf-8').lower())

    def test_the_footer_states_the_licences(self):
        footer = self.config['website']['page-footer']['center']
        for needed in ('CC BY 4.0', 'CC0', "CTM Assessment's own code: AGPL-3.0-or-later", 'Included parts keep their own licences'):
            self.assertIn(needed, footer)
        self.assertNotIn('Software: AGPL', footer)
        text = (PROJECT / 'help' / 'licences-and-credits.qmd').read_text(encoding='utf-8')
        for needed in ('CC BY 4.0', 'CC0', "CTM Assessment's own code:** AGPL-3.0-or-later", '**Included parts keep their own licences.**',
                       'blob/main/NOTICE', 'Among them:', 'Font Awesome', 'Source Sans Pro', 'Anthropic SDK', 'pyodide-interaktiv', 'AGPL-3.0-or-later with a Quarto Rendered Output Exception', 'quarto-pyodide', 'mostly BSD-3-Clause', 'PSF-2.0', 'MPL-2.0', 'MIT', 'Apache-2.0', 'LGPL-3.0-or-later', 'GNU General Public License'):
            self.assertIn(needed, text)
        self.assertNotIn('(CTM Assessment and its parts): AGPL', text, 'the licence of the whole is not stated for the parts')
        self.assertNotIn('Funding and credits, and the licences', text)

    def test_the_site_lists_the_package_filter_once_and_after_the_source_filter(self):
        self.assertEqual(self.config['filters'], [{'path': '_extensions/ctm-assessment/tab-ids.lua', 'at': 'pre-ast'}, '_filters/example-source.lua', 'ctm-assessment'])
        self.assertTrue((PROJECT / '_filters' / 'example-source.lua').is_file())

    def test_no_page_lists_filters_and_every_page_sets_the_markdown_engine(self):
        # Quarto 1.11 needs `engine: markdown` on the page itself; a project setting did not help there.
        for path in site_pages():
            data = front_matter(path)
            where = str(path.relative_to(PROJECT))
            self.assertNotIn('filters', data, where + ' must not list filters: the site does')
            self.assertEqual(data.get('engine'), 'markdown', where + ' needs `engine: markdown` in its header')

    def test_stack_pages_say_they_use_maxima(self):
        self.assertEqual(self.config['stack']['cas'], 'maxima')

    def test_the_profiles_do_not_name_the_runtime_folder_the_build_does(self):
        # The folder is named by the content of the staged package, so a profile file cannot name it.
        for name in ('_quarto-draft.yml', '_quarto-preview.yml'):
            data = yaml.safe_load((PROJECT / name).read_text(encoding='utf-8')) or {}
            self.assertNotIn('stack', data, name)
            self.assertNotIn('maxima-runtime-v4', (PROJECT / name).read_text(encoding='utf-8'), name)
        self.assertIn('/_quarto-runtime.yml', (PROJECT / '.gitignore').read_text(encoding='utf-8'))

class BuiltSite(unittest.TestCase):
    """Needs `python docs/draft/_tools/build.py` first (CI does it)."""

    def test_the_service_worker_sits_at_the_site_root_so_its_scope_stays_inside_the_subtree(self):
        site = PROJECT / '_site'
        need(site / 'index.html', 'the built site')
        # Every page loads the worker from its own site root, so at /docs/ its scope is /docs/ and at /preview/pr-N/ it is that
        # folder. The examples site's own worker, at /ctm-assessment/, has a scope that contains /docs/ and /preview/; the browser
        # uses the registration with the most specific scope, so a page of the draft or a preview is controlled by its own worker.
        self.assertTrue((site / 'coi-serviceworker.js').is_file() or not any('coi-serviceworker' in p.read_text(encoding='utf-8') for p in site.rglob('*.html')))
        for page in site.rglob('*.html'):
            if 'site_libs' in page.parts:
                continue
            for href in re.findall(r'<script src="([^"]*coi-serviceworker\.js)"', page.read_text(encoding='utf-8')):
                resolved = (page.parent / href).resolve()
                self.assertEqual(resolved, (site / 'coi-serviceworker.js').resolve(), str(page))

    def test_every_page_has_the_noindex_tag_and_the_banner(self):
        site = PROJECT / '_site'
        need(site / 'index.html', 'the built site')
        for page in site.rglob('*.html'):
            if 'site_libs' in page.parts or page.name in ('404.html',):
                continue
            text = page.read_text(encoding='utf-8')
            self.assertIn('<meta name="robots" content="noindex, nofollow">', text, str(page))
            self.assertIn('Draft documentation.', text, str(page))


if __name__ == '__main__':
    unittest.main()
