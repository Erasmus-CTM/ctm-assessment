#!/usr/bin/env python3
"""Run the agent commands of ctm-stack for the live STACK cards of this site.

    python docs/draft/_tools/cards.py generate  [LABEL ...]
    python docs/draft/_tools/cards.py export    [LABEL ...] --out DIR
    python docs/draft/_tools/cards.py decide    LABEL --agent NAME --decisions FILE
    python docs/draft/_tools/cards.py approve-again [LABEL ...] --agent NAME

Each card is written in _examples/<label>.qmd (its label starts with stack-, such as stack-rational) and included by a page in stack/, but the variants tool reads the card
from one page and resolves its `file:` relative to that page. So this script copies the card to a temporary page
stack/_src-<label>.qmd, runs the tool, and removes that copy again (only the files it made, by exact path).
The decisions are the tool's own: this script never writes a file in _variants/ itself. Run it with the package installed
(build.py --install-only) and the Maxima runtime staged (CTM_STACK_NATIVE_PACKAGE, or _ctm-stack-native).
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
TOOL = PROJECT / '_extensions' / 'ctm-stack' / 'question-variants.py'
NOTHING_TO_RENEW = 'no changed variant with unchanged answers'
ACTIONS = {'generate': 'generate25more', 'export': 'agent-export', 'decide': 'agent-decide', 'approve-again': 'agent-approve-again'}


def labels():
    return sorted(p.stem for p in (PROJECT / '_examples').glob('stack-*.qmd'))


def run(action, label, extra):
    example = PROJECT / '_examples' / (label + '.qmd')
    if not example.is_file():
        raise SystemExit('no card %s in _examples/' % label)
    temporary = PROJECT / 'stack' / ('_src-%s.qmd' % label)
    if temporary.exists():
        raise SystemExit('%s exists already; remove it by hand first' % temporary)
    env = dict(os.environ)
    env.setdefault('CTM_STACK_NATIVE_PACKAGE', str(PROJECT / '_ctm-stack-native'))
    temporary.write_text(example.read_text(encoding='utf-8'), encoding='utf-8')
    try:
        command = [sys.executable, str(TOOL), ACTIONS[action], '--project', str(PROJECT), '--file', str(temporary.relative_to(PROJECT)), '--label', label] + extra
        print('$', ' '.join(command[1:]), flush=True)
        if action != 'approve-again':
            return subprocess.run(command, env=env).returncode
        done = subprocess.run(command, env=env, capture_output=True, text=True)
        sys.stdout.write(done.stdout)
        sys.stderr.write(done.stderr)
        if done.returncode and NOTHING_TO_RENEW in done.stdout + done.stderr:
            print('Nothing to renew for %s.' % label, flush=True)
            return 0
        return done.returncode
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=sorted(ACTIONS))
    parser.add_argument('labels', nargs='*', help='card labels (default: every card of the site)')
    parser.add_argument('--agent', help='the model or tool that decides, e.g. "Claude Sonnet 5.5 via Claude Code"')
    parser.add_argument('--decisions', help='decisions.json (decide)')
    parser.add_argument('--out', help='folder for the exports (export)')
    args = parser.parse_args()
    chosen = args.labels or labels()
    if args.action in ('decide', 'approve-again') and not args.agent:
        parser.error('%s needs --agent NAME' % args.action)
    if args.action == 'decide' and (len(chosen) != 1 or not args.decisions):
        parser.error('decide takes one label and --decisions FILE')
    failed = 0
    for label in chosen:
        extra = []
        if args.action == 'export':
            if not args.out:
                parser.error('export needs --out DIR')
            Path(args.out).mkdir(parents=True, exist_ok=True)
            extra = ['--output', str(Path(args.out) / ('exp-%s.json' % label))]
        elif args.action == 'decide':
            extra = ['--agent', args.agent, '--decisions', args.decisions]
        elif args.action == 'approve-again':
            extra = ['--agent', args.agent]
        failed += bool(run(args.action, label, extra))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
