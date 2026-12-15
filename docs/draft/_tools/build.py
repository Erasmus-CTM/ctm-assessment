#!/usr/bin/env python3
"""Build the documentation from this checkout.

    python docs/draft/_tools/build.py [--profile draft|preview] [--review-refs JSON] [--skip-install | --install-only]

1. Installs the CTM Assessment package, built from this same commit, into docs/draft
   with scripts/install-project.py. The documentation uses the package itself: there
   are no copies of its code. `--review-refs` (or CTM_REVIEW_REFS) names component commits
   for a coordinated review, as in every other workflow.
2. Writes the generated reference pages (_tools/generate.py).
3. Renders the site with Quarto into docs/draft/_site.
4. Stops with an error on any warning of the CTM filters, except the ones that
   _tools/allowed-warnings.yml names (page and text).
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
ROOT = PROJECT.parent.parent
ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')
PAGE = re.compile(r'^\[\s*\d+/\d+\]\s+(?P<page>\S+)')
WARNING = re.compile(r'^(?:WARN(?:ING)?:?|\(W\)|\[WARNING\])\s*(?P<text>.*)$')


def parse_warnings(log):
    """(page, message) for every warning line of a Quarto render log. A warning belongs to the page rendered last."""
    found, page, last = [], None, None
    for raw in ANSI.sub('', log).splitlines():
        line = raw.strip()
        seen = PAGE.match(line)
        if seen:
            page, last = seen.group('page'), None
            continue
        warned = WARNING.match(line)
        if warned:
            last = [page, warned.group('text')]
            found.append(last)
        elif last is not None and raw.startswith((' ', '\t')) and line:
            last[1] += ' ' + line  # a warning can run over several lines
        else:
            last = None
    return [(page, text) for page, text in found]


def unallowed(warnings, allowed):
    """The warnings that no entry of allowed-warnings.yml covers."""
    def covered(page, text):
        return any(entry['page'] == page and entry['contains'] in text for entry in allowed)
    return [(page, text) for page, text in warnings if not covered(page, text)]


def load_allowed(path=HERE / 'allowed-warnings.yml'):
    entries = (yaml.safe_load(Path(path).read_text(encoding='utf-8')) or {}).get('allowed') or []
    for entry in entries:
        if not {'page', 'contains', 'reason'} <= set(entry):
            raise SystemExit('allowed-warnings.yml: every entry needs page, contains and reason')
    return entries


def run(command, **kwargs):
    print('$', ' '.join(map(str, command)), flush=True)
    return subprocess.run([str(part) for part in command], **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--profile', choices=['draft', 'preview'], help='the Quarto profile (default: none, for a local build)')
    parser.add_argument('--review-refs', default=os.environ.get('CTM_REVIEW_REFS', '{}'))
    parser.add_argument('--skip-install', action='store_true', help='keep the package already installed in docs/draft')
    parser.add_argument('--install-only', action='store_true', help='install the package and stop (the workflow stages the Maxima runtime next)')
    parser.add_argument('--workspace', type=Path, help='build folder of the package (default: inside docs/draft/.private-extensions)')
    args = parser.parse_args()

    if not args.skip_install:
        command = [sys.executable, ROOT / 'scripts' / 'install-project.py', '--project', PROJECT, '--review-refs', args.review_refs]
        if args.workspace:
            command += ['--workspace', args.workspace]
        if run(command).returncode:
            return 1
    if args.install_only:
        return 0
    if run([sys.executable, HERE / 'generate.py', '--project', PROJECT]).returncode:
        return 1
    command = ['quarto', 'render', PROJECT] + (['--profile', args.profile] if args.profile else [])
    done = run(command, capture_output=True, text=True)
    sys.stdout.write(done.stdout)
    sys.stderr.write(done.stderr)
    if done.returncode:
        print('The render failed.', file=sys.stderr)
        return 1
    bad = unallowed(parse_warnings(done.stdout + '\n' + done.stderr), load_allowed())
    for page, text in bad:
        print('::error::%s: %s' % (page or 'the project', text), file=sys.stderr)
    if bad:
        print('%d warning(s) from the CTM filters. Fix them, or (for a page whose job is to show one) name it in _tools/allowed-warnings.yml.' % len(bad), file=sys.stderr)
        return 1
    print('Built docs/draft/_site with no unexpected warnings.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
