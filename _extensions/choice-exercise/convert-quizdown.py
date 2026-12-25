#!/usr/bin/env python3
"""Turn the quizdown blocks of a course into choice-exercise and order-exercise blocks.

    python3 _extensions/choice-exercise/convert-quizdown.py PATH...            show what would change
    python3 _extensions/choice-exercise/convert-quizdown.py PATH... --write    change the files

(Windows: py ...) A PATH is a page or a folder; folders are searched for .qmd, .Rmd and .md files. Commit your
course first, so that you can compare and go back.

Each question of a quizdown block becomes a block of its own, with a label, so that a student's answer can be saved
and counted. Question, options, hints and comments keep their text. Of the block's settings, shuffleAnswers is
carried over. choice-exercise has no counterpart for nQuestions, shuffleQuestions, passing grades and colours: every
question is shown, in the order of the page.

A numbered list without boxes, which students put in order, becomes an order-exercise block. A comment on one of its steps
moves into the explanation.

Two kinds of question stay in a quizdown block and are named in the report: a question without a right answer, and a list
to put in order with something that a step cannot show, such as an image or a code block.

Text before the first question, which quizdown does not show, moves above the questions. Colours and the language of
the buttons are dropped: the questions follow the page.

A quote under the last option that starts with "Hint:" is a comment on that option in quizdown. It moves above the
options, where it is a hint for the whole question. Text below the options, which quizdown shows with the question, is
an explanation in choice-exercise: students see it after a right answer. The report names both, and each question with
text that Quarto reads in another way than quizdown.

Python 3.9 or later, standard library only. AGPL-3.0-or-later.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import tempfile
import unicodedata
from pathlib import Path

PAGES = {'.qmd', '.rmd', '.md'}
SKIP = {'_site', '_book', '_freeze', '_extensions', 'node_modules'}
OPEN = re.compile(r'^(?P<indent>[ \t]*)(?P<fence>`{3,}|~{3,})[ \t]*(?:quizdown|\{(?P<attributes>(?:[^}]*\s)?\.?quizdown(?![\w-])[^}]*)\})[ \t]*$')
# A quizdown block that this script does not read, such as one in a quote.
OTHER = re.compile(r'''^(?:[\s>*+:-]|\d+[.)]\s)*(?:`{3,}|~{3,}).*(?<![\w-])quizdown(?![\w-])|<div\s[^>]*class=["']?[^"'>]*(?<![\w-])quizdown(?![\w-])''')
FENCE = re.compile(r'^\s*(`{3,}|~{3,})(.*)$')
# On a page, a code block can also start on the first line of a list item.
PAGE_FENCE = re.compile(r'^\s*(?:(?:[-*+:]|\d+[.)])\s+)*(`{3,}|~{3,})(.*)$')
HEADING = re.compile(r'^ {0,3}#{1,6}\s')
ITEM = re.compile(r'^(\s*)([-*+]|\d+[.)])(\s+)(.*)$')
BOX = re.compile(r'^\[([ xX])\](\s|$)')
HINT = re.compile(r'^\s*>\s*[*_]*(hints?|tips?|tipp|hinweis)[*_]*\s*:', re.I)
QUOTE = re.compile(r'^\s*>')
# What an order-exercise does not show: images, links, footnotes, shortcodes, HTML and tables.
RICH = re.compile(r'!?\[[^\]]*\]\(|\[\^|\^\[|\{\{<|</?[A-Za-z][^>]*>')
# A table has a line of |, - and : or groups of dashes below its first row, or starts with +---. A line block starts with |.
TABLE = re.compile(r'\s*(?:(?=[^|]*\|)(?=[^-]*-)[-:|\s]+$|-{2,}(?:\s+-{2,})+\s*$|\+[-=:]{3}|\|\s)')
FORMULA = re.compile(r'(?<!\\)\$[^$]*\$')
DISPLAY = re.compile(r'(?<!\\)\$\$.*?\$\$', re.S)
# What Quarto reads in another way than quizdown: in code and formulas, in formulas, and in other text.
ENTITY = re.compile(r'&(?:lt|gt|amp|quot|#\d+);')
KATEX = re.compile(r'\\(?:R|N|Z|Reals|natnums|cnums|bm|argmax|argmin|lang|rang|tg|ctg|Alpha|Beta)(?![A-Za-z])')
ALL_FORMULAS = re.compile(r'(?<!\\)(?:\$\$.*?\$\$|\$[^$]*\$)', re.S)
OTHERWISE = re.compile(r'(?<!-)--(?!-)|\\[A-Za-z]+')
# Settings that change what students see beyond looks. The report names them when it drops them.
DROPPED = {'nquestions': 'nQuestions', 'shufflequestions': 'shuffleQuestions', 'passinggrade': 'passingGrade'}
COMMENT = re.compile(r'<!--.*?-->')
CODE = re.compile(r'(`+)(?!`).*?(?<!`)\1(?!`)')
# A value that starts with a quote goes to its closing quote; any other ends at a comment.
VALUE = re.compile(r"""\s*(?:'([^']*)'|"([^"]*)"|(.*?))\s*(?:(?<=\s)#.*)?$""")


