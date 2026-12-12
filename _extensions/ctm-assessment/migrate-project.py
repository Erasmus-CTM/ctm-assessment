#!/usr/bin/env python3
"""Move a project that added the CTM components one by one to CTM Assessment.

Run it after `quarto add` of the CTM Assessment package:

    python _extensions/ctm-assessment/migrate-project.py [--project DIR]
           [--filters] [--dry-run] [--check]

By default it MOVES (never deletes) the old installs of the components into
`.ctm-migration-backup/<UTC time>/`, keeping their relative paths:

  * a CTM component under an owner folder, `_extensions/<owner>/<component>`
    (what `quarto add Erasmus-CTM/<component>` installs); other extensions in
    the same owner folder stay;
  * an old top-level `_extensions/ai-feedback`;
  * a leftover `_extensions/jsxgraph/jsxgraph`, inside the package's JSXGraph.

The package's own folders (named by `_extensions/ctm-assessment/resolved-repos.json`)
and other extensions such as quizdown are never touched.

With `--filters` it also rewrites `filters:` in page front matter, `_quarto.yml`,
`_quarto-*.yml` and `_metadata.yml`: every CTM component name, with or without
an owner prefix (including ai-feedback), becomes one `ctm-assessment`, at the
place of the first of them. Every other entry and the order stay. Only the
filter lines are edited, as text: comments, YAML style and line endings of the
rest are kept byte for byte. A comment on a removed entry goes with it. Files
that cannot be edited safely (a flow list over several lines, a list read
from an include) are left alone and reported. The originals of rewritten files
are saved in the backup folder too.

`--dry-run` reports without changing anything. `--check` changes nothing and
exits 1 when old installs remain (or, with `--filters`, when filter entries
would change), for a course's CI. Exit status 2: the package is not installed.

Python 3.9 or later, standard library only.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import sys
from pathlib import Path

INSTALL = 'quarto add https://erasmus-ctm.github.io/ctm-assessment/ctm-assessment.zip'
PACKAGE = 'ctm-assessment'
BACKUP = '.ctm-migration-backup'
# The components that were added one by one; `quarto add Erasmus-CTM/<name>`.
COMPONENTS = ('ctm-libs', 'ai-feedback', 'math-exercise', 'py-exercise', 'pyodide-interaktiv',
              'ctm-stack', 'stack-sympy', 'ctm-checkers')
# Directories that Quarto does not render from, and caches.
SKIP_DIRS = {'node_modules', 'venv', 'renv', '__pycache__'}
PAGE_SUFFIXES = {'.qmd', '.rmd', '.md'}
NAME_RE = re.compile(r'(?<![\w-])(?:' + '|'.join(re.escape(name) for name in COMPONENTS) + r')(?![\w-])')
KEY_RE = re.compile(r'^(?P<indent>[ \t]*)filters[ \t]*:(?P<rest>.*)$')
ITEM_RE = re.compile(r'^(?P<indent>[ \t]*)-(?P<gap>[ \t]+)(?P<body>.*)$')
SCALAR_RE = re.compile(r'''^(?P<value>"[^"]*"|'[^']*'|[^\s#"'\[\]{}&*!|>%@`,][^#]*?)(?P<tail>[ \t]*(?:\#.*)?)$''')


class Unsure(Exception):
    """A filters entry that the script cannot edit as text."""


# ---------------------------------------------------------------------------
# Filter lines
# ---------------------------------------------------------------------------

def unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
        return value[1:-1]
    return value


def component_of(value):
    """The CTM component a filter value names (`pyodide-interaktiv`, `Erasmus-CTM/math-exercise`), or None."""
    parts = unquote(value).split('/')
    if len(parts) > 2 or not all(parts) or parts[-1] not in COMPONENTS:
        return None
    return parts[-1]


def is_prefixed(value):
    return '/' in unquote(value)


def is_ours(value):
    """An entry that is one of the old components or CTM Assessment itself."""
    return component_of(value) is not None or unquote(value) == PACKAGE


def quoted(value):
    """CTM Assessment's name in the quotes of `value`."""
    value = value.strip()
    mark = value[0] if value and value[0] in '"\'' else ''
    return mark + PACKAGE + mark


