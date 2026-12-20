"""Public text says only what this code does, and names where the browser's Maxima comes from.

Documentation, the CHANGELOG and the README are checked for two things the project's rules ask for:
text that was removed does not come back, and the source of Maxima and ECL is precise.

The removed text is not kept here. REMOVED_SHINGLES holds the SHA-256 of every run of SHINGLE
consecutive words (lower case, letters and digits only) of the removed passages, so a copy of
them in any file, however it is wrapped or marked up, is found without this file repeating them.
"""
import hashlib
import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {'_extensions', '.private-extensions', '_site', '.quarto', '_freeze', '_ctm-stack-native', 'node_modules'}


def draft_pages():
    """The draft documentation's pages and generated tables, as written (not the installed package)."""
    base = ROOT / 'docs' / 'draft'
    if not base.is_dir():
        return []
    return sorted(p for p in base.rglob('*') if p.suffix in ('.qmd', '.md') and not SKIP_DIRS & set(p.relative_to(base).parts))


TEXTS = [ROOT / 'README.md', ROOT / 'CHANGELOG.md', *sorted(p for p in (ROOT / 'docs').rglob('*.md') if not SKIP_DIRS & set(p.relative_to(ROOT / 'docs').parts)), *draft_pages()]
TEXTS = list(dict.fromkeys(TEXTS))

SHINGLE = 6
REMOVED_SHINGLES = frozenset((
    '04ee031736062c160d53eaa2b707118eb66a8f7603468cb2fa09aeef7e906a94',
    '068f67ae18353f2eaec1da0c7361d8af262ea2ea4be53d1bf262d7eaf4e17e90',
    '08b7aa74afded7d21d417e623f41da84a91cba82eb16325016b61030c24e7595',
    '131c3be052228182a989e1b2fc0bc79e41c36c9456348ed60713f37d878dc463',
    '1327aa56eaa1978324582fbc6c42714721e4118eed968e5d14a6baa485137f38',
    '136a6eb7f5368fa4a2ae6d52d2144edbd3b852f1c9dcb7256b7ee776c40a4509',
    '23015dd10f30990480af9f13c1f7c29ef2afb7ef0566fd4c8b8cb0fd540ec3d2',
    '2d55654974491398d48db7944fcc0bebceecd772c9f7321f1e30490b6d4038ad',
    '36e068ced5dfc76fe21412e97be8e2e4b1810b7ac36e1960bc2a55c530ddb3bf',
    '4016c88e230795e302fe5a1be4b39b6a353b29952fc41aef3ad2954b8cd0e45c',
    '50d82bccf02b302412abdc10bd35bf64fa0b2bff51ad4fda39cfd46781f76c95',
    '53d732284a2bf78fb5178b57a32dbe4daa7add0409e637c2201fc1cc1cce3475',
    '565ce59794566f14153bdb014dc2fab0475057cd8edeff70a51f02c7a0996b32',
    '5b019f476e3508975188b1f12fea02600c698615128f0c011cfc377ce663ea1f',
    '670a698d9f463cdb53da948da8effcd868da029c114396272c3c94bf30358fd0',
    '6a147336bf9ad8e00f3de98e3ad9ed702e35a224ee9f5465f172b0180c9ccdbf',
    '7363c2379c5f7cf5715c2db5387bfe8b07c3f7f41573b10c7f7ee4829d5ee062',
    '8404593f52cfa4bf16ea160157b64275c544685f644c1fe18d39a73c0e38c8b5',
    '8521cead2cdd55f1773e862965370764ae2b243f67e7caa18f2fe54ae5040dcf',
    '9404f0205f340a2065e3e58f7e75ce8ca61960a411870b2df18ec7ec76bce650',
    '97e2a6d74c405549372584a9d5320f959325fa04d80af30c7cea2d631897030d',
    'a0d9d292e668dea0c09f95a8ee902bd813ec114d7d80bdd44287769e62b52633',
    'b84585d4876a8b4203fbeca315d636856f20ff443ab69b175a386dc8603ea8ae',
    'c5e91ca03014c25e08cf9d00951a682cf3a33df8ee8e98e6faa3567cd9a495fc',
    'd435dbe109ee649cf54afa5817087bb6138c91dd1d7f82c95871a719e6ff1461',
    'e17ca756257c4541f65916ee946c1488d89115e38b5b3441a43343553b217e49',
    'f6c841631ff3a3ba01049c5ac21354adb21fafc7a98e60c6beb04859a2b3a824',
))


