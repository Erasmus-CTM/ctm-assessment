#!/usr/bin/env python3
"""Write one part of the gh-pages branch, and nothing else.

Three workflows write to gh-pages. Each one owns one part and never touches the others:

    root      the examples site and the install files (examples-pages.yml)
    docs      /docs/ (docs-draft.yml, push to main)
    preview   /preview/pr-N/ (docs-draft.yml, same-repository pull requests)
    runtime   /runtime/maxima-<hash>/, one copy of the browser Maxima for the documentation pages. The folder is named by
              the content: the first 16 hex digits of the SHA-256 of the package.json in the source.

Usage:
    publish-pages.py --remote URL [--workdir DIR] root    --source DIR
    publish-pages.py --remote URL docs    --source DIR
    publish-pages.py --remote URL preview --source DIR --pr N
    publish-pages.py --remote URL preview --pr N --delete
    publish-pages.py --remote URL runtime --source DIR [--name NAME]   (only if the copy is absent; NAME defaults to maxima-<hash>)

Rules, all checked by tests/test_publish_pages.py:
  * Normal pushes only: no force, no amend, no rebase, no history rewrite. When the push is refused because
    another writer was faster (not a fast-forward), the clone is brought to the branch's new tip, the script waits
    a random time that grows with each attempt, and the same work is done again. Any other refusal stops at once.
  * Only `root` may create the branch, and it writes the marker `.ctm-gh-pages` that says the branch holds the
    full examples site. While the branch does not exist yet, the other parts print a notice and exit 0 (the examples
    workflow creates it on its next run). If the branch exists without the marker, they stop with an error.
  * `root` refuses a source that lacks index.html, ctm-assessment.zip, ctm-assessment.tar.gz or resolved-repos.json,
    because mirroring it would delete the install files.
  * `root` replaces everything except the parts owned by others (docs/, preview/, runtime/, .git, the marker).
"""
import argparse
import hashlib
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BRANCH = 'gh-pages'
MARKER = '.ctm-gh-pages'
OWNED_ELSEWHERE = {'docs', 'preview', 'runtime', '.git', MARKER, '.nojekyll'}
ATTEMPTS = 6
BACKOFF = 2.0  # seconds; the wait before attempt n+1 is a random time up to BACKOFF * 2**(n-1), at most 60 s
REQUIRED_ROOT_FILES = ('index.html', 'ctm-assessment.zip', 'ctm-assessment.tar.gz', 'resolved-repos.json')
NAME = re.compile(r'[A-Za-z0-9._-]+')
NUMBER = re.compile(r'[0-9]+')
NOT_FAST_FORWARD = re.compile(r'non-fast-forward|fetch first|\[rejected\]', re.I)


def runtime_problem(package):
    """Why a staged Maxima package may not be published as the shared runtime, or None.

    Every file that package.json lists (runtimeAssets and stackFiles, each with a path and a sha256) must exist and have that
    hash, because the folder is written once and a wrong copy would break every page that uses it."""
    import json
    document = package / 'package.json'
    if not document.is_file():
        return 'the source has no package.json'
    try:
        spec = json.loads(document.read_bytes())
    except ValueError as error:
        return 'package.json is not valid JSON (%s)' % error
    listed = []
    for key, folder in (('runtimeAssets', 'runtime'), ('stackFiles', 'stack')):
        for entry in spec.get(key) or []:
            name, digest = entry.get('path'), entry.get('sha256')
            if not isinstance(name, str) or not isinstance(digest, str):
                return 'an entry of %s has no path or sha256' % key
            listed.append((folder + '/' + name, digest))
    if not listed:
        return 'package.json lists no files'
    for relative, digest in listed:
        target = (package / relative).resolve()
        if package.resolve() not in target.parents or not target.is_file():
            return '%s is missing' % relative
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            return '%s does not match the hash in package.json' % relative
    return None


class NoBranch(Exception):
    """gh-pages does not exist yet and this part may not create it."""


