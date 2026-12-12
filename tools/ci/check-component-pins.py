#!/usr/bin/env python3
"""Report component CI pins that differ from the package's repos.json.

Each component's own CI builds against the dependency commits in its pin
files (.github/pins.json, tests/pins.json, pyodide-interaktiv's
.github/ctm-libs-source.json). The package ships the commits in
integration/feedback/repos.json. Where the two differ, a component's green CI
tested a combination the package does not ship. This script reads the pin
files at each component's pinned commit and reports every package dependency
that differs. ctm-assessment pins name the umbrella's tooling, not part of the
package, and are not compared.

Warnings only (exit 0); --strict exits 1 on a difference. Needs git and
network access to GitHub.

--heads also compares each Erasmus-CTM component's pin with the head of the
branch that repos.json names for it (main; for pyodide-interaktiv the
documented integration branch). A pin that is not that head means the package
ships a component older than its reviewed branch, which is how a published
package once kept a ctm-stack without its security fixes. --require-heads
(implies --heads) exits 1 on such a pin or when a head cannot be read: it is
the check that the publish job of examples-pages.yml runs before it builds the
package that is published. A component that is behind its head by a recorded
decision carries a `lags-head` reason in repos.json (for example, the AC-approved
P13 lock names an older commit); that is reported on every run and does not fail.
Repositories of other owners (JSXGraph) are pinned by their own reviewed lock and
are not compared.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN_FILES = ('.github/pins.json', 'tests/pins.json')
# A record of one commit, not a map of dependencies.
SINGLE_FILES = {'.github/ctm-libs-source.json': 'ctm-libs'}


def pins_in(files):
    """{dependency: commit} from the pin files' texts ({path: text})."""
    found = {}
    for path, text in files.items():
        data = json.loads(text)
        if path in SINGLE_FILES:
            found[(SINGLE_FILES[path], path)] = data['commit']
            continue
        for name, entry in data.items():
            if isinstance(entry, dict) and 'commit' in entry:
                found[(name, path)] = entry['commit']
    return found


def differences(packaged, component, files):
    """[(component, file, dependency, its pin, the package's)] for every
    package dependency that the component's pin files name differently."""
    result = []
    for (name, path), commit in sorted(pins_in(files).items()):
        expected = packaged.get(name, {}).get('commit')
        if name == 'ctm-assessment' or not expected:
            continue
        if commit != expected:
            result.append((component, path, name, commit, expected))
    return result


OWNER = 'Erasmus-CTM/'


def branch_head(repository, branch):
    """The commit at the head of a branch on GitHub, or None when it cannot be read."""
    try:
        shown = subprocess.run(['git', 'ls-remote', f'https://github.com/{repository}.git', f'refs/heads/{branch}'],
                               capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    fields = shown.stdout.split()
    if shown.returncode != 0 or len(fields) != 2 or fields[1] != f'refs/heads/{branch}':
        return None
    return fields[0]


def behind_heads(packaged, head_of=None):
    """([(component, branch, pinned commit, head or None)], [(component, pinned, head, reason)]).

    The first list: every Erasmus-CTM component whose pin is not the head of its branch (head None: the
    branch could not be read, which counts as not verified). The second: components that are behind their
    head and carry a `lags-head` reason in repos.json; they are reported, never failed, because the
    reason is a recorded decision (for example the AC-approved P13 lock names an older commit)."""
    head_of = head_of or branch_head
    behind, allowed = [], []
    for name, entry in sorted(packaged.items()):
        if name == 'ctm-assessment' or not entry.get('commit') or not entry['repository'].startswith(OWNER):
            continue
        head = head_of(entry['repository'], entry['branch'])
        if head == entry['commit']:
            continue
        reason = entry.get('lags-head')
        if head is not None and isinstance(reason, str) and reason.strip():
            allowed.append((name, entry['commit'], head, reason.strip()))
        else:
            behind.append((name, entry['branch'], entry['commit'], head))
    return behind, allowed


def head_line(name, branch, pinned, head):
    if head is None:
        return f'{name}: the head of {branch} could not be read; the pin {pinned[:12]} is not verified'
    return f'{name} pins {pinned[:12]}; the head of {branch} is {head[:12]}'


def read_files(repository, commit, workdir):
    folder = Path(workdir) / repository.replace('/', '-')
    git = ['git', '-C', str(folder)]
    subprocess.run(['git', 'init', '-q', str(folder)], check=True)
    subprocess.run(git + ['fetch', '-q', '--depth=1', '--filter=blob:none',
                          f'https://github.com/{repository}.git', commit], check=True)
    files = {}
    for path in PIN_FILES + tuple(SINGLE_FILES):
        shown = subprocess.run(git + ['show', f'{commit}:{path}'], capture_output=True, text=True)
        if shown.returncode == 0:
            files[path] = shown.stdout
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--repos', default=ROOT / 'integration' / 'feedback' / 'repos.json', type=Path)
    parser.add_argument('--strict', action='store_true', help='exit 1 when a component CI pin differs from repos.json')
    parser.add_argument('--heads', action='store_true', help='also report a pin that is not the head of its branch (warnings)')
    parser.add_argument('--require-heads', action='store_true', help='--heads, and exit 1 on such a pin or an unreadable head')
    args = parser.parse_args(argv)
    packaged = json.loads(args.repos.read_text())['repositories']
    found = []
    with tempfile.TemporaryDirectory(prefix='ctm-pins-') as workdir:
        for name, entry in packaged.items():
            if name == 'ctm-assessment' or not entry.get('commit'):
                continue
            files = read_files(entry['repository'], entry['commit'], workdir)
            found += differences(packaged, name, files)
    lines = [f'{component} {path} pins {dependency} {commit[:12]}; the package ships {expected[:12]}'
             for component, path, dependency, commit, expected in found]
    for line in lines:
        print('::warning title=Component pin differs from repos.json::' + line)
    summary = ['## Component CI pins against repos.json', ''] + ([f'- {line}' for line in lines] or ['Every component CI pin equals the package.'])
    stale = []
    if args.heads or args.require_heads:
        stale, allowed = behind_heads(packaged)
        marker = '::error' if args.require_heads else '::warning'
        for item in stale:
            print(f'{marker} title=Shipped component is not the head of its branch::' + head_line(*item))
        for name, pinned, head, reason in allowed:
            print(f'::warning title=Shipped component is behind its branch head (recorded in repos.json)::{name} pins {pinned[:12]}; the head is {head[:12]}: {reason}')
        summary += ['', '## Shipped components against the heads of their branches', ''] \
            + ([f'- {head_line(*item)}' for item in stale]
               + [f'- {name} pins {pinned[:12]}, behind the head {head[:12]} by decision (`lags-head`): {reason}' for name, pinned, head, reason in allowed]
               or ['Every Erasmus-CTM component pin is the head of its branch.'])
    summary = '\n'.join(summary)
    print(summary)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as out:
            out.write(summary + '\n')
    return 1 if (args.strict and found) or (args.require_heads and stale) else 0


if __name__ == '__main__':
    sys.exit(main())
