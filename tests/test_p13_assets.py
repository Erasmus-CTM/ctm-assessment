import gzip
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ctm_assets as a
import p13_assets
from p13_assets import SOURCES, bind_application, verify_deployment


class Deployment(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.site = Path(self.temp.name)
        bundle = self.site / '_ctm-assets'
        bundle.mkdir()
        (bundle / 'manifest.json').write_bytes(a.json_bytes({'v':1, 'versions':{}, 'files':{}}))
        self.lock = {'v':1, 'versions':{}, 'files':a.inventory(bundle), 'application':[]}
        for repository, paths in SOURCES.items():
            for source in paths:
                name = Path(source).name
                data = ('/* ' + name + ' */').encode()
                file = self.site / 'site_libs' / name
                file.parent.mkdir(exist_ok=True)
                file.write_bytes(data)
                self.lock['application'].append({'deployed_name':name, 'sha256':a.digest(data)})

    def test_bundle_reports_missing_and_unexpected_files(self):
        bundle = self.site / '_ctm-assets'
        (bundle / 'manifest.json').rename(bundle / 'old.json')
        with self.assertRaisesRegex(a.AssetError, 'missing .*manifest[.]json.*unexpected .*old[.]json'):
            a.verify_bundle(bundle, self.lock)

    def test_locked_worker_cannot_use_two_version_folders(self):
        worker = self.site / 'site_libs/pyodide-worker-core.js'
        for version in ('1.0.0', '1.1.0'):
            folder = worker.parent / 'quarto-contrib' / ('ctm-worker-' + version)
            folder.mkdir(parents=True)
            (folder / worker.name).write_bytes(worker.read_bytes())
        with self.assertRaisesRegex(a.AssetError, 'More than one version folder.*ctm-worker'):
            verify_deployment(self.site, self.lock)

    def test_all_actual_copies_are_required_and_verified(self):
        verify_deployment(self.site, self.lock)
        worker = self.site / 'site_libs/pyodide-worker-core.js'
        worker.write_text('different executable code')
        with self.assertRaisesRegex(a.AssetError, 'differs from the locked source'):
            verify_deployment(self.site, self.lock)

    def test_gzip_cannot_replace_verified_javascript(self):
        worker = self.site / 'site_libs/pyodide-worker-core.js'
        compressed = worker.with_name(worker.name + '.gz')
        compressed.write_bytes(gzip.compress(worker.read_bytes()))
        verify_deployment(self.site, self.lock)
        compressed.write_bytes(gzip.compress(b'different executable code'))
        with self.assertRaisesRegex(a.AssetError, 'Compressed deployed worker differs'):
            verify_deployment(self.site, self.lock)

    def test_locked_duplicate_does_not_hide_missing_deployment(self):
        (self.site / 'site_libs/pyodide-worker-core.js').unlink()
        with self.assertRaisesRegex(a.AssetError, 'Missing deployed worker'):
            verify_deployment(self.site, self.lock)


class UnlistedScripts(Deployment):
    """Every script of the site outside _ctm-assets is on the reviewed list."""

    def add(self, relative, data=b'/* other */'):
        file = self.site / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        return file

    def test_an_unlisted_script_fails_with_its_path(self):
        self.add('site_libs/extra/helper.js')
        with self.assertRaisesRegex(a.AssetError, r'not on the reviewed list: site_libs/extra/helper\.js'):
            verify_deployment(self.site, self.lock)

    def test_every_unlisted_path_is_named_in_one_failure(self):
        for name in ('site_libs/b/two.mjs', 'nested/one.js', 'site_libs/c/engine.wasm', 'site_libs/d/three.cjs', 'site_libs/d/four.js.gz'):
            self.add(name)
        with self.assertRaises(a.AssetError) as failure:
            verify_deployment(self.site, self.lock)
        for name in ('site_libs/b/two.mjs', 'nested/one.js', 'site_libs/c/engine.wasm', 'site_libs/d/three.cjs', 'site_libs/d/four.js.gz'):
            self.assertIn(name, str(failure.exception))

    def test_listed_scripts_and_their_gzip_copies_are_accepted(self):
        script = self.add('site_libs/quarto-html/quarto.js')
        script.with_name('quarto.js.gz').write_bytes(gzip.compress(script.read_bytes()))
        with unittest.mock.patch.object(p13_assets, 'SITE_SCRIPTS', frozenset()), self.assertRaises(a.AssetError):
            verify_deployment(self.site, self.lock)
        with unittest.mock.patch.object(p13_assets, 'SITE_SCRIPTS', frozenset({'site_libs/quarto-html/quarto.js'})):
            verify_deployment(self.site, self.lock)
            script.with_name('quarto.js').unlink()
            with self.assertRaisesRegex(a.AssetError, r'quarto\.js\.gz'):
                verify_deployment(self.site, self.lock)

    def test_a_listed_name_elsewhere_and_scripts_inside_the_asset_bundle_are_not_a_loophole(self):
        with unittest.mock.patch.object(p13_assets, 'SITE_SCRIPTS', frozenset({'site_libs/quarto-html/quarto.js'})):
            self.add('other/quarto.js')
            with self.assertRaisesRegex(a.AssetError, r'other/quarto\.js'):
                verify_deployment(self.site, self.lock)

    def test_the_version_of_a_component_folder_does_not_matter_but_the_file_does(self):
        listed = frozenset({'site_libs/quarto-contrib/ctm-layout/ctm-layout.js'})
        with unittest.mock.patch.object(p13_assets, 'SITE_SCRIPTS', listed):
            self.add('site_libs/quarto-contrib/ctm-layout-0.10.0/ctm-layout.js')
            verify_deployment(self.site, self.lock)
            self.add('site_libs/quarto-contrib/ctm-layout-0.10.0/other.js')
            with self.assertRaisesRegex(a.AssetError, r'ctm-layout-0\.10\.0/other\.js'):
                verify_deployment(self.site, self.lock)

    def test_notebook_plot_client_is_listed_only_in_the_notebook_folder(self):
        self.add('site_libs/quarto-contrib/pyodide-interaktiv-1.10.0/qpyodide-webagg.js')
        verify_deployment(self.site, self.lock)
        self.add('other/qpyodide-webagg.js')
        with self.assertRaisesRegex(a.AssetError, r'other/qpyodide-webagg[.]js'):
            verify_deployment(self.site, self.lock)

    def test_the_reviewed_list_has_no_versions(self):
        for path in p13_assets.SITE_SCRIPTS:
            self.assertEqual(p13_assets.listed_form(path), path)

    def test_an_asset_folder_below_the_site_root_is_not_exempt(self):
        for name in ('site_libs/_ctm-assets/evil.js', 'exercises/_ctm-assets/evil.js'):
            self.add(name)
            with self.assertRaisesRegex(a.AssetError, name.replace('.', r'\.')):
                verify_deployment(self.site, self.lock)
            (self.site / name).unlink()

    def test_a_gzip_copy_must_unpack_to_its_script(self):
        listed = frozenset({'site_libs/quarto-html/quarto.js'})
        with unittest.mock.patch.object(p13_assets, 'SITE_SCRIPTS', listed):
            script = self.add('site_libs/quarto-html/quarto.js', b'/* a */')
            script.with_name('quarto.js.gz').write_bytes(gzip.compress(b'/* a */'))
            verify_deployment(self.site, self.lock)
            script.with_name('quarto.js.gz').write_bytes(gzip.compress(b'/* b */'))
            with self.assertRaisesRegex(a.AssetError, r'Compressed file differs.*quarto\.js\.gz'):
                verify_deployment(self.site, self.lock)

    def test_python_wheel_zip_and_shared_object_files_count_as_scripts(self):
        for name in ('lib/helper.py', 'lib/pkg.whl', 'lib/data.zip', 'lib/ext.so', 'lib/mod.pyc'):
            self.add(name)
            with self.assertRaisesRegex(a.AssetError, name.replace('.', r'\.')):
                verify_deployment(self.site, self.lock)
            (self.site / name).unlink()

    def test_only_a_plain_version_is_dropped_from_a_component_folder(self):
        listed = frozenset({'site_libs/quarto-contrib/ctm-layout/ctm-layout.js'})
        with unittest.mock.patch.object(p13_assets, 'SITE_SCRIPTS', listed):
            for good in ('1', '0.10.0', '0.13.0.dev0+7ccd67f3', '2.0rc1'):
                folder = self.site / ('site_libs/quarto-contrib/ctm-layout-' + good)
                self.add('site_libs/quarto-contrib/ctm-layout-' + good + '/ctm-layout.js')
                verify_deployment(self.site, self.lock)
                shutil.rmtree(folder)
            for bad in ('0evil', '1-attacker', 'x', '1.0+XYZ', '1.0+abc'):
                self.add('site_libs/quarto-contrib/ctm-layout-' + bad + '/ctm-layout.js')
                with self.assertRaises(a.AssetError, msg=bad):
                    verify_deployment(self.site, self.lock)
                shutil.rmtree(self.site / ('site_libs/quarto-contrib/ctm-layout-' + bad))

    def test_an_unversioned_folder_beside_a_versioned_one_is_refused(self):
        listed = frozenset({'site_libs/quarto-contrib/ctm-layout/ctm-layout.js'})
        with unittest.mock.patch.object(p13_assets, 'SITE_SCRIPTS', listed):
            self.add('site_libs/quarto-contrib/ctm-layout-0.10.0/ctm-layout.js')
            self.add('site_libs/quarto-contrib/ctm-layout/ctm-layout.js')
            with self.assertRaisesRegex(a.AssetError, r'More than one version folder.*ctm-layout'):
                verify_deployment(self.site, self.lock)

    def test_any_gzip_copy_must_unpack_to_the_file_it_sits_next_to(self):
        self.add('search.json', b'{"a": 1}')
        (self.site / 'search.json.gz').write_bytes(gzip.compress(b'{"a": 1}'))
        verify_deployment(self.site, self.lock)
        (self.site / 'search.json.gz').write_bytes(gzip.compress(b'{"a": 2}'))
        with self.assertRaisesRegex(a.AssetError, r'Compressed file differs.*search\.json\.gz'):
            verify_deployment(self.site, self.lock)

    def test_two_version_folders_of_one_component_are_refused(self):
        listed = frozenset({'site_libs/quarto-contrib/ctm-layout/ctm-layout.js'})
        with unittest.mock.patch.object(p13_assets, 'SITE_SCRIPTS', listed):
            self.add('site_libs/quarto-contrib/ctm-layout-0.10.0/ctm-layout.js')
            self.add('site_libs/quarto-contrib/ctm-layout-0.9.0/ctm-layout.js')
            with self.assertRaisesRegex(a.AssetError, r'More than one version folder.*ctm-layout'):
                verify_deployment(self.site, self.lock)

    def test_a_script_only_in_a_gzip_copy_of_a_locked_worker_name_is_refused(self):
        stray = self.site / 'extra/pyodide-worker-core.js.gz'
        stray.parent.mkdir()
        stray.write_bytes(gzip.compress(b'x'))
        with self.assertRaisesRegex(a.AssetError, r'extra/pyodide-worker-core\.js\.gz'):
            verify_deployment(self.site, self.lock)


class ApplicationProvenance(unittest.TestCase):
    def test_stale_composition_cannot_be_rebound_to_new_runtime_or_asset_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / '_extensions/ctm-libs'
            (library / 'runtime').mkdir(parents=True)
            table = library / 'assets.json'
            runtime = library / 'runtime/pyodide-runtime.js'
            table.write_text('{"v":1,"assets":{}}')
            runtime.write_text("var indexURL = 'https://cdn.jsdelivr.net/pyodide/v0.28.3/full/';")
            current = a.version_sources(library)
            lock = {'provenance': {k:current[k] for k in ('runtime_sha256','table_sha256')}}
            roots = {'ctm-libs':root, 'pyodide-interaktiv':root}
            refs = {name:'a'*40 for name in roots}
            for target in (runtime, table):
                with self.subTest(source=target.name):
                    before = target.read_bytes()
                    target.write_bytes(before + b'\n')
                    with self.assertRaisesRegex(a.AssetError, 'Compose the vendor lock against the current canonical runtime'):
                        bind_application(lock, roots, refs, root/'cache')
                    target.write_bytes(before)
            with self.assertRaisesRegex(a.AssetError, 'Compose the vendor lock against the current canonical runtime'):
                bind_application({}, roots, refs, root/'cache')


if __name__ == '__main__':
    unittest.main()
