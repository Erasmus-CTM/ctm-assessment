#!/usr/bin/env python3
"""Report component CI pins that differ from the package's repos.json.

A component's own CI builds against its Erasmus-CTM dependencies at the
current `main` and logs the commits it resolved, so it names no commit for
them: a component with no pin file, or whose pin file names `main` (or any
other branch or tag, not a 40-digit commit), is not compared and is never an
error. A component that still pins a commit (older component versions, and
pyodide-interaktiv's .github/ctm-libs-source.json) is compared: the pin files
(.github/pins.json, tests/pins.json) are read at the component's pinned
commit, and every package dependency that they pin to a commit other than the
one in integration/feedback/repos.json is reported, because that component's
green CI tested a combination the package does not ship. ctm-assessment pins
name the umbrella's tooling, not part of the package, and are not compared.

Warnings only (exit 0); --strict exits 1 on a difference. Needs git and
network access to GitHub.

--heads also compares each Erasmus-CTM component's pin with the head of the
branch that repos.json names for it (main; for pyodide-interaktiv the
documented integration branch). A pin that is not that head means the package
ships a component older than its reviewed branch, which is how a published
package once kept a ctm-stack without its security fixes. --require-heads
(implies --heads) exits 1 on such a pin or when a head cannot be read: it is
the check that release.yml runs before it builds the package that is published,
and that the `heads` job of the nightly track-components.yml runs (a failed
scheduled run is how the owner learns that a pin is behind). The everyday
publication of the examples site does not run it. A
component that has to stay behind its head for a recorded reason carries
`"lags-head": {"head": "<the head commit that was reviewed>", "reason": "..."}` in
repos.json. The exception holds only while the live head of the branch is that
recorded commit: a later commit on the branch (a security fix, say) makes the
check fail until the pin moves or the exception is renewed for the new head. An
excused lag is reported on every run and does not fail. The reason must be
non-empty text. The check does not trust the branch named in the file it checks:
every Erasmus-CTM component must name `main`, except the components in
INTEGRATION_BRANCHES, and the owner is compared without regard to case.
Repositories of other owners (JSXGraph) are pinned by their own reviewed lock and
are not compared.
"""
import argparse
import json
import os
import subprocess
import sys
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN_FILES = ('.github/pins.json', 'tests/pins.json')
# A pin is a commit when it is a full SHA; `main` or another branch name is "follow the current branch".
COMMIT = re.compile(r'[0-9a-f]{40}')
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
        if not isinstance(commit, str) or not COMMIT.fullmatch(commit):
            continue  # `main` (or another ref): the component tests against the current branch, nothing to compare
        if commit != expected:
            result.append((component, path, name, commit, expected))
    return result


OWNER = 'Erasmus-CTM/'
# The branch each Erasmus-CTM component is compared with: main, except where its
# documented integration branch is another. Kept here, not read from the file that is checked.
INTEGRATION_BRANCHES = {'pyodide-interaktiv': 'feature/shared-feedback-integration'}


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


def recorded_lag(entry, head):
    """The reason of a `lags-head` exception that holds for this live head, else None.

    The exception is {"head": "<commit>", "reason": "<text>"}; it excuses the lag only while the branch
    head is exactly the recorded commit, so any later commit on the branch fails the check again."""
    lag = entry.get('lags-head')
    if not isinstance(lag, dict) or not isinstance(head, str) or not head:
        return None
    reason, recorded = lag.get('reason'), lag.get('head')
    if isinstance(reason, str) and reason.strip() and isinstance(recorded, str) and recorded == head:
        return reason.strip()
    return None


def behind_heads(packaged, head_of=None):
    """([(component, branch, pinned commit, head or None)], [(component, pinned, head, reason)]).

    The first list: every Erasmus-CTM component whose pin is not the head of its branch (head None: the
    branch could not be read, which counts as not verified) and every component whose entry names a branch
    other than the one this script expects (branch `main`, or the one in INTEGRATION_BRANCHES); the branch
    compared is always the expected one. The second: components behind their head that carry a `lags-head`
    exception recorded for exactly that head; they are reported, never failed."""
    head_of = head_of or branch_head
    behind, allowed = [], []
    for name, entry in sorted(packaged.items()):
        if name == 'ctm-assessment' or not entry.get('commit') or not str(entry.get('repository', '')).lower().startswith(OWNER.lower()):
            continue
        branch = INTEGRATION_BRANCHES.get(name, 'main')
        if entry.get('branch') != branch:
            behind.append((name, branch, entry['commit'], None,
                           f'repos.json names the branch {entry.get("branch")!r}, not {branch}; the pin is not verified'))
            continue
        repository = OWNER + entry['repository'][len(OWNER):]
        head = head_of(repository, branch)
        if head == entry['commit']:
            continue
        reason = recorded_lag(entry, head)
        if reason is not None:
            allowed.append((name, entry['commit'], head, reason))
        else:
            lag = entry.get('lags-head')
            if head is not None and isinstance(lag, dict) and isinstance(lag.get('head'), str) and lag['head'] != head:
                behind.append((name, branch, entry['commit'], head,
                               f'the lags-head exception is recorded for the head {lag["head"][:12]}, but the head of {branch} is now {head[:12]}'))
            else:
                behind.append((name, branch, entry['commit'], head))
    return behind, allowed


def head_line(name, branch, pinned, head, note=''):
    if note:
        return f'{name} pins {pinned[:12]}: {note}'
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
