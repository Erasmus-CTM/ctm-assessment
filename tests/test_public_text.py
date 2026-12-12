"""Public text says only what this code does, and names where the browser's Maxima comes from.

Documentation, the CHANGELOG and the README are checked for two things the project's rules ask for:
no description of how the STACK reference implementation treats variable names (this repository
describes only its own rules), and a precise source for Maxima and ECL.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXTS = [ROOT / 'README.md', ROOT / 'CHANGELOG.md', *sorted((ROOT / 'docs').rglob('*.md'))]

# Built from pieces so that this file does not match itself.
FORBIDDEN = [
    ('a quotation of the reference implementation about teacher variables', re.compile(r'We for' + r'bid this', re.I)),
    ('a source citation of the reference implementation for variable names',
     re.compile(r'question\.p' + r'hp:430-441|cassecurity\.class\.p' + r'hp:373')),
    ('a statement that the reference implementation forbids a variable name',
     re.compile(r'STACK for' + r'bids exactly this', re.I)),
]


class PublicText(unittest.TestCase):
    def test_no_text_describes_how_the_reference_implementation_treats_variable_names(self):
        found = []
        for path in TEXTS:
            text = path.read_text(encoding='utf-8')
            for label, pattern in FORBIDDEN:
                for match in pattern.finditer(text):
                    found.append(f'{path.relative_to(ROOT)}: {label}: {match.group(0)!r}')
        self.assertEqual(found, [])

    def test_the_authoring_guide_names_the_source_of_maxima_and_ecl(self):
        text = (ROOT / 'docs/authoring.md').read_text(encoding='utf-8')
        for needed in ('gitlab.com/mgerbershagen/maxima', 'gitlab.com/mgerbershagen/ecl', 'Emscripten port',
                       '813903d33f5ccca09cbe3086dbfe5e228521da52', 'e4bdb2e5b1e444e1773032a53650773848f4d6cd',
                       'alloc_2.d', 'runtime/build/pins.json'):
            self.assertIn(needed, text)

    def test_no_text_calls_the_browsers_maxima_unchanged_or_upstream(self):
        found = []
        for path in TEXTS:
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                if re.search(r'\b(maxima|ecl)\b', line, re.I) and re.search(r'\b(runs unchanged|unchanged upstream|upstream (maxima|ecl)|official upstream)\b', line, re.I):
                    found.append(f'{path.relative_to(ROOT)}:{number}')
        self.assertEqual(found, [])


if __name__ == '__main__':
    unittest.main()
