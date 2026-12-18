#!/usr/bin/env python3
"""Reproduce reviewed vendor selections and bind exact exam application assets."""
import argparse
import json
from pathlib import Path

import ctm_assets as a
from p13_vendor import vendor_lock
from p13_assets import bind_application

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--library-root', type=Path, required=True)
    parser.add_argument('--ide-root', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    read = lambda p: json.loads((ROOT / p).read_bytes())
    reviewed = read('integration/p13-assets-reviewed-digests.json')
    pins = read('integration/feedback/repos.json')['repositories']
    lock, original = vendor_lock(args)
    # Check the approved vendor bytes as well as the application-bound build.
    approved = json.loads(original)
    a.build_from_lock(approved, args.output / "vendor-built", args.cache)
    lock = bind_application(lock,
        {'ctm-libs': args.library_root, 'pyodide-interaktiv': args.ide_root},
        {name: pins[name]['commit'] for name in ('ctm-libs','pyodide-interaktiv')}, args.cache)
    receipt = read('integration/p13-complete-assets.json')
    if receipt['application_refs'] != {name:pins[name]['commit'] for name in receipt['application_refs']}:
        raise a.AssetError('P13 application pins differ from the reviewed complete receipt')
    a.verify_bytes(a.json_bytes(lock), sha256=receipt['sha256'])
    if len(lock['files']) != receipt['files']:
        raise a.AssetError('P13 complete file count differs from the reviewed receipt')
    (args.output / 'complete-lock.json').write_bytes(a.json_bytes(lock))
    a.build_from_lock(lock, args.output / 'complete-built', args.cache)
    print('Complete P13 lock SHA256:', a.digest(a.json_bytes(lock)))


if __name__ == '__main__':
    main()