def shingles(text):
    words = re.findall(r'[a-z0-9]+', text.lower())
    for start in range(len(words) - SHINGLE + 1):
        yield start, hashlib.sha256(' '.join(words[start:start + SHINGLE]).encode()).hexdigest()


class PublicText(unittest.TestCase):
    def test_text_removed_earlier_does_not_come_back(self):
        found = []
        for path in TEXTS:
            for start, digest in shingles(path.read_text(encoding='utf-8')):
                if digest in REMOVED_SHINGLES:
                    found.append(f'{path.relative_to(ROOT)}: removed text, word {start}')
        self.assertEqual(found, [])

    def test_the_detector_finds_a_run_of_removed_words(self):
        # A passage built from the first hashed run is not stored; check the mechanism on a known digest.
        words = 'one two three four five six seven'
        digests = {digest for _, digest in shingles(words)}
        self.assertEqual(len(digests), 2)
        self.assertEqual(digests, {hashlib.sha256(b'one two three four five six').hexdigest(),
                                   hashlib.sha256(b'two three four five six seven').hexdigest()})
        self.assertEqual(list(shingles('too few words')), [])

    def test_the_authoring_guide_names_the_source_of_maxima_and_ecl(self):
        text = (ROOT / 'docs/authoring.md').read_text(encoding='utf-8')
        for needed in ('gitlab.com/mgerbershagen/maxima', 'gitlab.com/mgerbershagen/ecl', 'Emscripten port',
                       'alloc_2.d', 'runtime/build/pins.json'):
            self.assertIn(needed, text)

    def test_the_authoring_guide_names_the_runtime_that_the_pinned_ctm_stack_ships(self):
        # The release record is not in this repository. tests/fixtures/ctm-stack-runtime.json holds what ctm-stack's native/release.json and the
        # stack-wasm-maxima release record name at the pinned ctm-stack commit; the first check makes a re-pin of ctm-stack update it.
        fixture = json.loads((ROOT / 'tests/fixtures/ctm-stack-runtime.json').read_text(encoding='utf-8'))
        pins = json.loads((ROOT / 'integration/feedback/repos.json').read_text(encoding='utf-8'))
        self.assertEqual(fixture['ctm-stack-commit'], pins['repositories']['ctm-stack']['commit'],
                         'ctm-stack was re-pinned: update tests/fixtures/ctm-stack-runtime.json from its native/release.json and release record, then docs/authoring.md')
        text = (ROOT / 'docs/authoring.md').read_text(encoding='utf-8')
        section = text[text.index("### Where the browser's Maxima comes from"):]
        section = section[:section.index('\n## ')]
        self.assertIn('`%s`' % fixture['tag'], section)
        for needed in (fixture['maxima']['commit'], fixture['maxima']['version'], fixture['ecl']['commit'], fixture['ecl']['version'],
                       'Emscripten ' + fixture['emscripten'], fixture['record']):
            self.assertIn(needed, section)
        # no other runtime tag, and no version of an earlier runtime, describes the current one
        self.assertEqual(set(re.findall(r'runtime-v\d+', section)), {fixture['tag']})
        for old in ('813903d33', '5.49', 'e4bdb2e5b', '26.3.27'):
            self.assertNotIn(old, section)
        for path in (ROOT / 'scripts/setup-feedback-integration.py',):
            self.assertNotIn('runtime-v3', path.read_text(encoding='utf-8'))

    def test_no_text_calls_the_browsers_maxima_unchanged_or_upstream(self):
        found = []
        for path in TEXTS:
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                if re.search(r'\b(maxima|ecl)\b', line, re.I) and re.search(r'\b(runs unchanged|unchanged upstream|upstream (maxima|ecl)|official upstream)\b', line, re.I):
                    found.append(f'{path.relative_to(ROOT)}:{number}')
        self.assertEqual(found, [])