def unindent(line, columns):
    at = 0
    while columns > 0 and line[at:at + 1] in (' ', '\t'):
        columns -= 4 if line[at] == '\t' else 1
        at += 1
    return ' ' * -columns + line[at:]


def dedent(lines):
    """Without the indentation that all lines share. Other tabs in front of a line become spaces, but stay in code."""
    lines = [line if line.strip() else '' for line in lines]
    spaced = [re.sub(r'^[ \t]+', lambda space: space[0].expandtabs(4), line) for line in lines]
    least = min((len(line) - len(line.lstrip(' ')) for line in spaced if line), default=0)
    return [line[least:] if outside or FENCE.match(line) else unindent(lines[i], least) for i, line, outside in outside_fences(spaced)]


def outside_fences(lines):
    """(index, line, whether the line is outside every code block and every HTML comment: None in a comment)."""
    fence, comment = None, False
    for i, line in enumerate(lines):
        if comment:
            comment = '-->' not in line
            yield i, line, None
            continue
        found = FENCE.match(line)
        if fence:
            if found and found[1][0] == fence[0] and len(found[1]) >= len(fence) and not found[2].strip():
                fence = None
            yield i, line, False
        elif found and not (found[1][0] == '`' and '`' in found[2]):
            fence = found[1]
            yield i, line, False
        else:
            text = COMMENT.sub('', CODE.sub('', line))
            comment = '<!--' in text
            yield i, line, bool(text.partition('<!--')[0].strip()) or not line or None


def settings(lines):
    """The leading --- block as {lowercase name without underscores: value}, and the remaining lines."""
    start = next((i for i, line in enumerate(lines) if line), None)
    if start is None or not re.fullmatch(r'-{3,}\s*', lines[start]):
        return {}, lines
    end = next((i for i in range(start + 1, len(lines)) if re.fullmatch(r'-{3,}\s*', lines[i])), None)
    if end is None:
        return {}, lines
    found = {}
    for line in lines[start + 1:end]:
        name, colon, value = line.partition(':')
        if colon:
            value = VALUE.match(value)
            found[name.strip().replace('_', '').lower()] = next(part for part in value.groups() if part is not None)
    return found, lines[end + 1:]


def questions(lines):
    """The questions as lists of (offset, line), split at headings; lines before the first heading come first."""
    parts = [[]]
    for i, line, outside in outside_fences(lines):
        if outside and HEADING.match(line):
            parts.append([])
        parts[-1].append((i, line))
    return parts[0], parts[1:]


def kind(lines):
    """choice, order (a numbered list without boxes) or none (no options, or none is right), and whether a numbered
    list has several right options."""
    first, right = None, 0
    for _, line, outside in outside_fences(lines):
        item = ITEM.match(line) if outside else None
        if not item:
            continue
        box = BOX.match(item[4])
        if first is None and len(item[1]) <= 3:
            first = (item[2][0].isdigit(), bool(box))
        right += bool(box and box[1] in 'xX')
    if first and first[0] and not first[1]:
        return 'order', False
    return 'choice' if right else 'none', bool(first and first[0] and right > 1)


def own_settings(content):
    """A question's own --- block below its heading, which quizdown reads and ignores, and the other lines. A single
    --- between questions is not a part of one."""
    found, rest = settings(content[1:])
    return found, [content[0], *('' if outside and re.fullmatch(r'-{3,}\s*', line) else line for _, line, outside in outside_fences(rest))]