def split_flow(inner):
    """The entries of a one-line flow sequence as (start, end) spans in `inner`; Unsure if not plain."""
    spans, start, quote = [], 0, None
    for i in range(len(inner) + 1):
        char = inner[i] if i < len(inner) else ','
        if quote:
            if char == quote:
                quote = None
        elif char in '"\'':
            if inner[start:i].strip():
                raise Unsure('a quote inside an entry')
            quote = char
        elif char in '[]{}&*!|>#':
            raise Unsure('flow style with nested structure')
        elif char == ',':
            text = inner[start:i]
            lead = len(text) - len(text.lstrip())
            spans.append((start + lead, start + len(text.rstrip())))
            start = i + 1
    if quote:
        raise Unsure('an unterminated quote')
    if len(spans) > 1 and spans[-1][0] == spans[-1][1]:
        spans.pop()  # a trailing comma
    if not spans or any(a == b for a, b in spans):
        raise Unsure('an empty entry')
    return spans


def flow_close(content, open_at):
    quote = None
    for i in range(open_at + 1, len(content)):
        char = content[i]
        if quote:
            if char == quote:
                quote = None
        elif char in '"\'':
            quote = char
        elif char == ']':
            return i
    return None


def rewrite_flow(line, key):
    """`filters: [a, b]` on one line: (new line, names replaced), or (line, []) when nothing changes."""
    content = line.rstrip('\r\n')
    eol = line[len(content):]
    rest = content[key.start('rest'):]
    open_at = key.start('rest') + len(rest) - len(rest.lstrip())
    if re.search(r'[\[{]', content[open_at + 1:]):
        raise Unsure('flow style with nested structure')
    close = flow_close(content, open_at)
    if close is None:
        raise Unsure('a flow list over several lines')
    after = content[close + 1:].strip()
    if after and not after.startswith('#'):
        raise Unsure('text after the flow list')
    inner = content[open_at + 1:close]
    spans = split_flow(inner)
    values = [inner[a:b] for a, b in spans]
    matched = [i for i, value in enumerate(values) if is_ours(value)]
    if not matched or (len(matched) == 1 and unquote(values[matched[0]]) == PACKAGE):
        return line, []
    rendered = [quoted(value) if i == matched[0] else value for i, value in enumerate(values) if i not in matched[1:]]
    separator = inner[spans[0][1]:spans[1][0]] if len(spans) > 1 else ', '
    new_inner = inner[:spans[0][0]] + separator.join(rendered) + inner[spans[-1][1]:]
    return content[:open_at + 1] + new_inner + content[close:] + eol, [unquote(values[i]) for i in matched]


def block_items(lines, key_index, key_indent):
    """The entries of the block list under `filters:` at lines[key_index], and the index after the last."""
    items, item_indent, end = [], None, key_index + 1
    for i in range(key_index + 1, len(lines)):
        content = lines[i].rstrip('\r\n')
        if not content.strip() or content.lstrip().startswith('#'):
            continue
        indent = len(content) - len(content.lstrip(' \t'))
        match = ITEM_RE.match(content)
        if match and indent >= key_indent and (item_indent is None or indent == item_indent):
            item_indent = indent
            items.append({'start': i, 'end': i + 1, 'content': content, 'match': match, 'multi': False})
        elif items and indent > item_indent:
            items[-1].update(end=i + 1, multi=True)  # a continuation of the previous entry
        else:
            break
        end = i + 1
    return items, end