# Public text says what the code does. It does not point to an outside review of the project, to a numbered point of one, or to a
# private repository. A line breaches the rule when it
#   * puts a point identifier (a letter and one or two digits, such as X12) right next to a word for a finding, an audit or "the review"
#     ("finding X1", "per X1", "X1 is a finding", "X1 from the review", "after the review, X1"), or
#   * has a phrase that points to an outside check ("the check found", "<month> check", "an outside check") or to a review by a code,
#     a step or a date ("review X1", "X1 review", "step-2 review", "round-3 review", "review findings", "design record"), or
#   * names a private repository (checked in every tracked text file).
# Everyday uses do not match: a request check, a script of that kind, "may" as a verb, a code review, "review the change", an H1
# heading, a cell such as A12, a paper size such as A4, a norm such as L2, licence names and encodings such as BSD-3 and UTF-8.
EXEMPT_AUDIT = r'(?! (?:script|function|restart|acknowledg|log|trail|entry|record|event|mode|flag|field))'
DASH_CODE = r'(?!(?:BSD|UTF|CC|ISO|SHA|MD|GPL|LGPL|AGPL|MPL|EPL|MIT|GB|ES|RFC|SI|CRC|AES|IEEE|PEP|TLS|SSL)-)[A-Z]{2,4}-\d{1,2}'
CODE = r'(?<![-\w])(?:(?!A\d\b)[A-Z]\d{1,2}[a-z]?|' + DASH_CODE + r')'
POINT_OF_REVIEW = re.compile(
    r'\b(?:findings?|audits?' + EXEMPT_AUDIT + r'|per) ' + CODE + r'\b'
    r'|\b' + CODE + r',? (?:is |was |are |were )?(?:a |the )?findings?\b'
    r'|\b' + CODE + r'\b(?: \w+){0,3} (?:from|of|in|after|per|by) the review\b'
    r'|\b(?:from|of|in|after|per|by) the review,? ' + CODE + r'\b')
MONTH = r'(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)'
# A bare "May" before the word is a verb, so it is not a month here; "May 2030 <word>" and "3 May <word>" are.
BARE_MONTH = r'(?:January|February|March|April|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)'
CITES_REVIEW = re.compile(
    r"(?i:\baudit(?:'s| found| of| finding| report| repository| text)\b|\b(?:private|independent|outside|security) audit\b)"
    r"|\b" + BARE_MONTH + r"\b(?: \d{1,4})? [Aa]udit\b|\b" + MONTH + r" \d{1,4} [Aa]udit\b"
    r"|\b\d{1,2} " + MONTH + r"\w* [Aa]udit\b"
    r"|(?i:\b(?:an|the|this|that) audit\b(?! (?:script|function|restart|acknowledg|log|trail|entry|record|event|mode|flag|field)))"
    # an audit labelled by an ISO date or a part number ("Audit 2030-01-02, part 2: ...", "part 2 of the audit")
    r"|(?i:\baudit,? (?:of |on )?\d{4}-\d{2}-\d{2}\b|\b\d{4}-\d{2}-\d{2},? audit\b|\baudit,? part \d+\b|\bpart \d+ of the audit\b)")
# A review named by a code or a date. Case matters here: the codes are capital letters.
REVIEW_CODE = re.compile(
    r"\breviews? (?:of )?[A-Z]\d+[a-z]?\b"
    r"|\b(?!A\d\b)[A-Z]\d+[a-z]? review\b"
    r"|\b(?!A\d{1,2}\b)[A-Z]\d+[a-z]? [SM]\d+\b"
    r"|\b[SMN]\d+ of the \d{1,2} " + MONTH + r"\w* review\b"
    r"|\b(?:step|round)[- ]?\d+ review\b"
    r"|\b(?:review findings|binding review|design record|design §\d|independent model review)\b")
PRIVATE_REPOSITORY = re.compile(r'ctm-\w*audits?(?![-\w])|private (?:audit )?repositor', re.I)
TEXT_SUFFIXES = {'.md', '.qmd', '.py', '.js', '.mjs', '.cjs', '.lua', '.yml', '.yaml', '.json', '.txt', '.html', '.css', '.sh', '.toml', ''}