def doubtful(lines):
    """What Quarto shows in another way than quizdown did, each once, as the author wrote it."""
    # A formula never goes on in the next paragraph, option or quote: $5 there is another price.
    found, texts, quoted = [], [[]], False
    for _, line, outside in outside_fences(lines):
        quote = bool(outside and QUOTE.match(line))
        starts = not outside or not line or ITEM.match(line) or HEADING.match(line)
        if starts or (quote and not quoted):
            texts.append([])
        quoted = quote or (quoted and not starts)  # the next line of a quote can stand there without a mark
        if outside and not re.fullmatch(r'[\s|:+-]*', line):
            texts[-1].append(COMMENT.sub('', line))
        elif not outside:
            found += ENTITY.findall(line)
    for text in map('\n'.join, texts):
        found += [entity for code in CODE.finditer(text) for entity in ENTITY.findall(code[0])]
        text = CODE.sub('', text)
        for formula in ALL_FORMULAS.findall(text):
            # A space beside a single $ makes it an ordinary sign for Quarto.
            spaced = formula[1] != '$' and re.match(r'\$\s|.*\s\$$', formula, re.S)
            found += [formula] if spaced else ENTITY.findall(formula) + KATEX.findall(formula)
        found += OTHERWISE.findall(ALL_FORMULAS.sub('', text))
    return list(dict.fromkeys(' '.join(item.split()) for item in found))


def starts_list(line, previous):
    """Whether a list starts directly under text. Quarto reads it only after an empty line."""
    item = ITEM.match(line)
    return bool(item and item[2] in ('-', '*', '+', '1.', '1)') and previous and not ITEM.match(previous) and not previous.startswith(' '))


def boxes(lines):
    """Gives [ ] to the options without a box, which quizdown shows as wrong options. A list that an empty line
    separates from the options is a part of the question. Returns the lines and whether there was such an option."""
    structure = list(outside_fences(lines))
    items = {i: item for i, line, outside in structure if outside and (item := ITEM.match(line))}
    marked = [i for i, item in items.items() if BOX.match(item[4])]
    same = lambda item: item and len(item[1]) == len(items[marked[0]][1]) and item[2][0].isdigit() == items[marked[0]][2][0].isdigit()
    missing, empty = [], False
    for i in range(marked[0] - 1, -1, -1):
        if same(items.get(i)):
            missing.append(i)
        elif not lines[i].startswith(' '):
            break
    for i, line, outside in structure[marked[0] + 1:]:
        if outside and line and empty and not line.startswith(' ') and not same(items.get(i)) and not QUOTE.match(line):
            break
        if same(items.get(i)) and i not in marked:
            missing.append(i)
        empty = not line
    return [f'{items[i][1]}{items[i][2]}{items[i][3]}[ ] {items[i][4]}' if i in missing else line for i, line in enumerate(lines)], bool(missing)


def rewrite(lines):
    """Quarto reads a list only after an empty line, and a hint for the question stands above the options. Returns the
    lines, whether a hint moved, and whether there is text below the options."""
    structure = list(outside_fences(lines))
    options = [i for i, line, outside in structure if outside and (m := ITEM.match(line)) and BOX.match(m[4])]
    first, last = options[0], options[-1]
    text = len(re.match(r'\s*\S+\s+', lines[last])[0])  # where the text of the last option starts
    out, hint, top, moving, below, empty = [], [], 0, False, False, False
    for i, line, outside in structure:
        if i == first:
            top = len(out)
        if outside and (i < first or below) and out and starts_list(line, out[-1]):
            out.append('')
        mark = QUOTE.match(line) if outside else None
        # The same in a quote. The lines of a hint that moves are in `hint`.
        before = (hint if moving else out)[-1:]
        if mark and before and QUOTE.match(before[0]) and starts_list(re.sub(r'^ ', '', line[mark.end():]), re.sub(r'^\s*> ?', '', before[0])):
            (hint if moving else out).append(mark[0].lstrip() if moving else mark[0])
        quote = i > last and mark
        starts = quote and HINT.match(line) and not QUOTE.match(lines[i - 1])
        # The next line of a wrapped hint can stand there without a mark of its own.
        wrapped = moving and outside and line and not (mark or ITEM.match(line) or HEADING.match(line))
        moving = bool(starts or (quote and moving) or wrapped)
        if moving:
            hint += ['', line.lstrip()] if starts else ['> ' + line.strip() if wrapped else line.lstrip()]
            continue
        if outside and i > last and line and empty and len(line) - len(line.lstrip(' ')) < text and not QUOTE.match(line):
            below = True
        empty = not line
        out.append(line)
    if hint:
        while top and not out[top - 1]:
            top -= 1
            del out[top]
        out[top:top] = [*hint, '']
    while out and not out[-1]:
        out.pop()
    return out, bool(hint), below


