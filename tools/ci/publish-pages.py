#!/usr/bin/env python3
"""Write one part of the gh-pages branch, and nothing else.

Three workflows write to gh-pages. Each one owns one part and never touches the others:

    root      the examples site and the install files (examples-pages.yml)
    docs      /docs/ (docs-draft.yml, push to main)
    preview   /preview/pr-N/ (docs-draft.yml, same-repository pull requests)
    runtime   /runtime/maxima-runtime-v4/, one copy of the browser Maxima for the documentation pages

Usage:
    publish-pages.py --remote URL [--workdir DIR] root    --source DIR
    publish-pages.py --remote URL docs    --source DIR
    publish-pages.py --remote URL preview --source DIR --pr N
    publish-pages.py --remote URL preview --pr N --delete
    publish-pages.py --remote URL runtime --source DIR --name maxima-runtime-v4   (only if the copy is absent)

Rules, all checked by tests/test_publish_pages.py:
  * Normal pushes only: no force, no amend, no rebase, no history rewrite. When the push is refused because
    another writer was faster, the clone is brought to the branch's new tip and the same work is done again.
  * Only `root` may create the branch, and it writes the marker `.ctm-gh-pages` that says the branch holds the
    full examples site. The other parts refuse to write until the marker is there.
  * `root` replaces everything except the parts owned by others (docs/, preview/, runtime/, .git, the marker).
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BRANCH = 'gh-pages'
MARKER = '.ctm-gh-pages'
OWNED_ELSEWHERE = {'docs', 'preview', 'runtime', '.git', MARKER, '.nojekyll'}
ATTEMPTS = 6


def git(cwd, *args, check=True, capture=False):
    done = subprocess.run(['git', *args], cwd=cwd, check=False, text=True, capture_output=capture)
    if check and done.returncode:
        raise SystemExit('git %s failed (%d)%s' % (' '.join(args), done.returncode, ('\n' + done.stderr) if capture else ''))
    return done


def clear(folder):
    if folder.is_dir():
        shutil.rmtree(folder)


def mirror(source, target, keep=()):
    """Make target hold exactly source, leaving the names in keep alone."""
    target.mkdir(parents=True, exist_ok=True)
    for entry in list(target.iterdir()):
        if entry.name in keep:
            continue
        shutil.rmtree(entry) if entry.is_dir() and not entry.is_symlink() else entry.unlink()
    for entry in source.iterdir():
        if entry.name in keep:
            raise SystemExit('the source holds %s, which another writer owns' % entry.name)
        if entry.is_dir():
            shutil.copytree(entry, target / entry.name, symlinks=False)
        else:
            shutil.copy2(entry, target / entry.name)


def remote_has_branch(remote, cwd):
    done = git(cwd, 'ls-remote', '--heads', remote, BRANCH, capture=True)
    return bool(done.stdout.strip())


def apply(args, tree):
    part = args.part
    if part == 'root':
        mirror(Path(args.source), tree, keep=OWNED_ELSEWHERE)
        (tree / MARKER).write_text('The examples site and the install files in this branch are written by examples-pages.yml.\n', encoding='utf-8')
        (tree / '.nojekyll').write_text('', encoding='utf-8')
        return 'Publish the examples site'
    if not (tree / MARKER).exists():
        raise SystemExit('gh-pages has no %s marker: the examples workflow has not written the full site yet, so this part is not published.' % MARKER)
    if part == 'docs':
        mirror(Path(args.source), tree / 'docs')
        return 'Publish the draft documentation'
    if part == 'preview':
        if not args.pr.isdigit():
            raise SystemExit('--pr must be a number')
        target = tree / 'preview' / ('pr-%s' % args.pr)
        if args.delete:
            if not target.exists():
                return None
            clear(target)
            return 'Remove the preview of pull request %s' % args.pr
        mirror(Path(args.source), target)
        return 'Publish the preview of pull request %s' % args.pr
    if part == 'runtime':
        target = tree / 'runtime' / args.name
        if target.exists():
            return None
        mirror(Path(args.source), target)
        return 'Add the shared runtime %s' % args.name
    raise SystemExit('unknown part ' + part)


def run(args):
    work = Path(args.workdir or tempfile.mkdtemp(prefix='ctm-gh-pages-'))
    tree = work / 'tree'
    for attempt in range(1, ATTEMPTS + 1):
        clear(tree)
        tree.mkdir(parents=True)
        git(tree, 'init', '-q')
        git(tree, 'remote', 'add', 'origin', args.remote)
        exists = remote_has_branch(args.remote, tree)
        if exists:
            git(tree, 'fetch', '-q', 'origin', BRANCH)
            git(tree, 'checkout', '-q', '-B', BRANCH, 'FETCH_HEAD')
        elif args.part == 'root':
            git(tree, 'checkout', '-q', '--orphan', BRANCH)
        else:
            raise SystemExit('gh-pages does not exist yet: only the examples workflow creates it. Nothing was published.')
        message = apply(args, tree)
        if message is None:
            print('Nothing to do.')
            return 0
        git(tree, 'add', '-A')
        if exists and not git(tree, 'status', '--porcelain', capture=True).stdout.strip():
            print('No change: gh-pages already has this content.')
            return 0
        git(tree, '-c', 'user.name=github-actions[bot]', '-c', 'user.email=41898282+github-actions[bot]@users.noreply.github.com',
            'commit', '-q', '-m', message + '\n\nWritten by ' + os.environ.get('GITHUB_WORKFLOW', 'publish-pages.py') + ' (' + os.environ.get('GITHUB_SHA', 'local') + ').')
        pushed = git(tree, 'push', '-q', 'origin', 'HEAD:refs/heads/' + BRANCH, check=False, capture=True)
        if pushed.returncode == 0:
            print('Published:', message)
            return 0
        print('Push refused (attempt %d of %d): %s' % (attempt, ATTEMPTS, pushed.stderr.strip().splitlines()[-1] if pushed.stderr.strip() else '?'))
    raise SystemExit('Could not publish after %d attempts.' % ATTEMPTS)


def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--remote', required=True)
    p.add_argument('--workdir')
    p.add_argument('part', choices=['root', 'docs', 'preview', 'runtime'])
    p.add_argument('--source')
    p.add_argument('--pr', default='')
    p.add_argument('--name', default='')
    p.add_argument('--delete', action='store_true')
    return p


if __name__ == '__main__':
    options = parser().parse_args()
    if not options.delete and options.part != 'root' or options.part == 'root':
        if not options.source or not Path(options.source).is_dir():
            sys.exit('--source must be a folder')
    sys.exit(run(options))
