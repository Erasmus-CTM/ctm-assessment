#!/usr/bin/env python3
"""Turn the quizdown blocks of a course into choice-exercise blocks.

    python3 _extensions/choice-exercise/convert-quizdown.py PATH...            show what would change
    python3 _extensions/choice-exercise/convert-quizdown.py PATH... --write    change the files

(Windows: py ...) A PATH is a page or a folder; folders are searched for .qmd, .Rmd and .md files. Commit your
course first, so that you can compare and go back.

Each question of a quizdown block becomes a block of its own, with a label, so that a student's answer can be saved
and counted. Question, options, hints and comments keep their text. Of the block's settings, shuffleAnswers is
carried over. choice-exercise has no counterpart for nQuestions, shuffleQuestions, passing grades and colours: every
question is shown, in the order of the page.

Two kinds of question stay in a quizdown block and are named in the report: a list to put in order (use a .parsons
list in a math-exercise block) and a question without a right answer.

Text before the first question, which quizdown does not show, moves above the questions. Colours and the language of
the buttons are dropped: the questions follow the page.

A quote directly under the last option that starts with "Hint:" is a comment on that option in quizdown. It becomes
a hint for the whole question.

Python 3.9 or later, standard library only. AGPL-3.0-or-later.
"""
from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from pathlib import Path

PAGES = {'.qmd', '.rmd', '.md'}
SKIP = {'_site', '_book', '_freeze', '_extensions', 'node_modules'}
OPEN = re.compile(r'^(?P<indent>[ \t]*)(?P<fence>`{3,}|~{3,})[ \t]*(?:quizdown|\{\.?quizdown(?P<attributes>[^}]*)\})[ \t]*$')
FENCE = re.compile(r'^\s*(`{3,}|~{3,})(.*)$')
HEADING = re.compile(r'^ {0,3}#{1,6}\s')
ITEM = re.compile(r'^(\s*)([-*+]|\d+[.)])(\s+)(.*)$')
BOX = re.compile(r'^\[([ xX])\](\s|$)')
HINT = re.compile(r'^\s*>\s*[*_]*(hints?|tips?|tipp|hinweis)[*_]*\s*:', re.I)
QUOTE = re.compile(r'^\s*>')
# Settings that change what students see beyond looks. The report names them when it drops them.
DROPPED = {'nquestions': 'nQuestions', 'shufflequestions': 'shuffleQuestions', 'passinggrade': 'passingGrade',
           'checkanswers': 'checkAnswers'}
# A value that starts with a quote goes to its closing quote; any other ends at a comment.
VALUE = re.compile(r"""\s*(?:'([^']*)'|"([^"]*)"|(.*?))\s*(?:(?<=\s)#.*)?$""")


def dedent(lines):
    lines = [line.expandtabs(4).rstrip() for line in lines]
    least = min((len(line) - len(line.lstrip(' ')) for line in lines if line), default=0)
    return [line[least:] for line in lines]


def outside_fences(lines):
    """(index, line, whether the line is outside every code block)."""
    fence = None
    for i, line in enumerate(lines):
        found = FENCE.match(line)
        if fence:
            if found and found[1][0] == fence[0] and len(found[1]) >= len(fence) and not found[2].strip():
                fence = None
            yield i, line, False
        elif found and not (found[1][0] == '`' and '`' in found[2]):
            fence = found[1]
            yield i, line, False
        else:
            yield i, line, True


def settings(lines):
    """The leading --- block as {lowercase name without underscores: value}, and the remaining lines."""
    start = next((i for i, line in enumerate(lines) if line), None)
    if start is None or not re.fullmatch(r'-{3,}', lines[start]):
        return {}, lines
    end = next((i for i in range(start + 1, len(lines)) if re.fullmatch(r'-{3,}', lines[i])), None)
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
    return found, [content[0], *('' if outside and re.fullmatch(r'-{3,}', line) else line for _, line, outside in outside_fences(rest))]


