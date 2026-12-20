#!/usr/bin/env python3
"""Check the licence notices inside the built package ZIP (ctm-assessment.zip).

`quarto add` installs only what the ZIP holds under _extensions/, so a third-party file that the package ships has to be
named in a NOTICE that ships with it, and the licence text that the NOTICE points to has to ship too. Two checks:

(a) In every NOTICE inside an extension folder, the section "Vendored and derived files" lists each file at the start of
    a line, with its details indented below. Each listed file must be in the ZIP, and so must every licence text that
    its details point to: a path under LICENSES/ or a `*.LICENSE` file, relative to the folder of the NOTICE (or a path
    that starts with _extensions/). Each listed file must point to at least one such text.
(b) The known vendored files (the Anthropic SDK bundle, Sortable, coi-serviceworker.js, JSXGraph and MathJax), wherever
    the ZIP holds them, must each be named in a NOTICE that covers them. In an extension folder that ships a NOTICE of
    its own (anywhere inside it), only a NOTICE in the file's folder or in a folder above it inside that extension
    covers it. The notices that the package carries in _extensions/ctm-assessment/licenses/ (the package's own NOTICE
    and those of components whose folder has none) cover only the extension folders that ship no NOTICE. A NOTICE
    with a "Vendored and derived files" section names a file only as an entry of that section, so that check (a)
    checks its licence texts too.

The ZIP must have at least one NOTICE with a "Vendored and derived files" section, so that a renamed section cannot
make check (a) pass by checking nothing. Exit 1 with one line per problem.

    python tools/ci/check-distributed-notices.py .feedback-workspace/ctm-assessment.zip
"""
import argparse
from pathlib import PurePosixPath
import re
import sys
import zipfile

SECTION = 'Vendored and derived files'
PACKAGE_NOTICES = '_extensions/ctm-assessment/licenses/'
# (what, pattern of the path inside the ZIP). A file is "known vendored" when its path matches; the match ignores case.
KNOWN_VENDORED = (
    ('the Anthropic SDK bundle', r'(?:^|/)anthropic-sdk(?:\.min)?\.js$'),
    ('Sortable', r'(?:^|/)sortable(?:\.min)?\.js$'),
    ('coi-serviceworker', r'(?:^|/)coi-serviceworker(?:\.min)?\.js$'),
    ('JSXGraph', r'(?:^|/)jsxgraphcore(?:\.min)?\.js$'),
    ('JSXGraph', r'(?:^|/)jsxgraph(?:\.min)?\.css$'),
    ('MathJax', r'(?:^|/)mathjax(?:\.min)?\.js$'),
    ('MathJax', r'(?:^|/)(?:tex|mml)-[a-z-]*(?:chtml|svg)[a-z-]*(?:\.min)?\.js$'),
    ('MathJax', r'(?:^|/)mathjax/'),
)
# Licence texts that an entry points to: anything under a LICENSES/ folder, and `name.LICENSE` files next to a vendored file.
LICENCE_REFERENCE = re.compile(r'(?<![\w./-])((?:[\w.+-]+/)*(?:LICENSES/[\w.+-]*[\w+-]|[\w.+-]+\.LICENSE))(?![\w/+-])')
# A heading is a line underlined by a line of dashes or equals signs.
UNDERLINE = re.compile(r'^\s*(?:-{3,}|={3,})\s*$')


def files_of(archive):
    """The file paths of a ZIP (folders left out)."""
    return {name for name in archive.namelist() if not name.endswith('/')}


def is_notice(path):
    return PurePosixPath(path).name.upper().startswith('NOTICE') or (path.startswith(PACKAGE_NOTICES) and path.upper().endswith('NOTICE.TXT'))


def extension_of(path):
    """`_extensions/<name>/` for a path inside an extension folder, else None."""
    parts = PurePosixPath(path).parts
    return '/'.join(parts[:2]) + '/' if len(parts) > 2 and parts[0] == '_extensions' else None


def sections(text):
    """{heading: [lines]} of a NOTICE whose headings are underlined (the heading text without its number)."""
    lines = text.splitlines()
    found, heading, body = {}, None, []
    index = 0
    while index < len(lines):
        if index + 1 < len(lines) and lines[index].strip() and UNDERLINE.match(lines[index + 1]):
            if heading is not None:
                found[heading] = body
            heading, body = re.sub(r'^\d+\.\s*', '', lines[index].strip()), []
            index += 2
            continue
        if heading is not None:
            body.append(lines[index])
        index += 1
    if heading is not None:
        found[heading] = body
    return found


def entries(body):
    """[(the listed file, the lines of its details)] of a section: an entry starts at a line that is not indented."""
    found = []
    for line in body:
        if not line.strip():
            continue
        if not line[0].isspace():
            found.append((line.strip(), []))
        elif found:
            found[-1][1].append(line)
    return found


def resolve(reference, folder):
    """The ZIP path of a path that a NOTICE names: from the ZIP's root when it starts with _extensions/, else from the
    folder of the NOTICE."""
    reference = reference.rstrip('.,;:)')
    if reference.startswith('_extensions/'):
        return reference
    return str(PurePosixPath(folder) / reference) if folder else reference