def ordering(lines):
    """A list to put in order, for an order-exercise block. Returns its lines and what the report says about them, or None
    and why it stays a quizdown block."""
    above, steps, hints, comments, below = [], [], [], [], []
    quote, empty, behind = None, False, False
    for _, line, outside in outside_fences(lines):
        if outside is None:
            if behind or '-->' in line and line.rpartition('-->')[2].strip():
                return None, 'an HTML comment over several lines that shares a line with text'
            above.append(line)  # students do not see an HTML comment
            continue
        behind = outside and '<!--' in COMMENT.sub('', CODE.sub('', line))
        item = ITEM.match(line) if outside else None
        if item and len(item[1]) <= 3 and item[2][0].isdigit() and not (steps and below):
            steps.append(line)
            quote = None
        elif not steps:
            above.append(line)
        elif not line:
            if below:
                below.append(line)
        elif below and not (outside and empty and QUOTE.match(line)) and quote is None:
            if item and item[2][0].isdigit():
                return None, 'a second numbered list'
            below.append(line)
        elif not outside or FENCE.match(line):
            if line.startswith(' ') or not empty:
                return None, 'a step with a code block'
            below.append(line)
        elif QUOTE.match(line):
            if empty and not line.startswith(' ') or quote is None:
                own = empty and not line.startswith(' ') or HINT.match(line)
                quote = hints if own else comments
                quote.append([])
            quote[-1].append(line.strip())
        elif quote is not None and not empty:
            quote[-1].append('> ' + line.strip())
        elif line.startswith(' ') and empty or item:
            return None, 'a step with several paragraphs or a list'
        elif empty:
            quote = None
            below.append(line)
        else:
            steps[-1] += ' ' + line.strip()
        empty = not line
    texts = [ITEM.match(step)[4].strip() for step in steps]
    if len(steps) < 2:
        return None, 'only one step'
    if len(set(texts)) < len(texts):
        return None, 'the same step twice'
    question = DISPLAY.sub('', '\n'.join(CODE.sub('', line) for line in above if not QUOTE.match(line))).split('\n')
    if (any(RICH.search(FORMULA.sub('', CODE.sub('', line))) or FENCE.match(line) for line in [*texts, *question])
            or any(TABLE.match(FORMULA.sub('', line)) for line in question)):
        return None, 'an image, a link, a table, HTML or a code block in the question or in a step'
    out, said = above, []
    # Only the order of the lines counts in quizdown; an order-exercise asks for numbers that agree with it.
    numbers = [int(ITEM.match(step)[2][:-1]) for step in steps]
    if any(later - number not in (0, 1) for number, later in zip(numbers, numbers[1:])):
        steps = [re.sub(r'\d+', str(i), step, count=1) for i, step in enumerate(steps, 1)]
        said.append('the steps have new numbers, because the old ones did not follow each other. The order of the lines is the right order, as in quizdown.')
    while out and not out[-1]:
        out.pop()
    for hint in hints:
        out += ['', *hint]
    out += ['', *steps]
    if below:
        said.append('the text below the list is now the explanation, which students can open under the exercise.')
        out += ['', *below]
    if comments:
        said.append('the comment on a step is now in the explanation under the exercise.')
        for comment in comments:
            out += ['', *(QUOTE.sub('', line).strip() for line in comment)]
    if any(HINT.match(hint[0]) for hint in hints):
        said.append('the hint under the last step is now a hint for the whole question.')
    while not out[-1]:
        out.pop()
    return out, said


def slug(text):
    plain = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '-', plain.lower()).strip('-') or 'question'


def block(name, lines, attributes=''):
    longest = max((len(run) for line in lines for run in re.findall(r'`+', line)), default=0)
    fence = '`' * max(3, longest + 1)
    return [fence + name, *lines, fence]