def rewrite(lines):
    """Quarto reads a list in the question only after an empty line, and a hint for the question needs its own place."""
    out, options, moved = [], False, False
    last = max((i for i, line, outside in outside_fences(lines) if outside and (m := ITEM.match(line)) and BOX.match(m[4])), default=-1)
    for i, line, outside in outside_fences(lines):
        item = ITEM.match(line) if outside else None
        boxed = bool(item and BOX.match(item[4]))
        options = options or boxed
        if item and not options and out and out[-1] and not ITEM.match(out[-1]) and not out[-1].startswith(' '):
            out.append('')
        if outside and i > last and HINT.match(line) and out and out[-1] and not QUOTE.match(out[-1]):
            out.append('')
            moved = True
        if moved and QUOTE.match(line):
            line = line.lstrip()
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return out, moved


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
        self.locale = None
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

    def note(self, line, message):
        self.report.append(f'{self.path}:{line}: {message}')

    def convert(self):
        lines, out, i = self.text.split('\n'), [], 0
        fence = None
        while i < len(lines):
            # Line ends stay as they are, also in a page that mixes them.
            ending = '\r' if lines[i].endswith('\r') else ''
            found = None if fence else OPEN.match(lines[i].rstrip('\r'))
            if not found:
                # Another code block can show a quizdown block as an example; leave it alone.
                other = FENCE.match(lines[i].rstrip('\r'))
                if fence and other and other[1][0] == fence[0] and len(other[1]) >= len(fence) and not other[2].strip():
                    fence = None
                elif not fence and other and not (other[1][0] == '`' and '`' in other[2]):
                    fence = other[1]
                out.append(lines[i])
                i += 1
                continue
            mark = found['fence']
            end = next((k for k in range(i + 1, len(lines))
                        if re.fullmatch(r'\s*' + re.escape(mark[0]) + '{' + str(len(mark)) + r',}\s*', lines[k])), None)
            if end is None:
                self.note(i + 1, 'the quizdown block is not closed; left as it is.')
                out.extend(lines[i:])
                break
            if '#' in (found['attributes'] or ''):
                self.note(i + 1, 'the id of the block (' + found['attributes'].strip() + ') was dropped. Link to a heading above the questions.')
            for line in self.quiz([line.rstrip('\r') for line in lines[i + 1:end]], i + 1):
                out.append((found['indent'] + line if line else line) + ending)
            i = end + 1
        return '\n'.join(out)

    def quiz(self, source, at):
        body = dedent(source)
        found, rest = settings(body)
        skipped = len(body) - len(rest)
        before, parts = questions(rest)
        if not parts:
            self.note(at, 'this quizdown block has no question (a line that starts with #); left as it is.')
            return block('quizdown', source)
        dropped = [f'{shown}: {found[key]}' for key, shown in DROPPED.items() if key in found
                   and (found[key].lower() != 'false' or key == 'checkanswers')]
        if dropped:
            self.note(at, ', '.join(dropped) + ' has no counterpart; every question is shown, in this order.')
        if found.get('locale') and self.locale is None:
            self.locale = found['locale']
            self.note(at, f'locale: {self.locale} was dropped. The buttons follow the lang: of the page.')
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
            header = ['---', *(line for line in body[:skipped] if line and not re.fullmatch(r'-{3,}', line)), '---', '']
        for part in parts:
            line, content = at + 1 + skipped + part[0][0], [text for _, text in part]
            sort, several = kind(content)
            if sort != 'choice':
                self.kept += 1
                self.note(line, 'stays a quizdown block: ' + (
                    'a list to put in order. Use a .parsons list in a math-exercise block.' if sort == 'order'
                    else 'no option is marked as right with [x].'))
                while content and not content[-1]:
                    content.pop()
                out += [*block('quizdown', header + content), '']
                continue
            if several:
                self.note(line, 'a numbered list with several right options. Mark one, or write - in place of the numbers; the page does not render before.')
            own, content = own_settings(content)
            content, moved = rewrite(content)
            if moved:
                self.note(line, 'the hint under the last option is now a hint for the whole question.')
            options = ['#| label: ' + self.label()]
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
                if page.is_file() and page.suffix.lower() in PAGES and not any(p in SKIP or p.startswith('.') for p in inside):
                    yield page
        elif path.is_file():
            yield path
        else:
            raise SystemExit(f'{path} does not exist.')


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('paths', nargs='+', type=Path, metavar='PATH')
    parser.add_argument('--write', action='store_true', help='change the files (without it, only the report is printed)')
    options = parser.parse_args(arguments)
    converted = kept = changed = 0
    texts = {}
    # All pages are read before the first one is written.
    for path in pages(options.paths):
        try:
            with open(path, encoding='utf-8', newline='') as file:
                texts[path] = file.read()
        except UnicodeDecodeError:
            print(f'{path}: not a UTF-8 file, left as it is. Save it as UTF-8 and run the script again.')
    labels = {label for text in texts.values() for label in re.findall(r'^\s*#\|\s*label:\s*(\S+)', text, re.M)}
    for path, original in texts.items():
        page = Page(path, original, labels)
        text = page.convert()
        if not page.converted and not page.report:
            continue
        for message in page.report:
            print(message)
        print(f'{path}: {page.converted} converted, {page.kept} left')
        converted, kept = converted + page.converted, kept + page.kept
        if page.converted:
            changed += 1
            if options.write:
                with open(path, 'w', encoding='utf-8', newline='') as file:
                    file.write(text)
    print(f'{converted} questions in {changed} pages ' + ('converted' if options.write else 'can be converted (add --write)')
          + (f'; {kept} stay in quizdown blocks.' if kept else '.'))
    if converted and options.write:
        print('Remove quizdown from filters: when no quizdown block is left.' if kept else
              'Now remove quizdown from filters: and make sure that ctm-assessment is listed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
