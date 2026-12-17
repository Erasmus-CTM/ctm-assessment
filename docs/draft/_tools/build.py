#!/usr/bin/env python3
"""Build the documentation from this checkout.

    python docs/draft/_tools/build.py [--profile draft] [--review-refs JSON] [--skip-install | --install-only]

1. Installs the CTM Assessment package, built from this same commit, into docs/draft
   with scripts/install-project.py. The documentation uses the package itself: there
   are no copies of its code. `--review-refs` (or CTM_REVIEW_REFS) names component commits
   for a coordinated review, as in every other workflow.
2. Writes the generated reference pages (_tools/generate.py).
3. Renders the site with Quarto into docs/draft/_site. With --profile (the published site), the pages
   load the Maxima runtime from one shared folder, /ctm-assessment/runtime/maxima-<hash>/, named by the content of the staged package
   (the first 16 hex digits of the SHA-256 of its package.json). The name goes into a generated profile, _quarto-runtime.yml.
4. Stops with an error on any warning of the CTM filters, except the ones that
   _tools/allowed-warnings.yml names (page and text).
5. Writes llms.txt, llms-full.txt and a plain Markdown copy of every page into the site (_tools/llms.py).
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
ROOT = PROJECT.parent.parent
sys.path.insert(0, str(HERE))
import llms  # noqa: E402
SITE_PATH = '/ctm-assessment/'  # where the site is served (the project site of the repository)
RUNTIME_PROFILE = PROJECT / '_quarto-runtime.yml'  # written by this script, never committed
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


def runtime_package():
    """The staged Maxima package the pages are built against (CTM_STACK_NATIVE_PACKAGE, else docs/draft/_ctm-stack-native), or None."""
    named = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
    folder = Path(named) if named else PROJECT / '_ctm-stack-native'
    return folder if (folder / 'package.json').is_file() else None


def runtime_name(package):
    """The name of the shared runtime folder: maxima-<first 16 hex digits of the SHA-256 of package.json>.

    The hash is the one that ctm-stack's native/runtime-resources.py reports as packageHash and that every page carries,
    and tools/ci/assemble-pages.py names the published folder the same way, so a page and its runtime always match."""
    return 'maxima-' + hashlib.sha256((Path(package) / 'package.json').read_bytes()).hexdigest()[:16]


def write_runtime_profile(package):
    """Write _quarto-runtime.yml (profile `runtime`): stack: runtime-url for the shared folder. Returns the url, or None without a package."""
    if package is None:
        RUNTIME_PROFILE.unlink(missing_ok=True)
        return None
    url = '%sruntime/%s/' % (SITE_PATH, runtime_name(package))
    RUNTIME_PROFILE.write_text('# Written by _tools/build.py from the staged Maxima package. Not committed.\nstack:\n  runtime-url: %s\n' % url, encoding='utf-8')
    return url


INCLUDE = re.compile(r'_generated/([A-Za-z0-9_.-]+\.md)')
PLACEHOLDER = '<!-- Placeholder: _tools/generate.py writes the real table after the install. -->'


def write_placeholders(project=None):
    """Create a placeholder (an HTML comment) for every generated page that a page includes and that does not exist yet.

    `quarto add` (run by install-project.py) reads the pages of the project, and it fails on an include that is missing.
    _generated/ is not committed and generate.py writes it only after the install, so a clean checkout needs these first.
    generate.py then replaces them. Returns the names it created."""
    project = Path(project or PROJECT)
    out = project / '_generated'
    made = []
    for page in sorted(p for pattern in ('*.qmd', '*.md') for p in project.rglob(pattern)):
        if {'_site', '_extensions', '.private-extensions', '_generated'} & set(page.relative_to(project).parts):
            continue
        for name in INCLUDE.findall(page.read_text(encoding='utf-8')):
            target = out / name
            if not target.exists():
                out.mkdir(exist_ok=True)
                target.write_text(PLACEHOLDER + '\n', encoding='utf-8')
                made.append(name)
    return made


def leftover_placeholders(project=None):
    """Generated pages that still hold a placeholder after generate.py ran (none may be published)."""
    out = Path(project or PROJECT) / '_generated'
    return sorted(path.name for path in out.glob('*.md') if PLACEHOLDER in path.read_text(encoding='utf-8')) if out.is_dir() else []


def run(command, **kwargs):
    print('$', ' '.join(map(str, command)), flush=True)
    return subprocess.run([str(part) for part in command], **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--profile', choices=['draft'], help='the Quarto profile (default: none, for a local build)')
    parser.add_argument('--review-refs', default=os.environ.get('CTM_REVIEW_REFS', '{}'))
    parser.add_argument('--skip-install', action='store_true', help='keep the package already installed in docs/draft')
    parser.add_argument('--install-only', action='store_true', help='install the package and stop (the workflow stages the Maxima runtime next)')
    parser.add_argument('--workspace', type=Path, help='build folder of the package (default: inside docs/draft/.private-extensions)')
    args = parser.parse_args()

    if not args.skip_install:
        write_placeholders()
        command = [sys.executable, ROOT / 'scripts' / 'install-project.py', '--project', PROJECT, '--review-refs', args.review_refs]
        if args.workspace:
            command += ['--workspace', args.workspace]
        if run(command).returncode:
            return 1
    if args.install_only:
        return 0
    if run([sys.executable, HERE / 'generate.py', '--project', PROJECT]).returncode:
        return 1
    left = leftover_placeholders()
    if left:
        print('generate.py left placeholders in _generated/: ' + ', '.join(left), file=sys.stderr)
        return 1
    profiles = [args.profile] if args.profile else []
    if args.profile:  # the published site loads one shared runtime; a local build copies it into the site
        url = write_runtime_profile(runtime_package())
        if url:
            profiles.append('runtime')
            print('Maxima runtime shared at %s' % url)
        else:
            print('No staged Maxima package: pages that need the runtime will not work (stage it with ctm-stack/stage-native.py).')
    else:
        RUNTIME_PROFILE.unlink(missing_ok=True)
    command = ['quarto', 'render', PROJECT] + (['--profile', ','.join(profiles)] if profiles else [])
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
    try:
        names = llms.write(PROJECT, PROJECT / '_site')
    except llms.LlmsError as error:
        print('::error::llms.txt: %s' % error, file=sys.stderr)
        return 1
    print('Wrote llms.txt, llms-full.txt and %d Markdown pages into docs/draft/_site.' % len(names))
    print('Built docs/draft/_site with no unexpected warnings.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
