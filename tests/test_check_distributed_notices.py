"""tools/ci/check-distributed-notices.py: the package ZIP carries a NOTICE for each vendored file, and the licence texts that
the NOTICE points to."""
import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('check_distributed_notices', ROOT / 'tools/ci/check-distributed-notices.py')
notices = importlib.util.module_from_spec(spec)
spec.loader.exec_module(notices)

# The shape of ctm-libs' NOTICE: numbered headings underlined with dashes, each listed file at the start of a line.
LIBS_NOTICE = '''ctm-libs: notices of derived and vendored material
==================================================

Paths are relative to this folder; the full licence texts are in LICENSES/ here.

1. Vendored and derived files
-----------------------------

runtime/coi-serviceworker.js
  Upstream: gzuidhof/coi-serviceworker.
  Upstream licence, as written (full text: LICENSES/coi-serviceworker-MIT.txt):
    "Permission is hereby granted, free of charge, ..."

ui/vendor/sortable.min.js
  Upstream: SortableJS/Sortable, file Sortable.min.js, unmodified.
  Licence: MIT; full text in ui/vendor/sortable.LICENSE.

feedback/anthropic-sdk.js
  A browser bundle of @anthropic-ai/sdk. Apache License, Version 2.0; text:
    feedback/anthropic-sdk.LICENSE. The SDK's own copy of qs; text: LICENSES/anthropic-sdk-qs-BSD-3-Clause.txt
    (the package's src/internal/qs/LICENSE.md).

2. Files not stored here that the build copies into a site
-----------------------------------------------------------

assets.json names npm packages (mathjax 3.2.2, katex) that a build copies into a site.
'''
PACKAGE_NOTICE = '''ctm-assessment: notices of derived and vendored material

- jsxgraph/jsxgraph-quarto: its folder holds resources/js/jsxgraphcore.js and resources/css/jsxgraph.css (JSXGraph).
'''


def good_files():
    return {
        'LICENSE': 'AGPL',
        '_extensions/ctm-libs/NOTICE': LIBS_NOTICE,
        '_extensions/ctm-libs/LICENSE': 'AGPL',
        '_extensions/ctm-libs/runtime/coi-serviceworker.js': '/* Based on gzuidhof */',
        '_extensions/ctm-libs/runtime/mathjax-opaque-adaptor.js': '// configures MathJax, the project\'s own',
        '_extensions/ctm-libs/LICENSES/coi-serviceworker-MIT.txt': 'MIT',
        '_extensions/ctm-libs/ui/vendor/sortable.min.js': '/*! Sortable */',
        '_extensions/ctm-libs/ui/vendor/sortable.LICENSE': 'MIT',
        '_extensions/ctm-libs/feedback/anthropic-sdk.js': '/* bundle */',
        '_extensions/ctm-libs/feedback/anthropic-sdk.LICENSE': 'Apache-2.0',
        '_extensions/ctm-libs/LICENSES/anthropic-sdk-qs-BSD-3-Clause.txt': 'BSD',
        '_extensions/jsxgraph/LICENSE': 'MIT',
        '_extensions/jsxgraph/resources/js/jsxgraphcore.js': '/* JSXGraph */',
        '_extensions/jsxgraph/resources/css/jsxgraph.css': '.JXG {}',
        '_extensions/ctm-stack/stack-board/NOTICE': 'jsxgraphcore.min.js, jsxgraph.min.css  (JSXGraph 1.12.2, unmodified)\n',
        '_extensions/ctm-stack/stack-board/jsxgraphcore.min.js': '/* JSXGraph */',
        '_extensions/ctm-stack/stack-board/jsxgraph.min.css': '.JXG {}',
        '_extensions/ctm-assessment/licenses/ctm-assessment-NOTICE.txt': PACKAGE_NOTICE,
        '_extensions/ctm-assessment/licenses/ctm-assessment.txt': 'AGPL',
    }


