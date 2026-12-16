#!/usr/bin/env python3
"""Move the Erasmus-CTM component pins of integration/feedback/repos.json to their branch heads.

Runs `scripts/setup-feedback-integration.py --update-pins --only <components>` for every
Erasmus-CTM component the file pins (never ctm-assessment itself, and never a repository of
another owner: the JSXGraph pin stays as it is), then compares the file with its previous text.
`--base FILE` is the repos.json of the base branch (main): the pull request text lists every pin that
differs from it, not only what this run moved, and the step output `moved` is true when any does.
The step output `changed` is true when this run changed the file (the workflow commits then).
When a pin differs from the base the script writes the pull request text (`--body`). It changes no
other file and opens nothing: the workflow weekly-repin.yml commits the file, pushes (never forced)
and opens or updates the pull request.

The P13 lock (integration/p13-complete-assets.json, `application_refs`) pins ctm-libs and
pyodide-interaktiv. When either moved, the pull request text says that the lock must be
regenerated with p13-lock-review.yml; this script and the workflow never regenerate it.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPOS = ROOT / 'integration' / 'feedback' / 'repos.json'
SETUP = ROOT / 'scripts' / 'setup-feedback-integration.py'
OWNER = 'Erasmus-CTM/'
P13_COMPONENTS = ('ctm-libs', 'pyodide-interaktiv')
BRANCH = 'bot/weekly-repin'
# The workflows that run on a pull request that changes repos.json and can be dispatched without a confirmation;
# weekly-repin.yml dispatches them on the branch (a push or a pull request made with GITHUB_TOKEN starts none).
DISPATCHED = ('assets-complete-candidate.yml', 'assets-compose.yml', 'docs-draft.yml', 'exam-site-zip.yml', 'similar-problems.yml')
TITLE = 'Re-pin the Erasmus-CTM components to their branch heads'


def components(config):
    """The pinned Erasmus-CTM components, in file order (not ctm-assessment, not another owner's repository)."""
    return [name for name, spec in config['repositories'].items()
            if name != 'ctm-assessment' and spec.get('commit')
            and str(spec.get('repository', '')).lower().startswith(OWNER.lower())]


def moved(before, after):
    """[(name, repository, old commit, new commit)] for every pin that differs."""
    result = []
    for name, spec in after['repositories'].items():
        old = before['repositories'].get(name, {}).get('commit')
        if spec.get('commit') and old != spec['commit']:
            result.append((name, spec['repository'], old, spec['commit']))
    return result


def body(changes):
    lines = ['Moves the pins of `integration/feedback/repos.json` to the heads of the branches they follow '
             '(`python scripts/setup-feedback-integration.py --update-pins`, the Erasmus-CTM components only; the JSXGraph pin is not touched).',
             '', '| Component | From | To | Changes |', '| --- | --- | --- | --- |']
    for name, repository, old, new in changes:
        compare = f'[compare](https://github.com/{repository}/compare/{old}...{new})' if old else 'new pin'
        lines.append(f'| {name} | `{(old or "none")[:12]}` | `{new[:12]}` | {compare} |')
    lines += ['', 'This pull request is not merged automatically. Review it, and merge it when the examples site and the package should follow these components.']
    names = [change[0] for change in changes if change[0] in P13_COMPONENTS]
    if names:
        lines += ['', f'**The P13 lock must be regenerated.** {" and ".join(names)} moved, and `integration/p13-complete-assets.json` '
                  '(`application_refs`) names the commits of ctm-libs and pyodide-interaktiv. Dispatch `p13-lock-review.yml` on the branch '
                  f'`{BRANCH}` (`gh workflow run p13-lock-review.yml --ref {BRANCH}`), review the lock diff it produces, and commit the '
                  'regenerated lock to this branch. `exam-site-zip.yml` fails on this pull request until the lock matches. The lock is not regenerated automatically.']
    lines += ['', 'The workflow dispatches the pull-request test workflows that can be dispatched without a confirmation on this branch '
              f'({", ".join(f"`{name}`" for name in DISPATCHED)}); their check runs attach to the branch head. `examples-pages.yml` needs the '
              'broad-campaign confirmation to be dispatched and is not started by the workflow. A pull request that the workflow opened with '
              '`GITHUB_TOKEN` starts no `pull_request` checks by itself: if checks are missing, close and reopen it. Before a release, run `--update-pins` once more and merge that pull request: '
              '`release.yml` requires every pin to be the head of its branch.']
    return '\n'.join(lines) + '\n'


def update_pins(names):
    subprocess.run([sys.executable, str(SETUP), '--update-pins', '--only', ','.join(names)], check=True, cwd=ROOT)


def main(argv=None, update=update_pins):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--body', type=Path, help='write the pull request text here when a pin moved')
    parser.add_argument('--repos', type=Path, default=REPOS)
    parser.add_argument('--base', type=Path, help="the base branch's repos.json: list every pin that differs from it (default: the file before this run)")
    args = parser.parse_args(argv)
    before_text = args.repos.read_text()
    before = json.loads(before_text)
    names = components(before)
    if not names:
        raise SystemExit('repos.json pins no Erasmus-CTM component.')
    update(names)
    after_text = args.repos.read_text()
    after = json.loads(after_text)
    changed = after_text != before_text
    changes = moved(json.loads(args.base.read_text()) if args.base else before, after)
    for name, _, old, new in changes:
        print(f'{name}: {(old or "none")[:12]} -> {new[:12]}')
    print('moved=' + ('true' if changes else 'false'), 'changed=' + ('true' if changed else 'false'))
    if changes and args.body:
        args.body.write_text(body(changes))
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
            out.write(f'moved={"true" if changes else "false"}\nchanged={"true" if changed else "false"}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
