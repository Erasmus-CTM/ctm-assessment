"""options.yml lists every option of choice-exercise that the code reads, and nothing else.

The `#|` lines of a question are read as `opts["name"]`, and by ctm-libs (feedback policy and context); the
`choice-exercise:` section is read with `ctm.settings.*`. Both are compared with
`_extensions/choice-exercise/options.yml` in both directions, with the allowed values and the defaults too.
"""
import copy
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'docs/draft/_tools'))
import options_drift as drift  # noqa: E402

EXTENSION = ROOT / '_extensions' / 'choice-exercise'
LUA = ['_extensions/choice-exercise/choice-exercise.lua']

RULES = [
    drift.Rule(LUA, 'cell', r"""\bopts\[["'](?P<key>[a-z][a-z-]*)["']\]"""),
    # ctm-libs reads the policy and the context of a question: ctm.feedback.selection(el, opts), ctm.feedback.context(el, opts)
    drift.Rule(LUA, 'cell', r"""\bfeedback\.selection\(el, opts\)""", key='feedback-policy'),
    drift.Rule(LUA, 'cell', r"""\bfeedback\.context\(el, opts\)""", key='context'),
]
# local x = oneOf(opts["key"], "key", {values}, ...)
ONE_OF = re.compile(r'oneOf\(opts\["(?P<read>[\w-]+)"\], "(?P<key>[\w-]+)", \{(?P<values>[^}]*)\}')
# defaults.x = ctm.settings.choice("choice-exercise", "key", {...}) or "default"
FALLBACK = re.compile(r'ctm\.settings\.choice\("choice-exercise", "(?P<key>[\w-]+)", \{[^}]*\}\) or "(?P<default>[\w-]+)"')
DECLARED = re.compile(r'ctm\.settings\.declare\(NAME, \{([^}]*)\}\)')


def strings(text):
    return re.findall(r'"([^"]*)"', text)


def source():
    return (ROOT / LUA[0]).read_text(encoding='utf-8')


def code():
    reads = drift.collect(ROOT, RULES)
    calls = drift.settings_calls(ROOT, LUA)
    return reads + [drift.Read('settings', call.section, call.key, call.file, call.line) for call in calls], calls


def choices(data, lua):
    """Differences in the allowed values of the `#|` options, and in the defaults and names of the settings."""
    cell = {o['key']: o for o in data['options'] if o['where'] == 'cell'}
    settings = {o['key']: o for o in data['options'] if o['where'] == 'settings'}
    problems = []
    for call in ONE_OF.finditer(lua):
        key, values = call['key'], strings(call['values'])
        if call['read'] != key:
            problems.append(f'`{call["read"]}` is reported as `{key}`')
        listed = ['true', 'false'] if cell[key]['type'] == 'boolean' else cell[key].get('values')
        if sorted(listed or []) != sorted(values):
            problems.append(f'`{key}` allows {values} in the code but options.yml lists {listed}')
    for call in FALLBACK.finditer(lua):
        if str(settings[call['key']].get('default')).lower() != call['default']:
            problems.append(f'`{call["key"]}` defaults to {call["default"]} in the code but options.yml says {settings[call["key"]].get("default")}')
    # ctm-libs stops the render for a key of the section that is not declared.
    declared = strings(DECLARED.search(lua)[1])
    if sorted(declared) != sorted(settings):
        problems.append(f'the code declares {declared} but options.yml lists {list(settings)}')
    return problems


class ChoiceOptions(unittest.TestCase):
    def setUp(self):
        self.data = drift.load(EXTENSION / 'options.yml')
        self.reads, self.calls = code()

    def test_the_file_matches_the_code_in_both_directions(self):
        self.assertEqual(self.data['component'], 'choice-exercise')
        self.assertEqual(drift.compare(self.data, self.reads, self.calls), [])
        self.assertEqual({o['section'] for o in self.data['options'] if o['where'] == 'settings'}, {'choice-exercise'})

    def test_values_defaults_and_declared_settings_match_the_code(self):
        self.assertEqual(choices(self.data, source()), [])

    def test_the_extraction_finds_the_options(self):
        found = {(read.where, read.key) for read in self.reads}
        for expected in (('cell', 'label'), ('cell', 'shuffle'), ('cell', 'save'), ('cell', 'feedback-policy'), ('cell', 'context'),
                         ('cell', 'context-text'), ('settings', 'feedback'), ('settings', 'partial-credit')):
            self.assertIn(expected, found)
        self.assertEqual([call['key'] for call in ONE_OF.finditer(source())], ['shuffle', 'partial-credit', 'reason', 'save'])
        self.assertEqual([call['key'] for call in FALLBACK.finditer(source())], ['shuffle', 'reason'])
        # A default that the code compares with ("auto" for feedback) or gives to the call is found as well.
        self.assertEqual({call.key: call.default for call in self.calls}, {'shuffle': None, 'partial-credit': False, 'reason': None, 'feedback': None})

    def test_every_example_sets_its_own_option_to_an_allowed_value(self):
        for option in self.data['options']:
            key, _, value = option['example'].partition(': ')
            self.assertEqual(key, option['key'])
            allowed = ['true', 'false'] if option['type'] == 'boolean' else option.get('values')
            if allowed:
                self.assertIn(value, allowed, option['example'])

    def test_the_same_option_has_the_same_values_on_a_question_and_in_the_settings(self):
        cell = {o['key']: o for o in self.data['options'] if o['where'] == 'cell'}
        shared = [o for o in self.data['options'] if o['where'] == 'settings' and o['key'] in cell]
        self.assertEqual([o['key'] for o in shared], ['shuffle', 'partial-credit', 'reason'])
        for option in shared:
            self.assertEqual((option['type'], option.get('values')), (cell[option['key']]['type'], cell[option['key']].get('values')), option['key'])

    def test_differences_are_reported(self):
        def changed(where, key, **fields):
            data = copy.deepcopy(self.data)
            for option in data['options']:
                if (option['where'], option['key']) == (where, key):
                    option.update(fields)
            return data
        without = copy.deepcopy(self.data)
        without['options'] = [o for o in without['options'] if (o['where'], o['key']) != ('cell', 'reason')]
        extra = copy.deepcopy(self.data)
        extra['options'].append(dict(key='points', where='cell', type='number', description='Nothing reads this.', example='points: 2'))
        for data, words in ((without, ('`reason`', 'does not declare')), (extra, ('`points`', 'no code reads')),
                            (changed('settings', 'partial-credit', default=True), ('`partial-credit`', 'defaults to')),
                            (changed('settings', 'shuffle', values=['true', 'false']), ('`shuffle`', 'allows'))):
            problems = drift.compare(data, self.reads, self.calls)
            self.assertTrue(any(all(word in p for word in words) for p in problems), problems)
        for data, words in ((changed('cell', 'shuffle', values=['true', 'false']), '`shuffle` allows'),
                            (changed('settings', 'reason', default='false'), '`reason` defaults to auto'),
                            (extra | {'options': [*self.data['options'], dict(key='points', where='settings', section='choice-exercise')]}, 'the code declares')):
            problems = choices(data, source())
            self.assertEqual(len(problems), 1, problems)
            self.assertIn(words, problems[0])


if __name__ == '__main__':
    unittest.main()
