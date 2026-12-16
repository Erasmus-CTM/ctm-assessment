"""tools/ci/assemble-pages.py: the one folder that the Pages deploy publishes (examples site, /docs/, shared Maxima runtime)."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'tools/ci/assemble-pages.py'
spec = importlib.util.spec_from_file_location('assemble_pages', SCRIPT)
assemble = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assemble)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


class Parts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.examples, self.docs, self.runtime, self.out = root / 'examples', root / 'docs', root / 'runtime', root / 'out'
        self.robots = root / 'robots.txt'
        write(self.robots, 'User-agent: *\nDisallow: /preview/\n')
        for name in assemble.REQUIRED_ROOT_FILES:
            write(self.examples / name, 'examples ' + name)
        write(self.runtime / 'runtime' / 'maxima.wasm', 'wasm')
        write(self.runtime / 'stack' / 'stack.mac', 'mac')
        listing = {'runtimeAssets': [{'path': 'maxima.wasm', 'sha256': hashlib.sha256(b'wasm').hexdigest()}],
                   'stackFiles': [{'path': 'stack.mac', 'sha256': hashlib.sha256(b'mac').hexdigest()}]}
        write(self.runtime / 'package.json', json.dumps(listing))
        self.name = assemble.runtime_name(self.runtime)
        write(self.docs / 'index.html', '<html>docs</html>')
        write(self.docs / 'stack' / 'index.html', '<script src="/ctm-assessment/runtime/%s/runtime/maxima.wasm"></script>' % self.name)

    def run_main(self):
        argv = ['--examples', str(self.examples), '--docs', str(self.docs), '--runtime', str(self.runtime), '--robots', str(self.robots), '--out', str(self.out)]
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = assemble.main(argv)
        return code, err.getvalue()

    def test_the_site_holds_the_examples_the_docs_the_runtime_and_robots_txt(self):
        code, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertEqual((self.out / 'index.html').read_text(encoding='utf-8'), 'examples index.html')
        for name in ('ctm-assessment.zip', 'ctm-assessment.tar.gz', 'resolved-repos.json'):
            self.assertTrue((self.out / name).is_file(), name)
        self.assertEqual((self.out / 'docs' / 'index.html').read_text(encoding='utf-8'), '<html>docs</html>')
        self.assertTrue((self.out / 'docs' / 'stack' / 'index.html').is_file())
        self.assertEqual((self.out / 'runtime' / self.name / 'runtime' / 'maxima.wasm').read_text(encoding='utf-8'), 'wasm')
        self.assertEqual((self.out / 'robots.txt').read_bytes(), self.robots.read_bytes())

    def test_the_runtime_folder_is_named_by_the_hash_of_its_package_json(self):
        digest = hashlib.sha256((self.runtime / 'package.json').read_bytes()).hexdigest()[:16]
        self.assertEqual(self.name, 'maxima-' + digest)

    def test_a_site_without_an_install_file_is_refused(self):
        for name in assemble.REQUIRED_ROOT_FILES:
            with self.subTest(name=name):
                (self.examples / name).rename(self.examples / (name + '.gone'))
                code, err = self.run_main()
                self.assertEqual(code, 1)
                self.assertIn(name, err)
                self.assertFalse(self.out.exists())
                (self.examples / (name + '.gone')).rename(self.examples / name)

    def test_documentation_without_a_front_page_is_refused(self):
        (self.docs / 'index.html').unlink()
        code, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn('lacks index.html', err)

    def test_a_page_that_names_another_runtime_is_refused(self):
        write(self.docs / 'python' / 'index.html', '<script src="/ctm-assessment/runtime/maxima-0123456789abcdef/runtime/maxima.wasm"></script>')
        code, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn('maxima-0123456789abcdef', err)

    def test_a_runtime_file_with_the_wrong_hash_is_refused(self):
        write(self.runtime / 'stack' / 'stack.mac', 'changed')
        code, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn('does not match the hash', err)

    def test_a_missing_runtime_file_is_refused(self):
        (self.runtime / 'runtime' / 'maxima.wasm').unlink()
        code, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn('is missing', err)

    def test_a_runtime_without_package_json_is_refused(self):
        (self.runtime / 'package.json').unlink()
        self.assertIn('no package.json', assemble.runtime_problem(self.runtime))

    def test_a_runtime_that_lists_no_file_is_refused(self):
        write(self.runtime / 'package.json', '{}')
        self.assertIn('lists no files', assemble.runtime_problem(self.runtime))

    def test_a_listed_path_outside_the_runtime_folder_is_refused(self):
        write(self.runtime / 'package.json', json.dumps({'runtimeAssets': [{'path': '../../robots.txt', 'sha256': hashlib.sha256(self.robots.read_bytes()).hexdigest()}]}))
        self.assertIn('is missing', assemble.runtime_problem(self.runtime))

    def test_an_examples_site_that_has_a_docs_or_runtime_folder_is_refused(self):
        for name in ('docs', 'runtime'):
            with self.subTest(name=name):
                write(self.examples / name / 'x.html', 'x')
                code, err = self.run_main()
                self.assertEqual(code, 1)
                self.assertIn(name + ' folder', err)
                (self.examples / name / 'x.html').unlink()
                (self.examples / name).rmdir()

    def test_a_folder_that_does_not_exist_is_refused(self):
        self.runtime = self.runtime / 'none'
        code, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn('does not exist', err)

    def test_a_used_output_folder_is_refused(self):
        write(self.out / 'old.html', 'old')
        with self.assertRaises(SystemExit):
            assemble.assemble(self.examples, self.docs, self.runtime, self.robots, self.out)


if __name__ == '__main__':
    unittest.main()