def rewrite_block(lines, key_index, key):
    """Edits to the block list: ({line index: new text, or None to drop the line}, names replaced, end)."""
    items, end = block_items(lines, key_index, len(key.group('indent')))
    scalars = []
    for item in items:
        body = item['match'].group('body')
        simple = None if item['multi'] else SCALAR_RE.match(body)
        # `key: value` is a mapping entry (`path:`, `at:`), never a plain filter name.
        if simple and not simple.group('value')[0] in '"\'' and re.search(r':(\s|$)', simple.group('value')):
            simple = None
        if simple:
            scalars.append((item, simple))
        elif NAME_RE.search('\n'.join(lines[item['start']:item['end']])):
            raise Unsure('a filter entry that is not a plain name: ' + body.strip()[:60])
    matched = [(item, simple) for item, simple in scalars if is_ours(simple.group('value'))]
    if not matched or (len(matched) == 1 and unquote(matched[0][1].group('value')) == PACKAGE):
        return {}, [], end
    edits = {}
    for number, (item, simple) in enumerate(matched):
        if number:
            edits[item['start']] = None
            continue
        value = simple.group('value')
        at = item['match'].start('body') + simple.start('value')
        content = item['content']
        edits[item['start']] = content[:at] + quoted(value) + content[at + len(value):] + lines[item['start']][len(content):]
    return edits, [unquote(simple.group('value')) for _, simple in matched], end


def rewrite_text(text, front_matter, base=None):
    """Rewrite the CTM filter entries of one file's text.

    Returns (new text, changes, unsure): changes are the entries replaced, one
    list per filters list; unsure the reasons a list was left alone. `base` is
    the folder of the file, for `!include` paths."""
    lines = re.findall(r'[^\n]*\n|[^\n]+', text)
    first, last = 0, len(lines)
    if front_matter:
        if not lines or lines[0].rstrip('\r\n').lstrip('\ufeff').rstrip() != '---':
            return text, [], []
        closing = [i for i in range(1, len(lines)) if lines[i].rstrip('\r\n').rstrip() in ('---', '...')]
        if not closing:
            return text, [], []
        first, last = 1, closing[0]
    edits, changes, unsure = {}, [], []
    i = first
    while i < last:
        content = lines[i].rstrip('\r\n')
        key = KEY_RE.match(content)
        if not key:
            i += 1
            continue
        rest = key.group('rest').strip()
        try:
            if not rest or rest.startswith('#'):
                found, names, end = rewrite_block(lines, i, key)
                edits.update(found)
                changes.extend([names] if names else [])
                i = max(end, i + 1)
                continue
            if rest.startswith('['):
                try:
                    new_line, names = rewrite_flow(lines[i], key)
                except Unsure:
                    closing_line = next((j for j in range(i, last) if ']' in lines[j]), i)
                    if NAME_RE.search(''.join(lines[i:closing_line + 1])):
                        raise
                    names = []
                if names:
                    edits[i] = new_line
                    changes.append(names)
            elif rest.startswith('!'):
                path = rest.split()[-1].strip('"\'')
                target = (Path(base) / path) if base is not None else None
                if target is not None and target.is_file() and NAME_RE.search(target.read_text(encoding='utf-8', errors='replace')):
                    raise Unsure(f'the filters list is read from {path}')
            elif NAME_RE.search(rest):
                raise Unsure('filters written in a form this script does not edit')
        except Unsure as reason:
            unsure.append(str(reason))
        i += 1
    if not edits:
        return text, changes, unsure
    out = []
    for index, line in enumerate(lines):
        if index not in edits:
            out.append(line)
        elif edits[index] is not None:
            out.append(edits[index])
        elif index == len(lines) - 1 and not line.endswith('\n') and out:
            out[-1] = out[-1].rstrip('\r\n')  # the dropped line was the last, without a newline
    return ''.join(out), changes, unsure


# ---------------------------------------------------------------------------
# The project
# ---------------------------------------------------------------------------

def package_names(extensions):
    """The folders the package installs, from its record; ValueError when unusable."""
    record = extensions / PACKAGE / 'resolved-repos.json'
    try:
        data = json.loads(record.read_text(encoding='utf-8'))
        names = {folder for spec in data['repositories'].values() for folder in spec['extensions']}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise ValueError(f'{record} is missing or unreadable ({error}); install the package again.')
    names.add(PACKAGE)
    return names