class DistributedNotices(unittest.TestCase):
    def zip(self, files):
        folder = Path(tempfile.mkdtemp(prefix='ctm-notices-zip-'))
        self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
        archive = folder / 'ctm-assessment.zip'
        with zipfile.ZipFile(archive, 'w') as out:
            for name in sorted({str(Path(name).parent) + '/' for name in files if '/' in name}):
                out.writestr(name, '')  # folder entries, as shutil.make_archive writes them
            for name, text in files.items():
                out.writestr(name, text)
        return archive

    def problems(self, files):
        return notices.check(self.zip(files))[0]

    def test_the_runtime_needs_its_own_notices(self):
        files = good_files()
        folder = 'course/_ctm-stack-native/'
        for name in ('release-manifest.json', 'package.json'):
            files[folder + name] = '{}'
        missing = self.problems(files)
        self.assertEqual(len(missing), 7)
        for message in missing:
            self.assertIn(folder, message)
            files[message.split(': ')[-1]] = 'text'
        self.assertFalse(self.problems(files))
        files[folder + 'SOURCE-OFFER.txt'] = ' '
        self.assertIn('SOURCE-OFFER.txt', str(self.problems(files)))

    def test_a_complete_package_passes(self):
        problems, summary = notices.check(self.zip(good_files()))
        self.assertEqual(problems, [])
        self.assertIn('3 listed file(s) in 1', summary[0])
        for path in ('anthropic-sdk.js', 'sortable.min.js', 'coi-serviceworker.js', 'jsxgraphcore.js', 'jsxgraph.css', 'jsxgraphcore.min.js'):
            self.assertIn(path, summary[1])
        self.assertNotIn('mathjax-opaque-adaptor.js', summary[1], 'a file of the project that names MathJax is not vendored MathJax')

    def test_a_missing_licence_text_is_reported_with_its_entry(self):
        for text in ('LICENSES/coi-serviceworker-MIT.txt', 'ui/vendor/sortable.LICENSE', 'LICENSES/anthropic-sdk-qs-BSD-3-Clause.txt'):
            files = good_files()
            del files['_extensions/ctm-libs/' + text]
            problems = self.problems(files)
            self.assertEqual(len(problems), 1, problems)
            self.assertIn('the licence text ' + text, problems[0])
            self.assertIn('_extensions/ctm-libs/NOTICE', problems[0])

    def test_an_upstream_path_in_the_details_is_not_a_licence_text_of_the_zip(self):
        # "(the package's src/internal/qs/LICENSE.md)" names a file of the upstream package, not one the ZIP must hold.
        self.assertEqual(self.problems(good_files()), [])
        self.assertEqual(notices.LICENCE_REFERENCE.findall("(the package's src/internal/qs/LICENSE.md)"), [])
        self.assertEqual(notices.LICENCE_REFERENCE.findall('text: LICENSES/a-MIT.txt. And ui/vendor/x.LICENSE, too'),
                         ['LICENSES/a-MIT.txt', 'ui/vendor/x.LICENSE'])

    def test_a_listed_file_that_the_zip_does_not_hold_is_reported(self):
        files = good_files()
        del files['_extensions/ctm-libs/ui/vendor/sortable.min.js']
        problems = self.problems(files)
        self.assertTrue(any('"ui/vendor/sortable.min.js" is listed' in problem for problem in problems), problems)

    def test_an_entry_without_a_licence_text_is_reported(self):
        files = good_files()
        files['_extensions/ctm-libs/NOTICE'] = LIBS_NOTICE.replace('  Licence: MIT; full text in ui/vendor/sortable.LICENSE.\n', '  Licence: MIT.\n')
        problems = self.problems(files)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn('"ui/vendor/sortable.min.js" names no licence text', problems[0])

    def test_a_package_without_a_vendored_section_fails_instead_of_checking_nothing(self):
        files = good_files()
        files['_extensions/ctm-libs/NOTICE'] = LIBS_NOTICE.replace('Vendored and derived files', 'Third-party files')
        problems = self.problems(files)
        self.assertTrue(any('No NOTICE in the ZIP has a "Vendored and derived files" section' in problem for problem in problems), problems)

    def test_a_known_vendored_file_that_no_notice_names_is_reported(self):
        # A deliberately missing notice: the package NOTICE no longer names JSXGraph's files in the jsxgraph folder.
        files = good_files()
        files['_extensions/ctm-assessment/licenses/ctm-assessment-NOTICE.txt'] = 'ctm-assessment: notices\n'
        problems = self.problems(files)
        self.assertEqual(sorted(problem.split(' ')[0] for problem in problems),
                         ['_extensions/jsxgraph/resources/css/jsxgraph.css', '_extensions/jsxgraph/resources/js/jsxgraphcore.js'])
        self.assertIn('(JSXGraph) is not named in any NOTICE', problems[0])

    def test_a_notice_of_another_extension_does_not_cover_a_file(self):
        # stack-board's NOTICE names jsxgraphcore.min.js; a copy of that file in another extension is not covered by it.
        files = good_files()
        files['_extensions/math-exercise/vendor/jsxgraphcore.min.js'] = '/* JSXGraph */'
        problems = self.problems(files)
        self.assertEqual(len(problems), 1, problems)
        self.assertTrue(problems[0].startswith('_extensions/math-exercise/vendor/jsxgraphcore.min.js (JSXGraph)'), problems)
        files['_extensions/math-exercise/NOTICE'] = 'vendor/jsxgraphcore.min.js: JSXGraph, LGPL-3.0-or-later OR MIT\n'
        self.assertEqual(self.problems(files), [])

    def test_the_package_notice_does_not_cover_an_extension_that_ships_its_own(self):
        # The package NOTICE names coi-serviceworker.js and anthropic-sdk.js (its summary of ctm-libs), but ctm-libs ships a
        # NOTICE of its own, so only that NOTICE covers ctm-libs' files.
        files = good_files()
        files['_extensions/ctm-assessment/licenses/ctm-assessment-NOTICE.txt'] = (
            PACKAGE_NOTICE + '- Erasmus-CTM/ctm-libs: coi-serviceworker.js (MIT), Sortable.js (MIT), anthropic-sdk.js\n')
        self.assertEqual(self.problems(files), [])
        for name, entry in (('coi-serviceworker.js', 'runtime/coi-serviceworker.js\n'), ('anthropic-sdk.js', 'feedback/anthropic-sdk.js\n')):
            changed = dict(files)
            start = LIBS_NOTICE.index(entry)
            end = LIBS_NOTICE.index('\n\n', start) + 2
            changed['_extensions/ctm-libs/NOTICE'] = LIBS_NOTICE[:start] + LIBS_NOTICE[end:]
            problems = self.problems(changed)
            self.assertEqual(len(problems), 1, (name, problems))
            self.assertTrue(problems[0].startswith(f'_extensions/ctm-libs/{entry.strip()} ('), problems)
            self.assertIn('(_extensions/ctm-libs/NOTICE)', problems[0])

    def test_a_nested_notice_of_the_extension_shuts_out_the_package_notice_too(self):
        # ctm-stack ships NOTICEs in stack-board/ and native/ only; a vendored file elsewhere in ctm-stack is not covered
        # by the package NOTICE, even when that names it.
        files = good_files()
        files['_extensions/ctm-stack/vendor/sortable.min.js'] = '/*! Sortable */'
        files['_extensions/ctm-assessment/licenses/ctm-assessment-NOTICE.txt'] = PACKAGE_NOTICE + 'sortable.min.js\n'
        problems = self.problems(files)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn('_extensions/ctm-stack/ ships a NOTICE, but none in this file\'s folder or above it', problems[0])

    def test_a_vendored_section_names_a_file_only_as_its_entry(self):
        # When the whole entry goes, check (a) no longer checks the file's licence texts; a mention elsewhere in the same
        # NOTICE does not cover the file.
        files = good_files()
        start = LIBS_NOTICE.index('runtime/coi-serviceworker.js\n')
        end = LIBS_NOTICE.index('\n\n', start) + 2
        files['_extensions/ctm-libs/NOTICE'] = (LIBS_NOTICE[:start] + LIBS_NOTICE[end:]
                                                + '\n3. Interfaces\n-------------\n\nruntime/coi-serviceworker.js is loaded by the page.\n')
        problems = self.problems(files)
        self.assertEqual(len(problems), 1, problems)
        self.assertTrue(problems[0].startswith('_extensions/ctm-libs/runtime/coi-serviceworker.js (coi-serviceworker) is not named'), problems)

    def test_mathjax_and_the_other_known_files_are_found_wherever_they_are(self):
        for path, what in (('_extensions/ctm-stack/vendor/mathjax/tex-chtml.js', 'MathJax'),
                           ('_extensions/py-exercise/mml-svg.js', 'MathJax'),
                           ('_extensions/py-exercise/lib/Sortable.min.js', 'Sortable'),
                           ('_extensions/pyodide-interaktiv/coi-serviceworker.js', 'coi-serviceworker'),
                           ('_extensions/math-exercise/anthropic-sdk.js', 'the Anthropic SDK bundle')):
            files = good_files()
            files[path] = '/* vendored */'
            problems = self.problems(files)
            self.assertEqual(len(problems), 1, (path, problems))
            self.assertTrue(problems[0].startswith(f'{path} ({what}) is not named'), problems)

    def test_a_name_counts_only_as_a_whole_file_name(self):
        self.assertTrue(notices.named('jsxgraphcore.js', 'holds resources/js/jsxgraphcore.js and the CSS.'))
        self.assertTrue(notices.named('sortable.min.js', 'file Sortable.min.js, unmodified'))
        self.assertFalse(notices.named('jsxgraphcore.js', 'jsxgraphcore.min.js, jsxgraph.min.css'))
        self.assertFalse(notices.named('jsxgraph.css', 'my-jsxgraph.css'))
        self.assertFalse(notices.named('coi-serviceworker.js', 'coi-serviceworker.js.map'))

    def test_the_cli_exits_1_on_a_problem_and_0_without(self):
        good = self.zip(good_files())
        files = good_files()
        del files['_extensions/ctm-libs/LICENSES/coi-serviceworker-MIT.txt']
        bad = self.zip(files)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(notices.main([str(good)]), 0)
        self.assertIn('Checked 3 listed file(s)', out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(notices.main([str(bad)]), 1)
        self.assertIn('::error title=Licence notice in the package ZIP::', out.getvalue())

    def test_this_repository_notice_names_the_jsxgraph_files_that_the_package_ships(self):
        # The package carries this NOTICE as _extensions/ctm-assessment/licenses/ctm-assessment-NOTICE.txt; jsxgraph-quarto has none.
        text = (ROOT / 'NOTICE').read_text(encoding='utf-8')
        for name in ('jsxgraphcore.js', 'jsxgraph.css'):
            self.assertTrue(notices.named(name, text), name)
        self.assertIn('resources/upstream/LICENSE.LGPL', text)
        self.assertIn('resources/upstream/LICENSE.MIT', text)


if __name__ == '__main__':
    unittest.main()