def check_vendored_sections(files, read):
    """Check (a). Returns (problems, number of sections found, number of entries checked)."""
    problems, found, checked = [], 0, 0
    for notice in sorted(path for path in files if is_notice(path) and extension_of(path) and not path.startswith(PACKAGE_NOTICES)):
        body = sections(read(notice)).get(SECTION)
        if body is None:
            continue
        found += 1
        folder = str(PurePosixPath(notice).parent)
        for subject, details in entries(body):
            checked += 1
            listed = resolve(subject.split()[0], folder)
            if listed not in files:
                problems.append(f'{notice}: "{subject}" is listed under "{SECTION}", but the ZIP has no {listed}')
            texts = []
            for line in [subject, *details]:
                texts.extend(LICENCE_REFERENCE.findall(line))
            if not texts:
                problems.append(f'{notice}: "{subject}" names no licence text (a path under LICENSES/ or a *.LICENSE file)')
            for text in texts:
                path = resolve(text, folder)
                if path not in files:
                    problems.append(f'{notice}: the licence text {text} of "{subject}" is not in the ZIP ({path})')
    return problems, found, checked


def named(name, text):
    """Whether a NOTICE names a file: its file name as a word of the text (a path that ends in it counts; case ignored)."""
    return re.search(r'(?<![\w.-])' + re.escape(name) + r'(?![\w-]|\.\w)', text, re.IGNORECASE) is not None


def own_notices(extension, files):
    """The NOTICEs that an extension folder ships itself, anywhere inside it (the package's licenses/ folder left out)."""
    return [notice for notice in files if notice.startswith(extension) and is_notice(notice) and not notice.startswith(PACKAGE_NOTICES)]


def covering_notices(path, files):
    """The NOTICEs that cover a file: those in its folder or a folder above it inside its extension, and the package's
    only when the extension folder ships no NOTICE of its own."""
    extension = extension_of(path)
    chain = []
    if extension:
        folder = PurePosixPath(path).parent
        while str(folder) + '/' != extension and len(folder.parts) > 2:
            chain.append(folder)
            folder = folder.parent
        chain.append(folder)
    near = [notice for notice in sorted(files) if is_notice(notice) and PurePosixPath(notice).parent in chain and not notice.startswith(PACKAGE_NOTICES)]
    if extension and own_notices(extension, files):
        return near
    return near + sorted(notice for notice in files if notice.startswith(PACKAGE_NOTICES) and is_notice(notice))


def names_file(notice, path, read):
    """Whether a NOTICE names a file: as an entry of its "Vendored and derived files" section when it has one, else
    anywhere in its text."""
    body = sections(read(notice)).get(SECTION) if not notice.startswith(PACKAGE_NOTICES) else None
    if body is None:
        return named(PurePosixPath(path).name, read(notice))
    folder = str(PurePosixPath(notice).parent)
    return any(resolve(subject.split()[0], folder) == path for subject, _ in entries(body))


def check_known_vendored(files, read):
    """Check (b). Returns (problems, [(what, path)] of the known vendored files found)."""
    problems, seen = [], []
    for path in sorted(files):
        if not path.startswith('_extensions/') or is_notice(path):
            continue
        what = next((label for label, pattern in KNOWN_VENDORED if re.search(pattern, path, re.IGNORECASE)), None)
        if what is None:
            continue
        seen.append((what, path))
        notices = covering_notices(path, files)
        if not any(names_file(notice, path, read) for notice in notices):
            extension = extension_of(path)
            where = (', '.join(notices) if notices else
                     f'{extension} ships a NOTICE, but none in this file\'s folder or above it' if extension and own_notices(extension, files)
                     else 'the ZIP has none for it')
            problems.append(f'{path} ({what}) is not named in any NOTICE that ships with it ({where})')
    return problems, seen


def check(archive_path):
    """(problems, summary lines) for a package ZIP."""
    with zipfile.ZipFile(archive_path) as archive:
        files = files_of(archive)
        cache = {}

        def read(name):
            if name not in cache:
                cache[name] = archive.read(name).decode('utf-8', errors='replace')
            return cache[name]

        problems, sections_found, checked = check_vendored_sections(files, read)
        if not sections_found:
            problems.append(f'No NOTICE in the ZIP has a "{SECTION}" section, so nothing was checked against its licence texts')
        known_problems, seen = check_known_vendored(files, read)
        problems.extend(known_problems)
        # A course ZIP may also include one or more staged Maxima packages.
        for marker in sorted(files):
            if not marker.endswith('/release-manifest.json'):
                continue
            folder = marker.rsplit('/', 1)[0] + '/'
            if folder + 'package.json' not in files:
                continue
            for notice in ('LICENSES/ECL-LICENSE.txt', 'LICENSES/LGPL-2.1-or-later.txt',
                           'LICENSES/Maxima-COPYING.txt', 'LICENSES/GPL-2.0-only.txt',
                           'LICENSES/GPL-3.0-or-later.txt', 'BUILD-NOTICES.md', 'SOURCE-OFFER.txt'):
                name = folder + notice
                if name not in files or not read(name).strip():
                    problems.append(f'Missing or empty STACK runtime notice: {name}')
    summary = [f'{checked} listed file(s) in {sections_found} "{SECTION}" section(s)',
               f'{len(seen)} known vendored file(s): ' + (', '.join(f'{path} ({what})' for what, path in seen) or 'none')]
    return problems, summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('archive', help='the package ZIP, for example .feedback-workspace/ctm-assessment.zip')
    args = parser.parse_args(argv)
    problems, summary = check(args.archive)
    for line in summary:
        print('Checked ' + line)
    for problem in problems:
        print('::error title=Licence notice in the package ZIP::' + problem)
    if problems:
        return 1
    print('Every listed vendored file has its licence text in the ZIP, and every known vendored file is named in a NOTICE.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