def runtime_name(package):
    """The shared runtime's folder name: maxima-<first 16 hex digits of the SHA-256 of package.json>.

    The same hash that ctm-stack's native/runtime-resources.py reports as packageHash, and that the page carries."""
    document = (Path(package) / 'package.json').read_bytes()
    return 'maxima-' + hashlib.sha256(document).hexdigest()[:16]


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
        missing = [name for name in REQUIRED_ROOT_FILES if not (Path(args.source) / name).is_file()]
        if missing:
            raise SystemExit('the root source lacks %s: publishing it would delete the install files. Nothing was published.' % ', '.join(missing))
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
        if not NUMBER.fullmatch(args.pr):
            raise SystemExit('--pr must be a number (digits 0-9 only)')
        target = tree / 'preview' / ('pr-%s' % args.pr)
        if args.delete:
            if not target.exists():
                return None
            clear(target)
            return 'Remove the preview of pull request %s' % args.pr
        mirror(Path(args.source), target)
        return 'Publish the preview of pull request %s' % args.pr
    if part == 'runtime':
        name = args.name or runtime_name(args.source)
        target = tree / 'runtime' / name
        if target.exists():
            return None
        mirror(Path(args.source), target)
        return 'Add the shared runtime %s' % name
    raise SystemExit('unknown part ' + part)


def wait_before_retry(attempt, scale):
    """Jitter: a random wait that grows with the attempt, so two writers that collided do not collide again."""
    seconds = random.uniform(0, min(60.0, scale * 2 ** (attempt - 1)))
    if seconds > 0:
        print('Waiting %.1f s before the next attempt.' % seconds, flush=True)
        time.sleep(seconds)


def attempt_once(args, tree):
    """One pass: clone the tip, do the work, push. Returns ('done', code), or ('refused', text) when the push lost a race."""
    clear(tree)
    tree.mkdir(parents=True)
    git(tree, 'init', '-q')
    git(tree, 'remote', 'add', 'origin', args.remote)
    exists = remote_has_branch(args.remote, tree)
    if exists:
        git(tree, 'fetch', '-q', '--depth=1', 'origin', BRANCH)
        git(tree, 'checkout', '-q', '-B', BRANCH, 'FETCH_HEAD')
    elif args.part == 'root':
        git(tree, 'checkout', '-q', '--orphan', BRANCH)
    else:
        print('::notice::gh-pages does not exist yet: only the examples workflow creates it. Nothing was published; it is published on the next run after that.')
        return 'done', 0
    message = apply(args, tree)
    if message is None:
        print('Nothing to do.')
        return 'done', 0
    git(tree, 'add', '-A')
    if exists and not git(tree, 'status', '--porcelain', capture=True).stdout.strip():
        print('No change: gh-pages already has this content.')
        return 'done', 0
    git(tree, '-c', 'user.name=github-actions[bot]', '-c', 'user.email=41898282+github-actions[bot]@users.noreply.github.com',
        'commit', '-q', '-m', message + '\n\nWritten by ' + os.environ.get('GITHUB_WORKFLOW', 'publish-pages.py') + ' (' + os.environ.get('GITHUB_SHA', 'local') + ').')
    pushed = git(tree, 'push', '-q', 'origin', 'HEAD:refs/heads/' + BRANCH, check=False, capture=True)
    if pushed.returncode == 0:
        print('Published:', message)
        return 'done', 0
    if NOT_FAST_FORWARD.search(pushed.stderr):
        return 'refused', pushed.stderr.strip().splitlines()[-1] if pushed.stderr.strip() else '?'
    raise SystemExit('The push failed for a reason other than a lost race, so it is not tried again:\n' + pushed.stderr)


def run(args):
    work = Path(args.workdir or tempfile.mkdtemp(prefix='ctm-gh-pages-'))
    tree = work / 'tree'
    for attempt in range(1, ATTEMPTS + 1):
        state, detail = attempt_once(args, tree)
        if state == 'done':
            return detail
        print('Push refused (attempt %d of %d): %s' % (attempt, ATTEMPTS, detail))
        if attempt < ATTEMPTS:
            wait_before_retry(attempt, args.backoff)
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
    p.add_argument('--backoff', type=float, default=BACKOFF, help='seconds: the longest wait after the first refused push (doubles each time)')
    return p


def check(options):
    if options.part == 'preview' and not NUMBER.fullmatch(options.pr):
        sys.exit('--pr must be a number (digits 0-9 only)')
    if options.name and (not NAME.fullmatch(options.name) or options.name.startswith('.')):
        sys.exit('--name must match [A-Za-z0-9._-]+ and not start with a dot')
    if options.delete and options.part != 'preview':
        sys.exit('--delete is only for the preview part')
    if not options.delete:
        if not options.source or not Path(options.source).is_dir():
            sys.exit('--source must be a folder')
        if options.part == 'runtime':
            problem = runtime_problem(Path(options.source))
            if problem:
                sys.exit('The runtime is not published: ' + problem)


if __name__ == '__main__':
    options = parser().parse_args()
    check(options)
    sys.exit(run(options))
