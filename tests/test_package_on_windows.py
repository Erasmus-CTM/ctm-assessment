"""The package test that also runs on Windows (setup-feedback-integration.py --test-package, package-on-windows.yml).

Python on Windows opens a file with the Windows code page unless the script names an encoding, and that code page cannot
read every UTF-8 character of a course. The scripts that build, install and test the package name UTF-8 for every text
file they open; the small course the Windows job installs into has characters that the code page reads wrongly.

A path made relative with `relative_to` and turned into text with str() or an f-string has backslashes on Windows, so it
never equals or starts with a '/'-joined name. The scripts write such paths with `.as_posix()`."""
import ast
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / 'scripts/setup-feedback-integration.py'
SCRIPTS = ['scripts/setup-feedback-integration.py', 'scripts/test-package.py', 'scripts/install-project.py',
           '_extensions/ctm-assessment/migrate-project.py', 'tools/ci/review-dependencies.py']
COURSE = ROOT / 'integration/windows-course'


def unnamed_encodings(path):
    """(line, call) of every text-mode open, read_text or write_text in PATH that names no encoding."""
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if not isinstance(node, ast.Call):
            continue
        keywords = {keyword.arg for keyword in node.keywords}
        function = node.func
        if isinstance(function, ast.Attribute) and function.attr in ('read_text', 'write_text'):
            if 'encoding' not in keywords:
                found.append((node.lineno, ast.unparse(node)[:100]))
            continue
        if isinstance(function, ast.Name) and function.id == 'open':
            mode = node.args[1] if len(node.args) > 1 else None
        elif isinstance(function, ast.Attribute) and function.attr == 'open' and not (
                isinstance(function.value, ast.Name) and function.value.id in ('tarfile', 'zipfile', 'gzip', 'os')):
            mode = node.args[0] if node.args else None  # Path.open(mode)
        else:
            continue
        mode = next((keyword.value for keyword in node.keywords if keyword.arg == 'mode'), mode)
        text_mode = not (isinstance(mode, ast.Constant) and 'b' in str(mode.value))
        if text_mode and 'encoding' not in keywords:
            found.append((node.lineno, ast.unparse(node)[:100]))
    return found


def native_relative_paths(path):
    """(line, expression) of every `relative_to(...)` result in PATH that becomes text with str(), os.fspath() or an
    f-string instead of `.as_posix()` (on Windows that text has backslashes)."""
    tree = ast.parse(path.read_text(encoding='utf-8'))
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'relative_to'):
            continue
        parent = parents.get(node)
        as_text = isinstance(parent, ast.FormattedValue) or (
            isinstance(parent, ast.Call) and node in parent.args and ast.unparse(parent.func) in ('str', 'os.fspath'))
        if as_text:
            found.append((node.lineno, ast.unparse(parent)[:100]))
    return sorted(found)


def undecoded_quarto_output(path):
    """(line, call) of every `quarto render` in PATH whose output the script reads (captured, or check_output) without
    naming an encoding."""
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('run', 'check_output', 'Popen')
                and node.args and isinstance(node.args[0], (ast.List, ast.Tuple))):
            continue
        command = [item.value for item in node.args[0].elts[:2] if isinstance(item, ast.Constant)]
        keywords = {keyword.arg for keyword in node.keywords}
        captured = node.func.attr == 'check_output' or bool({'capture_output', 'stdout', 'stderr'} & keywords)
        if command == ['quarto', 'render'] and captured and 'encoding' not in keywords:
            found.append((node.lineno, ast.unparse(node)[:100]))
    return found


