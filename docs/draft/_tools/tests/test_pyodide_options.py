"""The `pyodide:` settings kept here for pyodide-interaktiv match the installed package, in both directions.

pyodide-interaktiv is not changed by this project, so its list is in _tools/options/pyodide-interaktiv.yml.
The Lua filter of the installed package (qpyodide.lua) reads `pyodide["key"]` and `ctm.settings.*("pyodide", ...)`.
"""
import copy
import sys
import unittest

from helpers import EXTENSIONS, PROJECT, TOOLS, need

sys.path.insert(0, str(TOOLS))
import options_drift as drift  # noqa: E402

LUA = ['_extensions/pyodide-interaktiv/qpyodide.lua']
RULES = [
    drift.Rule(LUA, 'settings', r"""\bpyodide\[["'](?P<key>[a-z][a-z0-9-]*)["']\]""", section='pyodide'),
]
# `<format>-autoexec` is a family of keys (html, pdf, docx); the code builds the name, so one entry stands for all of them.
FAMILY = ('settings', 'pyodide', '<format>-autoexec')
# Names the filter reads from `pyodide:` that no author writes: none today.
INTERNAL = set()


class PyodideOptions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        need(EXTENSIONS / 'pyodide-interaktiv' / 'qpyodide.lua', 'the installed package')

    def setUp(self):
        self.data = drift.load(TOOLS / 'options' / 'pyodide-interaktiv.yml')
        self.reads = drift.collect(PROJECT, RULES)
        # `local-storage` is read only when it is written; the literal `default = true` of that call is what an empty
        # `local-storage:` means. With no line at all nothing is saved, so the documented default is false.
        self.calls = [c for c in drift.settings_calls(PROJECT, LUA) if (c.section, c.key) != ('pyodide', 'local-storage')]
        self.reads += [drift.Read('settings', c.section, c.key, c.file, c.line) for c in self.calls if c.section == 'pyodide']
        # the family: the code builds `<format>-autoexec`, so one read stands for it
        text = (EXTENSIONS / 'pyodide-interaktiv' / 'qpyodide.lua').read_text(encoding='utf-8')
        if '-autoexec' in text:
            self.reads.append(drift.Read(*FAMILY, 'qpyodide.lua', 1))

    def test_the_list_matches_the_code(self):
        self.assertEqual(drift.compare(self.data, self.reads, self.calls, internal=INTERNAL), [])

    def test_the_extraction_finds_the_settings(self):
        found = {r.key for r in self.reads}
        for expected in ('lang', 'base-url', 'build-variant'):
            self.assertIn(expected, found)

    def test_a_setting_the_code_reads_but_the_list_lacks_is_reported(self):
        data = copy.deepcopy(self.data)
        data['options'] = [o for o in data['options'] if o['key'] != 'base-url']
        self.assertTrue(any('`base-url`' in p for p in drift.compare(data, self.reads, self.calls, internal=INTERNAL)))

    def test_a_listed_setting_that_no_code_reads_is_reported(self):
        data = copy.deepcopy(self.data)
        data['options'].append(dict(key='never-read', where='settings', section='pyodide', type='string', description='Nothing reads this.', example='never-read: x'))
        self.assertTrue(any('`never-read`' in p for p in drift.compare(data, self.reads, self.calls, internal=INTERNAL)))


if __name__ == '__main__':
    unittest.main()