class Page:
    def __init__(self, path, text, labels):
        self.path, self.text, self.report = path, text, []
        self.converted = self.kept = 0
        self.labels = labels  # of all pages: a page can include another file of this course
        self.number = 0
        self.locales = set()
        folder = path.resolve().parent.name
        self.stem = slug(folder if path.stem == 'index' and folder else path.stem)
        # Files to include often have the same name in every chapter.
        if path.stem.startswith('_') and folder:
            self.stem = slug(folder) + '-' + self.stem

    def label(self):
        while True:
            self.number += 1
            name = f'{self.stem}-{self.number}'
            if name not in self.labels:
                self.labels.add(name)
                return name

    def note(self, line, message, name=''):
        self.report.append(f'{self.path}:{line}{f" ({name})" if name else ""}: {message}')

    def leave(self, line, message, name=''):
        self.kept += 1
        self.note(line, message, name)

    def convert(self):
        # A byte order mark stays in front of the page.
        mark = self.text[:self.text.startswith('\ufeff')]
        lines, out, i = self.text[len(mark):].split('\n'), [], 0
        closes = lambda found, after: next((k for k in range(after, len(lines)) if (line := FENCE.match(lines[k].rstrip('\r')))
                                            and line[1][0] == found[0] and len(line[1]) >= len(found) and not line[2].strip()), None)
        while i < len(lines):
            # Line ends stay as they are, also in a page that mixes them.
            ending = '\r' if lines[i].endswith('\r') else ''
            found = OPEN.match(lines[i].rstrip('\r'))
            if not found:
                last, other = i, PAGE_FENCE.match(lines[i].rstrip('\r'))
                if OTHER.search(lines[i]):
                    self.leave(i + 1, 'a quizdown block that this script does not read; left as it is.')
                if other and not (other[1][0] == '`' and '`' in other[2]):
                    # Another code block can show a quizdown block as an example. Quarto reads one without an end as text.
                    last = closes(other[1], i + 1) or i
                    where = 'another code block'
                elif '<!--' in COMMENT.sub('', CODE.sub('', lines[i])):
                    last = next((k for k in range(i + 1, len(lines)) if '-->' in lines[k]), i)
                    where = 'an HTML comment'
                for k in range(i + 1, last):
                    if OPEN.match(lines[k].rstrip('\r')):
                        self.note(k + 1, f'a quizdown block in {where}; left as it is.')
                out += lines[i:last + 1]
                i = last + 1
                continue
            end = closes(found['fence'], i + 1)
            if end is None:
                self.leave(i + 1, 'the quizdown block is not closed; left as it is.')
                out.extend(lines[i:])
                break
            if name := re.search(r'#[^\s}]+', found['attributes'] or ''):
                self.note(i + 1, 'the id of the block (' + name[0] + ') was dropped. Link to a heading above the questions.')
            for line in self.quiz([line.rstrip('\r') for line in lines[i + 1:end]], i + 1):
                out.append((found['indent'] + line if line else line) + ending)
            # The page can end with the block, without a line end.
            out[-1] = out[-1].rstrip('\r') + ('\r' if lines[end].endswith('\r') else '')
            i = end + 1
        return mark + '\n'.join(out)

    def quiz(self, source, at):
        body = dedent(source)
        found, rest = settings(body)
        skipped = len(body) - len(rest)
        before, parts = questions(rest)
        if not parts:
            self.leave(at, 'this quizdown block has no question (a line that starts with #); left as it is.')
            return block('quizdown', source)
        dropped = [f'{shown}: {found[key]}' for key, shown in DROPPED.items() if key in found and found[key].lower() != 'false']
        if dropped:
            self.note(at, ', '.join(dropped) + ' has no counterpart; every question is shown, in this order.')
        if 'checkanswers' in found:
            self.note(at, f'checkAnswers: {found["checkanswers"]} has no counterpart; every question has its Check button.')
        if (locale := found.get('locale')) and locale not in self.locales:
            self.locales.add(locale)
            self.note(at, f'locale: {locale} was dropped. The buttons follow the lang: of the page.')
        out = [line for _, line in before]
        while out and not out[-1]:
            out.pop()
        while out and not out[0]:
            out.pop(0)
        if out:
            self.note(at, 'the text before the first question was moved above it. quizdown did not show it, so check it.')
            out.append('')
        header = []
        if found:
            header = ['---', *(line for line in body[:skipped] if line and not re.fullmatch(r'-{3,}\s*', line)), '---', '']
        for part in parts:
            line, content = at + 1 + skipped + part[0][0], [text for _, text in part]
            sort, several = kind(content)
            steps, said = ordering(own_settings(content)[1]) if sort == 'order' else (None, None)
            if steps or sort == 'choice':
                # The lines of the page move, so the report names the question by its label as well.
                label = self.label()
                now = 'now ' + label
                if doubts := doubtful(content):
                    self.note(line, 'Quarto reads this in another way than quizdown, so look at the built page: ' + ', '.join(f'`{item}`' for item in doubts) + '.', now)
            if steps:
                for message in said:
                    self.note(line, message, now)
                self.converted += 1
                out += [*block('{.order-exercise}', ['#| label: ' + label, *steps]), '']
                continue
            if sort != 'choice':
                self.leave(line, 'stays a quizdown block: ' + (
                    f'a list to put in order with {said}. See "Drag-and-drop answers" in the documentation.' if sort == 'order'
                    else 'no option is marked as right with [x].'), content[0].lstrip('# ').strip()[:60])
                while content and not content[-1]:
                    content.pop()
                out += [*block('quizdown', header + content), '']
                continue
            if several:
                self.note(line, 'a numbered list with several right options. Mark one, or write - in place of the numbers; the page does not render before.', now)
            own, content = own_settings(content)
            content, added = boxes(content)
            content, moved, below = rewrite(content)
            if added:
                self.note(line, 'an option without a box is now a wrong option, as quizdown showed it.', now)
            if moved:
                self.note(line, 'the hint under the last option is now a hint for the whole question.', now)
            if below:
                self.note(line, 'the text below the options is now the explanation, which students see after a right answer.', now)
            options = ['#| label: ' + label]
            if own.get('shuffleanswers', found.get('shuffleanswers', '')).lower() == 'false':
                options.append('#| shuffle: false')
            self.converted += 1
            out += [*block('{.choice-exercise}', options + content), '']
        return out[:-1] if out else ['']


