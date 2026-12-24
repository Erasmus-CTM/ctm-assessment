# Reproduce the approved vendor baseline independently of CI artifact retention.
import json
from pathlib import Path
import subprocess

import ctm_assets as a
from ctm_board_assets import produce_board_lock

ROOT = Path(__file__).resolve().parents[1]
APPROVED = '435102c21e7751b68f0ff241432e1cfc272380d2e5f5350ea6ad6a962c762746'
# pyodide-runtime.js at the approved ctm-libs revision 6f464e6.
RUNTIME = 'a96ddf1e97710019296ab0549e86c48a9ae3bc4881e597298fdb73004ad1e0ea'


def approved_bytes(lock):
    # This is the only provenance field that changes with the library.
    # Compare the entire canonical document against its original receipt.
    old = dict(lock, provenance=dict(lock['provenance'], runtime_sha256=RUNTIME))
    raw = a.json_bytes(old)
    a.verify_bytes(raw, sha256=APPROVED)
    return raw


def vendor_lock(args):
    read = lambda p: json.loads((ROOT / p).read_bytes())
    reviewed = read('integration/p13-assets-reviewed-digests.json')
    library = args.library_root / '_extensions/ctm-libs'
    board_pins = ROOT / '_extensions/ctm-assessment/jsxgraph-pins.yml'
    metadata = read('integration/assets-metadata.json')
    partials = [a.produce_python_lock(metadata, args.cache, licence_policy=read('integration/assets-python-licences.json')),
                a.produce_npm_lock(metadata, library, args.cache),
                produce_board_lock(read('integration/assets-board-metadata.json'), board_pins, args.cache)]
    for partial in partials:
        a.verify_bytes(a.json_bytes(partial), sha256=reviewed['partial_sha256'][partial['kind']])
        a.write_private_lock(partial, args.output / (partial['kind'] + '.json'))
    probe = args.output / 'probe'
    # A reused private directory is verified against the official archive by
    # the availability consumer; a fresh build stages the archive explicitly.
    if not probe.exists():
        a.prepare_stdlib_probe(metadata, args.cache, probe, read('integration/assets-stdlib.json'))
    availability = args.output / 'availability.json'
    subprocess.run(['node', str(ROOT / 'scripts/probe-pyodide-stdlib.mjs'), str(probe), str(availability)], check=True)
    index = a.private_import_index_from_availability(availability.read_bytes(), probe,
        reviewed_report_sha256=reviewed['availability_sha256'], candidates=read('integration/assets-stdlib.json'))
    index_path = args.output / 'assets-imports.json'
    a.write_private_import_index(index, index_path)
    a.verify_bytes(index_path.read_bytes(), sha256=reviewed['import_index_sha256'])
    lock = a.compose_asset_lock(partials, library, board_pins, args.cache,
        reviewed_partial_sha256=reviewed['partial_sha256'], private_index_bytes=index_path.read_bytes(),
        reviewed_index_sha256=reviewed['import_index_sha256'],
        reviewed_availability_sha256=reviewed['availability_sha256'])
    original = approved_bytes(lock)
    return lock, original