class PackageOnWindows(unittest.TestCase):
    def test_the_scripts_name_utf8_for_every_text_file_they_open(self):
        for name in SCRIPTS:
            with self.subTest(script=name):
                self.assertEqual(unnamed_encodings(ROOT / name), [], name + ' opens a text file without naming its encoding')

    def test_the_scripts_write_relative_paths_with_forward_slashes(self):
        for name in SCRIPTS:
            with self.subTest(script=name):
                self.assertEqual(native_relative_paths(ROOT / name), [], name + ' turns a relative path into text with the system separator')

    def test_the_check_finds_a_relative_path_written_with_the_system_separator(self):
        with tempfile.TemporaryDirectory() as temp:
            sample = Path(temp) / 'sample.py'
            sample.write_text("import os\nfrom pathlib import Path\nroot, p = Path('a'), Path('a/b/c')\nstr(p.relative_to(root))\n"
                              "f'{p.relative_to(root)}'\nos.fspath(p.relative_to(root))\np.relative_to(root).as_posix()\n"
                              "p.relative_to(root).parts\nroot / p.relative_to(root)\nstr(p.relative_to(root).as_posix())\n", encoding='utf-8')
            self.assertEqual([line for line, _ in native_relative_paths(sample)], [4, 5, 6])

    def test_the_check_finds_a_read_without_an_encoding(self):
        with tempfile.TemporaryDirectory() as temp:
            sample = Path(temp) / 'sample.py'
            sample.write_text("from pathlib import Path\nPath('a').read_text()\nopen('b')\nopen('c', 'rb')\nPath('d').open('w')\n"
                              "Path('e').read_text(encoding='utf-8')\nPath('f').open('rb')\n", encoding='utf-8')
            self.assertEqual([line for line, _ in unnamed_encodings(sample)], [2, 3, 5])

    def test_test_package_cannot_be_combined_with_the_site_options(self):
        # The options are checked before anything is fetched or built.
        for other in ('--package-only', '--test', '--browser'):
            with self.subTest(other=other):
                result = subprocess.run([sys.executable, str(BUILDER), '--test-package', other, '--workspace', str(ROOT / 'no-such-workspace')],
                                        capture_output=True, encoding='utf-8', errors='replace', timeout=60)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('--test-package builds and tests the package without the example site', result.stderr)
        self.assertFalse((ROOT / 'no-such-workspace').exists())

    def test_the_scripts_read_quarto_render_output_as_utf8(self):
        # Quarto writes UTF-8; read with the Windows code page, a course title such as "Øving" breaks the package test.
        for name in SCRIPTS:
            with self.subTest(script=name):
                self.assertEqual(undecoded_quarto_output(ROOT / name), [], name + ' reads the output of quarto render without naming UTF-8')

    def test_the_check_finds_quarto_render_output_read_with_the_system_encoding(self):
        with tempfile.TemporaryDirectory() as temp:
            sample = Path(temp) / 'sample.py'
            sample.write_text("import subprocess\nsubprocess.run(['quarto', 'render'], capture_output=True, text=True)\n"
                              "subprocess.check_output(['quarto', 'render', 'a.qmd'])\nsubprocess.run(['quarto', 'render'])\n"
                              "subprocess.run(['quarto', 'render'], capture_output=True, encoding='utf-8')\n"
                              "subprocess.run(['quarto', '--version'], capture_output=True, text=True)\n", encoding='utf-8')
            self.assertEqual([line for line, _ in undecoded_quarto_output(sample)], [2, 3])

    def test_the_windows_course_has_text_that_the_windows_code_page_reads_wrongly(self):
        for name in ('_quarto.yml', 'index.qmd'):
            with self.subTest(file=name):
                data = (COURSE / name).read_bytes()
                data.decode('utf-8')
                with self.assertRaises(UnicodeDecodeError):
                    data.decode('cp1252')
        index = (COURSE / 'index.qmd').read_text(encoding='utf-8')
        for cell in ('.math-exercise', '.py-exercise', '.choice-exercise', 'pyodide-python', '.jsxgraph', '.ai-feedback'):
            self.assertIn('{' + cell, index, cell)
        self.assertTrue((COURSE / 'pages/uke1.qmd').is_file(), 'a page in a subfolder')
        self.assertEqual(re.findall(r'(?m)^filters:\n  - (\S+)$', (COURSE / '_quarto.yml').read_text(encoding='utf-8')), ['ctm-assessment'])


if __name__ == '__main__':
    unittest.main()