def pages(paths):
    for path in paths:
        if path.is_dir():
            for page in sorted(path.rglob('*')):
                inside = page.relative_to(path).parts
                if page.is_file() and page.suffix.lower() in {*PAGES, '.ipynb'} and not any(p in SKIP or p.startswith('.') for p in inside):
                    yield page
        elif path.is_file():
            yield path
        else:
            raise SystemExit(f'{path} does not exist.')


def save(path, text):
    """Until the new text is complete, the page keeps the old one, also when the script is stopped."""
    target = path.resolve()
    with open(target, 'r+b'):
        pass  # a page that is protected stays as it is
    handle, spare = tempfile.mkstemp(prefix=target.name + '.', suffix='.new', dir=target.parent)
    spare = Path(spare)
    try:
        with open(handle, 'w', encoding='utf-8', newline='') as file:
            file.write(text)
        shutil.copymode(target, spare)
        os.replace(spare, target)
    finally:
        spare.unlink(missing_ok=True)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('paths', nargs='+', type=Path, metavar='PATH')
    parser.add_argument('--write', action='store_true', help='change the files (without it, only the report is printed)')
    options = parser.parse_args(arguments)
    # A terminal or a file that cannot show a letter gets its number.
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='backslashreplace')
    converted = kept = changed = unread = 0
    texts = {}
    # All pages are read before the first one is written.
    for path in pages(options.paths):
        try:
            with open(path, encoding='utf-8', newline='') as file:
                text = file.read()
        except UnicodeDecodeError:
            unread += 1
            print(f'{path}: not a UTF-8 file, left as it is. Save it as UTF-8 and run the script again.')
        except OSError as error:
            unread += 1
            print(f'{path}: cannot be read ({error.strerror}), left as it is.')
        else:
            if path.suffix.lower() != '.ipynb':
                texts[path] = text
            elif 'quizdown' in text:
                unread += 1
                print(f'{path}: a notebook with quizdown, left as it is. This script changes only text files.')
    labels = {label for text in texts.values() for label in re.findall(r'^\s*#\|\s*label:\s*(\S+)', text, re.M)}
    for path, original in texts.items():
        page = Page(path, original, labels)
        text = page.convert()
        if not page.converted and not page.report:
            continue
        for message in page.report:
            print(message)
        if page.converted and options.write:
            try:
                save(path, text)
            except OSError as error:
                print(f'{path}: cannot be written ({error.strerror}), left as it is.')
                page.converted, page.kept = 0, page.converted + page.kept
        print(f'{path}: {page.converted} converted, {page.kept} left')
        converted, kept, changed = converted + page.converted, kept + page.kept, changed + bool(page.converted)
    print(f'{converted} questions in {changed} pages ' + ('converted' if options.write else 'can be converted (add --write)')
          + (f'; {kept} stay in quizdown blocks' if kept else '') + (f'; {unread} files were not converted' if unread else '') + '.')
    if converted and options.write:
        print('Remove quizdown from filters: when no quizdown block is left.' if kept or unread else
              'Now remove quizdown from filters: and make sure that ctm-assessment is listed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