def is_extension(folder):
    return (folder / '_extension.yml').is_file() or (folder / '_extension.yaml').is_file()


def old_installs(extensions, names):
    """The old component folders under _extensions/, sorted, as Paths."""
    found = []
    for entry in sorted(extensions.iterdir(), key=lambda p: p.name):
        if not entry.is_dir() or entry.name == BACKUP:
            continue
        if entry.name in names:
            nested = entry / 'jsxgraph'
            if entry.name == 'jsxgraph' and is_extension(entry) and nested.is_dir():
                found.append(nested)
            continue
        if entry.name == 'ai-feedback':
            found.append(entry)
        elif not is_extension(entry):
            found.extend(child for child in sorted(entry.iterdir(), key=lambda p: p.name)
                         if child.is_dir() and child.name in COMPONENTS)
    return found


def project_files(root):
    """(path, is_page) for the files whose filters are edited."""
    found = []
    for folder, directories, files in os.walk(root):
        directories[:] = sorted(d for d in directories if not d.startswith(('.', '_')) and d not in SKIP_DIRS)
        here = Path(folder)
        for name in sorted(files):
            lower = name.lower()
            if lower in ('_metadata.yml', '_metadata.yaml') or (here == root and re.match(r'^_quarto(-[^/]+)?\.ya?ml$', lower)):
                found.append((here / name, False))
            elif Path(lower).suffix in PAGE_SUFFIXES:
                found.append((here / name, True))
            elif lower.endswith('.ipynb'):
                found.append((here / name, None))
    return found


def scan_filters(root, names):
    """Look at every file that can hold filters.

    Returns (rewrites, skipped, stale): rewrites are (path, new bytes, changes);
    skipped are (path, reason) for files left alone; stale are (path, entry)
    for entries that name a folder this script moves (Quarto skips a filter it
    cannot find, silently)."""
    rewrites, skipped, stale = [], [], []
    for path, is_page in project_files(root):
        try:
            raw = path.read_bytes()
        except OSError as error:
            skipped.append((path, f'unreadable ({error})'))
            continue
        if b'filters' not in raw or not (NAME_RE.search(raw.decode('latin-1')) or b'!include' in raw):
            continue
        if is_page is None:
            if re.search(rb'"?filters"?\s*:', raw):
                skipped.append((path, 'a notebook: edit its front matter by hand'))
            continue
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            skipped.append((path, 'not UTF-8'))
            continue
        new_text, changes, unsure = rewrite_text(text, is_page, path.parent)
        skipped.extend((path, reason) for reason in unsure)
        for group in changes:
            stale.extend((path, entry) for entry in group
                         if is_prefixed(entry) or (component_of(entry) and component_of(entry) not in names))
        if new_text != text:
            rewrites.append((path, new_text.encode('utf-8'), changes))
    return rewrites, skipped, stale


