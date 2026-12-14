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
QS = (ROOT / 'integration/assets-licences/anthropic-sdk-qs-BSD-3-Clause.txt').read_text(encoding='utf-8')
SDK_MIT = (ROOT / 'integration/assets-licences/anthropic-sdk-MIT.txt').read_text(encoding='utf-8')
SDK = ('feedback/anthropic-sdk.js', '/* @anthropic-ai/sdk */')
PJP = (ROOT / 'integration/assets-licences/anthropic-sdk-partial-json-parser-MIT.txt').read_text(encoding='utf-8')
HOST = (ROOT / 'integration/assets-licences/anthropic-sdk-host-environment-MIT.txt').read_text(encoding='utf-8')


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

    def test_the_sdk_bundle_without_the_texts_of_qs_and_of_the_sdk_mit_licence_gets_them(self):
        root, sources, extensions, hashes = self.package(libs_extra=[SDK, ('LICENSES/coi-serviceworker-MIT.txt', MIT)])
        setup.ship_licence_notices(root, sources, extensions, hashes)
        licences = root / 'ctm-assessment' / 'licenses'
        qs = (licences / 'anthropic-sdk-qs-BSD-3-Clause.txt').read_text(encoding='utf-8')
        self.assertIn('Copyright (c) 2014, Nathan LaFreniere and other', qs)
        self.assertIn('Redistributions in binary form must reproduce', qs)
        self.assertIn('MIT License below still applies', (licences / 'anthropic-sdk-MIT.txt').read_text(encoding='utf-8'))
        for name in ('anthropic-sdk-qs-BSD-3-Clause.txt', 'anthropic-sdk-MIT.txt'):
            self.assertEqual(hashes['ctm-assessment']['licenses/' + name], hashlib.sha256((licences / name).read_bytes()).hexdigest())

    def test_a_ctm_libs_that_ships_those_texts_gets_no_copy_and_without_the_bundle_none_is_needed(self):
        root, sources, extensions, hashes = self.package(libs_extra=[SDK, ('LICENSES/coi-serviceworker-MIT.txt', MIT),
                                                                     ('LICENSES/anthropic-sdk-qs-BSD-3-Clause.txt', QS), ('LICENSES/anthropic-sdk-MIT.txt', SDK_MIT),
                                                                     ('LICENSES/anthropic-sdk-partial-json-parser-MIT.txt', PJP), ('LICENSES/anthropic-sdk-host-environment-MIT.txt', HOST)])
        setup.ship_licence_notices(root, sources, extensions, hashes)
        self.assertEqual(sorted(p.name for p in (root / 'ctm-assessment' / 'licenses').iterdir()),
                         ['ctm-assessment-NOTICE.txt', 'ctm-assessment.txt', 'ctm-libs-NOTICE.txt', 'ctm-libs.txt'])
        root, sources, extensions, hashes = self.package()
        setup.ship_licence_notices(root, sources, extensions, hashes)
        self.assertFalse((root / 'ctm-assessment' / 'licenses' / 'anthropic-sdk-qs-BSD-3-Clause.txt').exists())
        self.assertFalse((root / 'ctm-assessment' / 'licenses' / 'anthropic-sdk-MIT.txt').exists())

    def test_one_of_the_two_sdk_texts_present_does_not_stand_for_the_other(self):
        root, sources, extensions, hashes = self.package(libs_extra=[SDK, ('LICENSES/anthropic-sdk-qs-BSD-3-Clause.txt', QS)])
        setup.ship_licence_notices(root, sources, extensions, hashes)
        licences = root / 'ctm-assessment' / 'licenses'
        self.assertFalse((licences / 'anthropic-sdk-qs-BSD-3-Clause.txt').exists())
        self.assertTrue((licences / 'anthropic-sdk-MIT.txt').is_file())

    def test_the_vendored_partial_json_parser_and_host_environment_texts_are_added_when_missing(self):
        root, sources, extensions, hashes = self.package(libs_extra=[SDK])
        setup.ship_licence_notices(root, sources, extensions, hashes)
        licences = root / 'ctm-assessment' / 'licenses'
        self.assertIn('Copyright (c) 2017 indgov', (licences / 'anthropic-sdk-partial-json-parser-MIT.txt').read_text(encoding='utf-8'))
        self.assertIn('Copyright (c) 2015 James Messinger', (licences / 'anthropic-sdk-host-environment-MIT.txt').read_text(encoding='utf-8'))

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