def breach(line):
    """Why this line cites a review in public text, or None."""
    if CITES_REVIEW.search(line):
        return 'cites a review: ' + CITES_REVIEW.search(line).group(0)
    if REVIEW_CODE.search(line):
        return 'cites a review: ' + REVIEW_CODE.search(line).group(0)
    if PRIVATE_REPOSITORY.search(line):
        return 'names a private repository: ' + PRIVATE_REPOSITORY.search(line).group(0)
    if POINT_OF_REVIEW.search(line):
        return 'names a point of a review: ' + POINT_OF_REVIEW.search(line).group(0)
    return None


# Finding codes in parentheses, "(F98)" or "(P98, P99)", and in the CHANGELOG's coming release any code of a review in
# parentheses ("(QQ-1)", "(Q8, Z24)"). "(P13)" alone is the name of the offline exam site here ("the exam site (P13)"), not a
# code. The CHANGELOG sections of released versions are history and are not checked; in README, CHANGELOG and the documentation
# "audit" is used only for the offline checker's request audit (its function, prefix and binding).
FINDING_CODES = re.compile(r'\((?!P13\))[FNP]\d{2}(?:(?:, ?|/| and )[FNP]\d{2})*\)')
LISTED_CODE = r'(?:' + CODE + r'|(?<![-\w])[A-Z]-\d{1,2})'
REVIEW_CODES = re.compile(r'\((?!P13\))' + LISTED_CODE + r'(?:(?:, ?|/| and )' + LISTED_CODE + r')*\)')
PROSE_AUDIT = re.compile(r'(?i:\baudits?\b)(?! (?:script|function|prefix|binding|restart|acknowledg|log|trail|entry|record|event|mode|flag|field))')


def current_lines(path):
    """(number, line) of the text that describes the code now: the CHANGELOG up to its first released version."""
    for number, line in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
        if path.name == 'CHANGELOG.md' and path.parent == ROOT and re.match(r'## \d', line):
            return
        yield number, line


def tracked_text_files():
    try:
        names = subprocess.run(['git', 'ls-files'], cwd=ROOT, check=True, capture_output=True, text=True).stdout.split('\n')
    except (OSError, subprocess.CalledProcessError):
        names = [str(p.relative_to(ROOT)) for p in ROOT.rglob('*') if p.is_file() and not SKIP_DIRS & set(p.relative_to(ROOT).parts)]
    for name in names:
        path = ROOT / name
        if name and path.is_file() and path.suffix in TEXT_SUFFIXES and path.name != 'package-lock.json':
            yield path


