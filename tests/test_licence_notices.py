"""setup-feedback-integration.py ship_licence_notices: the package carries each component's licence, its NOTICE and
the text of coi-serviceworker.js inside _extensions/ (`quarto add` installs nothing else)."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('setup_feedback_integration', ROOT / 'scripts/setup-feedback-integration.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)

MIT = (ROOT / 'integration/assets-licences/coi-serviceworker-MIT.txt').read_text(encoding='utf-8')
SDK = ('feedback/anthropic-sdk.js', '/* @anthropic-ai/sdk */')


def write(path, text='x'):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


class ShipLicenceNotices(unittest.TestCase):
    def package(self, libs_extra=(), libs_notice=False):
        temp = Path(tempfile.mkdtemp(prefix='ctm-notices-'))
        self.addCleanup(lambda: __import__('shutil').rmtree(temp, ignore_errors=True))
        sources, extensions, folders = {}, {}, {}
        root = temp / 'package' / '_extensions'
        for name in ('ctm-libs', 'ctm-assessment'):
            source = temp / 'src' / name
            write(source / 'LICENSE', 'AGPL of ' + name)
            write(source / 'NOTICE', 'NOTICE of ' + name)
            write(root / name / '_extension.yml')
            sources[name], extensions[name] = source, [name]
        write(root / 'ctm-libs' / 'runtime' / 'coi-serviceworker.js', '/* Based on gzuidhof */')
        for relative, text in libs_extra:
            write(root / 'ctm-libs' / relative, text)
        if libs_notice:
            write(root / 'ctm-libs' / 'NOTICE', 'the extension\'s own')
        hashes = {'ctm-assessment': {}, 'ctm-libs': {}}
        return root, sources, extensions, hashes

    def test_the_package_notice_and_each_licence_travel_and_are_recorded(self):
        root, sources, extensions, hashes = self.package()
        setup.ship_licence_notices(root, sources, extensions, hashes)
        licences = root / 'ctm-assessment' / 'licenses'
        self.assertEqual((licences / 'ctm-assessment-NOTICE.txt').read_text(), 'NOTICE of ctm-assessment')
        self.assertEqual((licences / 'ctm-assessment.txt').read_text(), 'AGPL of ctm-assessment')
        self.assertEqual((licences / 'ctm-libs.txt').read_text(), 'AGPL of ctm-libs')
        self.assertEqual((licences / 'ctm-libs-NOTICE.txt').read_text(), 'NOTICE of ctm-libs')
        for name in ('ctm-assessment-NOTICE.txt', 'ctm-libs-NOTICE.txt'):
            self.assertEqual(hashes['ctm-assessment']['licenses/' + name], hashlib.sha256((licences / name).read_bytes()).hexdigest())

    def test_a_component_with_its_own_notice_in_its_extension_folder_is_not_copied(self):
        root, sources, extensions, hashes = self.package(libs_notice=True)
        setup.ship_licence_notices(root, sources, extensions, hashes)
        self.assertFalse((root / 'ctm-assessment' / 'licenses' / 'ctm-libs-NOTICE.txt').exists())

    def test_every_folder_of_a_repository_gets_the_licence_and_the_notice_goes_once(self):
        root, sources, extensions, hashes = self.package()
        write(root / 'choice-exercise' / '_extension.yml')
        extensions['ctm-assessment'] = ['ctm-assessment', 'choice-exercise']
        setup.ship_licence_notices(root, sources, extensions, hashes)
        licences = root / 'ctm-assessment' / 'licenses'
        self.assertEqual((licences / 'choice-exercise.txt').read_text(), 'AGPL of ctm-assessment')
        self.assertIn('licenses/choice-exercise.txt', hashes['ctm-assessment'])
        self.assertTrue((licences / 'ctm-assessment.txt').is_file())
        self.assertTrue((licences / 'ctm-assessment-NOTICE.txt').is_file())
        self.assertFalse((licences / 'choice-exercise-NOTICE.txt').exists())

    def test_a_second_folder_with_its_own_licence_gets_no_copy(self):
        root, sources, extensions, hashes = self.package()
        write(root / 'choice-exercise' / 'LICENSE', 'its own')
        extensions['ctm-assessment'] = ['ctm-assessment', 'choice-exercise']
        setup.ship_licence_notices(root, sources, extensions, hashes)
        self.assertFalse((root / 'ctm-assessment' / 'licenses' / 'choice-exercise.txt').exists())

    def test_the_notice_travels_when_only_a_second_folder_has_none(self):
        root, sources, extensions, hashes = self.package(libs_notice=True)
        write(root / 'more' / 'LICENSE', 'its own')
        extensions['ctm-libs'] = ['ctm-libs', 'more']
        setup.ship_licence_notices(root, sources, extensions, hashes)
        self.assertEqual((root / 'ctm-assessment' / 'licenses' / 'ctm-libs-NOTICE.txt').read_text(), 'NOTICE of ctm-libs')

    def test_coi_serviceworker_without_its_licence_text_gets_the_mit_text_and_with_it_does_not(self):
        root, sources, extensions, hashes = self.package()
        setup.ship_licence_notices(root, sources, extensions, hashes)
        text = (root / 'ctm-assessment' / 'licenses' / 'coi-serviceworker-MIT.txt').read_text(encoding='utf-8')
        self.assertIn('Copyright (c) 2021 Guido Zuidhof', text)
        self.assertIn('Permission is hereby granted', text)
        self.assertIn('licenses/coi-serviceworker-MIT.txt', hashes['ctm-assessment'])
        root, sources, extensions, hashes = self.package(libs_extra=[('LICENSES/coi-serviceworker-MIT.txt', MIT)])
        setup.ship_licence_notices(root, sources, extensions, hashes)
        self.assertFalse((root / 'ctm-assessment' / 'licenses' / 'coi-serviceworker-MIT.txt').exists())

    def test_a_notice_that_only_names_the_copyright_is_not_the_licence_text(self):
        root, sources, extensions, hashes = self.package(libs_extra=[('NOTICE', 'Copyright (c) 2021 Guido Zuidhof')])
        setup.ship_licence_notices(root, sources, extensions, hashes)
        self.assertTrue((root / 'ctm-assessment' / 'licenses' / 'coi-serviceworker-MIT.txt').is_file())

    def test_the_sdk_bundle_gets_no_copy_of_its_texts_the_pinned_ctm_libs_ships_them(self):
        # ctm-libs keeps the SDK bundle's licence texts in its LICENSES/; the builder no longer carries copies of them.
        sdk_texts = [('LICENSES/anthropic-sdk-' + name, 'text') for name in ('qs-BSD-3-Clause.txt', 'MIT.txt', 'partial-json-parser-MIT.txt', 'host-environment-MIT.txt')]
        root, sources, extensions, hashes = self.package(libs_extra=[SDK, ('LICENSES/coi-serviceworker-MIT.txt', MIT)] + sdk_texts)
        setup.ship_licence_notices(root, sources, extensions, hashes)
        self.assertEqual(sorted(p.name for p in (root / 'ctm-assessment' / 'licenses').iterdir()),
                         ['ctm-assessment-NOTICE.txt', 'ctm-assessment.txt', 'ctm-libs-NOTICE.txt', 'ctm-libs.txt'])
        root, sources, extensions, hashes = self.package(libs_extra=[SDK, ('LICENSES/coi-serviceworker-MIT.txt', MIT)])
        setup.ship_licence_notices(root, sources, extensions, hashes)
        self.assertEqual(sorted(p.name for p in (root / 'ctm-assessment' / 'licenses').iterdir()),
                         ['ctm-assessment-NOTICE.txt', 'ctm-assessment.txt', 'ctm-libs-NOTICE.txt', 'ctm-libs.txt'])
        self.assertEqual(['coi-serviceworker-MIT.txt'], [e[1] for e in setup.EXTRA_LICENCE_TEXTS])

    def test_only_licence_files_count_as_a_licence_text_not_a_script_or_a_readme_that_quotes_the_words(self):
        quoting = 'Copyright (c) 2021 Guido Zuidhof Permission is hereby granted'
        for relative in ('README.md', 'lua/quote.lua', 'notes/coi.txt', 'NOTICE', 'feedback/anthropic-sdk.js'):
            root, sources, extensions, hashes = self.package(libs_extra=[(relative, quoting)])
            setup.ship_licence_notices(root, sources, extensions, hashes)
            self.assertTrue((root / 'ctm-assessment' / 'licenses' / 'coi-serviceworker-MIT.txt').is_file(), relative)
        for relative in ('LICENSE', 'LICENSES/x.txt', 'ui/vendor/x.LICENSE', 'COPYING.txt'):
            root, sources, extensions, hashes = self.package(libs_extra=[(relative, quoting)])
            setup.ship_licence_notices(root, sources, extensions, hashes)
            self.assertFalse((root / 'ctm-assessment' / 'licenses' / 'coi-serviceworker-MIT.txt').exists(), relative)

    def test_a_notice_copy_in_the_licenses_folder_is_not_a_licence_text(self):
        # ctm-libs' NOTICE quotes the copyright line and the permission words; it is shipped as licenses/ctm-libs-NOTICE.txt, which is no licence text.
        root, sources, extensions, hashes = self.package()
        (sources['ctm-libs'] / 'NOTICE').write_text('Copyright (c) 2021 Guido Zuidhof Permission is hereby granted', encoding='utf-8')
        setup.ship_licence_notices(root, sources, extensions, hashes)
        licences = root / 'ctm-assessment' / 'licenses'
        self.assertTrue((licences / 'ctm-libs-NOTICE.txt').is_file())
        self.assertTrue((licences / 'coi-serviceworker-MIT.txt').is_file())
        self.assertEqual([], [t for t in setup.licence_texts(root) if 'Guido Zuidhof Permission' in t])

    def test_a_repository_without_a_licence_file_stops_the_build(self):
        root, sources, extensions, hashes = self.package()
        (sources['ctm-libs'] / 'LICENSE').unlink()
        with self.assertRaises(SystemExit):
            setup.ship_licence_notices(root, sources, extensions, hashes)


if __name__ == '__main__':
    unittest.main()