def show(path, root):
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def plural(count, one, many):
    return f'{count} {one if count == 1 else many}'


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')
    parser = argparse.ArgumentParser(description='Move the separately added CTM components of a project aside, for CTM Assessment.')
    parser.add_argument('--project', default='.', help='the Quarto project folder (default: the current folder)')
    parser.add_argument('--filters', action='store_true', help='also replace the old component names in `filters:` by ctm-assessment')
    parser.add_argument('--dry-run', action='store_true', help='report what would change; change nothing')
    parser.add_argument('--check', action='store_true', help='change nothing; exit 1 if old installs remain')
    args = parser.parse_args(argv)
    root = Path(args.project).resolve()
    extensions = root / '_extensions'
    if not (extensions / PACKAGE).is_dir():
        print(f'The CTM Assessment package is not installed in {root}: _extensions/{PACKAGE} is missing.\n'
              f'Install it first, then run this script again:\n\n    {INSTALL}', file=sys.stderr)
        return 2
    try:
        names = package_names(extensions)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    moves = old_installs(extensions, names)
    rewrites, skipped, stale = scan_filters(root, names)
    if not args.filters:
        rewrites = []
    else:
        stale = []

    if args.check:
        for folder in moves:
            print('old install: ' + show(folder, root))
        for path, _, _ in rewrites:
            print('old filter entries: ' + show(path, root))
        for path, reason in skipped:
            print(f'cannot be checked by this script: {show(path, root)} ({reason})')
        pending = len(moves) + len(rewrites)
        if pending:
            print(f'{plural(pending, "old CTM entry remains", "old CTM entries remain")}. '
                  f'Run: python _extensions/{PACKAGE}/migrate-project.py' + (' --filters' if args.filters else ''))
            return 1
        print('No old CTM installs found.')
        return 0

    for path, reason in skipped:
        print(f'Left alone, edit by hand: {show(path, root)} ({reason})')
    if not moves and not rewrites:
        print('Nothing to do: no old CTM installs' + (' or filter entries' if args.filters else '') + f' found in {root}.')
    else:
        dry = args.dry_run
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        backup, number = root / BACKUP / stamp, 1
        while backup.exists():
            number += 1
            backup = root / BACKUP / f'{stamp}-{number}'
        where = f'{BACKUP}/{backup.name}'
        if not dry:
            for path, _, _ in rewrites:
                target = backup / path.relative_to(root)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
            for folder in moves:
                target = backup / folder.relative_to(root)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(folder), str(target))
                owner = folder.parent
                if owner != extensions and owner.name not in names and not any(owner.iterdir()):
                    owner.rmdir()  # the owner folder is empty now
            for path, data, _ in rewrites:
                path.write_bytes(data)
            (backup / 'README.txt').write_text(
                'Made by _extensions/ctm-assessment/migrate-project.py.\n'
                'The folders below were moved here from the project; the files were copied here before their\n'
                'filters were rewritten. To undo, copy the contents of this folder back over the project\n'
                f'(Linux or macOS: cp -a {where}/. .).\n\n'
                + ''.join(f'moved: {show(f, root)}\n' for f in moves)
                + ''.join(f'rewritten: {show(p, root)}\n' for p, _, _ in rewrites), encoding='utf-8')
        print(('Dry run, nothing changed. Would move ' if dry else 'Moved ') + plural(len(moves), 'old install', 'old installs')
              + (f' into {where}/' if moves else '') + (':' if moves else '.'))
        for folder in moves:
            print('  ' + show(folder, root))
        if args.filters:
            print(('Would rewrite' if dry else 'Rewrote') + f' filters in {plural(len(rewrites), "file", "files")}'
                  + (':' if rewrites else '.'))
            for path, _, changes in rewrites:
                print(f'  {show(path, root)}: ' + '; '.join(', '.join(group) + ' -> ' + PACKAGE for group in changes))
        if dry:
            print('\nRun again without --dry-run to make the changes.')
        else:
            print(f'\nNothing was deleted. To undo, copy the contents of {where}/ back over the project'
                  f' (Linux or macOS: cp -a {where}/. .). Add {BACKUP}/ to .gitignore if you do not commit it.')
        print('If this project commits _extensions/ to Git, commit the removal of the old folders and the new package folders'
              ' (git add -A _extensions).')
    if stale:
        print('\nWARNING: these pages name an old folder that ' + ('would no longer exist' if args.dry_run else 'no longer exists') + '. Quarto skips such a filter without a message,'
              ' so their cells and exercises stop working. Run again with --filters:')
        for path, entry in sorted(set(stale)):
            print(f'  {show(path, root)}: {entry}')
    elif not args.filters and moves and not args.dry_run:
        print('Pages that list a plain name such as math-exercise or pyodide-interaktiv keep working: the package installs each under its plain name.'
              ' --filters replaces them by one ctm-assessment.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