class NoReviewCitations(unittest.TestCase):
    def test_the_rule_finds_citations_and_leaves_technical_uses_alone(self):
        for cited in ('an audit finding F99 about a thing', 'the audit of 1 Jan found it', 'Z-77 of the 2 Feb audit', 'GOV-9 is a finding',
                      'the private audit repository', "the audit's answers", 'UX-9 finding', 'The March 2030 audit says', 'the audit report',
                      'an independent audit', 'found by the audit text', 'in the 3 Mar audit',
                      'as in review X1 Y2', 'the reviews Q9 and Q9b', 'the review of Q3', 'a Q1 review note', 'see Q2 S4', 'Q2b M7',
                      'M9 of the 4 Apr review', 'the step-7 review', 'a round-4 review', 'the review findings', 'the design record says',
                      'an independent model review', 'per finding H1', 'fixes M2 from the review', 'after the review, H1 and M2 are fixed',
                      'an audit', 'the audit asked for this', 'see the ctm-xaudits repo', 'in the private repository',
                      '# Audit 2030-01-02 part 2: Q14 escapes the label', '(audit part 2, Q13)', 'the 2030-01-02 audit',
                      'part 3 of the audit', 'Audit 2030-01-02, part 4'):
            with self.subTest(cited=cited):
                self.assertIsNotNone(breach(cited), cited)
        for fine in ('request audit acknowledgement timeout', 'window.__storeAudit = {depth: 0}', 'an audited context route', 'the audit script runs first',
                     'Try finding a missing length', 'Leave out finding numbers, step numbers and commit hashes', 'the order fix B6 is in the table',
                     'a note on P01 in the product table', 'proxy.restart("audit restart")', 'the audit function is inserted', 'F12 is a function key',
                     'a teacher may audit the answers', 'code review is needed', 'review the change before merging', 'reviewed by two people',
                     'H1 is the heading level', 'a new M2 lens',
                     'Finding the inverse of A2 takes three steps.', 'Use an H1 heading. Finding the right level matters.',
                     'Cell A12 holds the total; finding it is easy.', 'L2 norm of the error; finding the minimum',
                     'In the review page, approve variant V2', 'The audit log uses UTF-8.', 'An A4 review sheet', 'set column A1 M2 width',
                     'licensed BSD-3 and CC-BY-4, a finding aid', 'the audit script reads UTF-8', 'the audit log is written', 'type: ctm-xaudit-ack', 'an A4 sheet', 'step 2 of the recipe', 'a round 3 of the game', 'the review button on the page'):
            with self.subTest(fine=fine):
                self.assertIsNone(breach(fine), fine)

    def test_no_tracked_text_cites_a_review_or_a_finding(self):
        this = Path(__file__).resolve()
        found = []
        for path in tracked_text_files():
            if path.resolve() == this:
                continue
            for number, line in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
                why = breach(line)
                if why:
                    found.append(f'{path.relative_to(ROOT)}:{number}: {why}')
        self.assertEqual(found, [])

    def test_the_code_rules_find_finding_codes_and_leave_other_parentheses_alone(self):
        for cited in ('streams with an explicit end (P98, P99);', 'escapes the label (F98).', '(N97)', '(F96/F95)'):
            with self.subTest(cited=cited):
                self.assertRegex(cited, FINDING_CODES)
        for cited in ('(QQ-1)', '(Q8, Z24)', '(Z-07/Q3)', '(Q4)', '(ZZ-9)', '(Z-8)'):
            with self.subTest(cited=cited):
                self.assertRegex(cited, REVIEW_CODES)
        for fine in ('(F1 key)', '(P13 lock)', 'section F98 of the form', '(A4 paper)', '(UTF-8)', '(BSD-3)', '(H1 heading)', '(page 12)',
                     'the exam site (P13)'):
            with self.subTest(fine=fine):
                self.assertNotRegex(fine, FINDING_CODES)
                self.assertNotRegex(fine, REVIEW_CODES)
        for cited in ('the audit asked for it', 'see Audit 2', 'audits of the code'):
            with self.subTest(cited=cited):
                self.assertRegex(cited, PROSE_AUDIT)
        for fine in ('The same audit function is inserted', 'no early audit prefix', 'an audited context route', 'unaudited documents'):
            with self.subTest(fine=fine):
                self.assertNotRegex(fine, PROSE_AUDIT)

    def test_no_current_text_cites_finding_codes(self):
        this = Path(__file__).resolve()
        found = []
        for path in tracked_text_files():
            if path.resolve() == this:
                continue
            for number, line in current_lines(path):
                for match in FINDING_CODES.finditer(line):
                    found.append(f'{path.relative_to(ROOT)}:{number}: {match.group(0)}')
        for number, line in current_lines(ROOT / 'CHANGELOG.md'):
            for match in REVIEW_CODES.finditer(line):
                found.append(f'CHANGELOG.md:{number}: {match.group(0)}')
        self.assertEqual(found, [])

    def test_public_prose_does_not_mention_an_audit(self):
        found = []
        for path in TEXTS:
            for number, line in current_lines(path):
                if PROSE_AUDIT.search(line):
                    found.append(f'{path.relative_to(ROOT)}:{number}: {line.strip()}')
        self.assertEqual(found, [])

    def test_no_tracked_text_names_a_private_repository(self):
        found = []
        this = Path(__file__).resolve()
        for path in tracked_text_files():
            if path.resolve() == this:
                continue
            for number, line in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
                if PRIVATE_REPOSITORY.search(line):
                    found.append(f'{path.relative_to(ROOT)}:{number}')
        self.assertEqual(found, [])


