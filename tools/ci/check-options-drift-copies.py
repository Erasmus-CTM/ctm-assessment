#!/usr/bin/env python3
"""Check that the five copies of options_drift.py are byte for byte the same.

Every component keeps the checker of its options.yml in scripts/options_drift.py (ctm-libs, math-exercise, py-exercise and
ctm-stack), because a component is installed on its own and cannot import it from another repository; this repository keeps
the one that the documentation build uses in docs/draft/_tools/options_drift.py. They have to stay identical: a fix in one
that is not made in the others means that a component's tests accept an options.yml that another component's would reject.

The component copies are read at the commits that integration/feedback/repos.json pins (the commits the package ships), by a
shallow fetch from GitHub; this repository's copy is read from the working tree. Exit 1 when two copies differ, or when one
cannot be read.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPONENTS = ('ctm-libs', 'math-exercise', 'py-exercise', 'ctm-stack')
COMPONENT_PATH = 'scripts/options_drift.py'
LOCAL = ('ctm-assessment', 'docs/draft/_tools/options_drift.py')


def fetch(repository, commit, path, workdir):
    """The bytes of a file at a commit of a GitHub repository, or None when they cannot be read."""
    folder = Path(workdir) / repository.replace('/', '-')
    git = ['git', '-C', str(folder)]
    try:
        subprocess.run(['git', 'init', '-q', str(folder)], check=True)
        subprocess.run(git + ['fetch', '-q', '--depth=1', '--filter=blob:none', f'https://github.com/{repository}.git', commit],
                       check=True, timeout=300)
        shown = subprocess.run(git + ['show', f'{commit}:{path}'], capture_output=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return shown.stdout if shown.returncode == 0 and shown.stdout else None


def collect(packaged, reader, root=ROOT):
    """{copy name: bytes or None} for the four pinned component copies and this repository's."""
    found = {}
    for name in COMPONENTS:
        entry = packaged.get(name) or {}
        found[name] = reader(entry['repository'], entry['commit'], COMPONENT_PATH) if entry.get('commit') else None
    local = Path(root) / LOCAL[1]
    found[LOCAL[0]] = local.read_bytes() if local.is_file() else None
    return found


def problems(found):
    """Messages for the copies that cannot be read, and for those that differ from the majority.

    The copy that most of the five share is the reference (a tie goes to the first of them in the order of `found`), so the
    message names the copies that differ and not the one that happens to be listed first."""
    messages = [f'{name}: the copy cannot be read' for name, data in found.items() if data is None]
    digests = {name: hashlib.sha256(data).hexdigest() for name, data in found.items() if data is not None}
    if len(set(digests.values())) > 1:
        counts = {}
        for digest in digests.values():
            counts[digest] = counts.get(digest, 0) + 1
        majority = max(counts, key=lambda digest: (counts[digest], -list(digests.values()).index(digest)))
        sharing = [name for name, digest in digests.items() if digest == majority]
        for name, digest in digests.items():
            if digest != majority:
                messages.append(f'{name}: options_drift.py differs from the copy of {", ".join(sharing)} ({digest[:12]} against {majority[:12]})')
    return messages


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--repos', default=ROOT / 'integration' / 'feedback' / 'repos.json', type=Path)
    args = parser.parse_args(argv)
    packaged = json.loads(args.repos.read_text())['repositories']
    with tempfile.TemporaryDirectory(prefix='ctm-drift-') as workdir:
        found = collect(packaged, lambda repository, commit, path: fetch(repository, commit, path, workdir))
    messages = problems(found)
    for message in messages:
        print('::error title=options_drift.py copies differ::' + message)
    if not messages:
        print('The five copies of options_drift.py are identical (%s).' % ', '.join(found))
    return 1 if messages else 0


if __name__ == '__main__':
    sys.exit(main())