# A guide describes the package as it is now. A dated approval or decision is a work log, which belongs in the CHANGELOG or the git
# history, not in a guide: "Approved by AC on 16 October 2026", "AC approved this on 16 October 2026", "Approved by AC,
# 16 October 2026", a heading such as "Decisions (AC, 23 Oct 2026)" and a dated "(25 Oct 2026; binding)". The dated project
# records that docs/README.md lists under "Project records" keep their dates: that index introduces them as decisions at the time
# they were written.
DATE = r'(?:\d{1,2}(?:st|nd|rd|th)? ' + MONTH + r'\b|' + MONTH + r' \d{1,2}\b|\d{4}-\d{2}-\d{2}\b)'
APPROVAL_LOG = re.compile(
    r'(?i:\bapproved\b)[^.]{0,80}?\b' + DATE
    # who decided, then when: "(AC, 23 Oct 2026)", "(the owner, 25 Oct; binding)"
    + r'|\((?:[A-Z]{2,3}|(?i:the owner|the maintainers?)),\s+' + DATE + r'[^)]*\)'
    # a dated binding decision: "(25 Oct 2026; binding)"
    + r'|\([^)]*' + DATE + r'[^)]*(?i:\bbinding\b)[^)]*\)|\([^)]*(?i:\bbinding\b)[^)]*' + DATE + r'[^)]*\)')


def project_records():
    """The files that docs/README.md lists under its heading "Project records"."""
    index = (ROOT / 'docs' / 'README.md').read_text(encoding='utf-8')
    section = re.search(r'(?m)^## Project records\n(.*?)(?=^## |\Z)', index, re.S)
    return {(ROOT / 'docs' / link).resolve() for link in re.findall(r'\]\(([^)#\s]+\.md)\)', section.group(1))} if section else set()


class CurrentDocumentation(unittest.TestCase):
    def test_the_approval_log_rule_finds_dated_approvals_only(self):
        for logged in ('Approved by AC on 16 October 2026, with the clarification', 'approved by the owner on 2026-10-16',
                       'Approved by two reviewers in the 3 Nov meeting', 'approved by AC on October 16, 2026',
                       'AC approved this on 16 October 2026', 'Approved by AC, 16 October 2026',
                       '### 12.11 Approved YAML contract corrections (AC, 25 Oct; binding)', '## 1. Decisions (AC, 23 Oct 2026)',
                       "## 11. AC's answers (25 Oct 2026; binding)", 'the rule (binding since 2 Nov)', '(the owner, 3 March 2026)'):
            with self.subTest(logged=logged):
                self.assertIsNotNone(APPROVAL_LOG.search(logged), logged)
        for fine in ('Approval by a person stays the default.', 'Variants approved by a teacher are published.',
                     'approved by a person. On 16 October the page changed', 'the approved lock of 3,230 files',
                     'Quarto 1.8.27 (released 3 November 2025)', '(UTF-8, 12 lines)', 'a binding (keyboard shortcut) for 3 keys',
                     'An approved variant keeps its seed.'):
            with self.subTest(fine=fine):
                self.assertIsNone(APPROVAL_LOG.search(fine), fine)

    def test_the_project_records_are_read_from_the_documentation_index(self):
        records = project_records()
        self.assertIn((ROOT / 'docs' / 'similar-problems.md').resolve(), records)
        for guide in ('exam-site-zip.md', 'reference.md', 'authoring.md'):
            self.assertNotIn((ROOT / 'docs' / guide).resolve(), records, guide)

    def test_no_guide_keeps_a_dated_approval_log(self):
        found = []
        records = project_records()
        for path in TEXTS:
            if path.relative_to(ROOT).parts[0] != 'docs' or path.resolve() in records:
                continue
            for match in APPROVAL_LOG.finditer(re.sub(r'\s+', ' ', path.read_text(encoding='utf-8'))):
                found.append(f'{path.relative_to(ROOT)}: {match.group(0)}')
        self.assertEqual(found, [])

    def test_the_exam_zip_guide_names_the_lock_of_the_receipt(self):
        receipt = json.loads((ROOT / 'integration/p13-complete-assets.json').read_text(encoding='utf-8'))
        text = (ROOT / 'docs/exam-site-zip.md').read_text(encoding='utf-8')
        self.assertEqual(set(re.findall(r'\b[0-9a-f]{64}\b', text)), {receipt['sha256']},
                         're-pinned lock: write the SHA-256 of integration/p13-complete-assets.json into docs/exam-site-zip.md')
        self.assertIn(f'{receipt["files"]:,} files', re.sub(r'\s+', ' ', text))
        for name, commit in receipt['application_refs'].items():
            self.assertRegex(re.sub(r'\s+', ' ', text), re.escape(name) + r' `' + commit[:7], name)


if __name__ == '__main__':
    unittest.main()
