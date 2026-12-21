#!/usr/bin/env python3
"""Build a proposed P13 lock and exact diff for the current pins; never change the receipt."""
import argparse
import difflib
import json
from pathlib import Path
from unittest.mock import patch
import ctm_assets as a
from p13_vendor import APPROVED, vendor_lock
from p13_assets import bind_application

ROOT = Path(__file__).resolve().parents[1]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline', type=Path, help='Optional copy of the approved lock for byte comparison')
    for name in ('library-root', 'ide-root', 'cache', 'output'):
        p.add_argument('--'+name, type=Path, required=True)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    read = lambda path: json.loads(path.read_bytes())
    vendor, oldraw = vendor_lock(args)
    if args.baseline and args.baseline.read_bytes() != oldraw:
        raise a.AssetError('Provided baseline differs from the approved vendor lock')
    old = json.loads(oldraw)
    reviewed = read(ROOT/'integration/assets-complete-reviewed-digests.json')
    if reviewed != read(ROOT/'integration/p13-assets-reviewed-digests.json'):
        raise a.AssetError('The vendor and exam subset receipts differ')
    pins = read(ROOT/'integration/feedback/repos.json')['repositories']
    refs = {name:pins[name]['commit'] for name in ('ctm-libs','pyodide-interaktiv')}
    lock = bind_application(vendor, {'ctm-libs':args.library_root,'pyodide-interaktiv':args.ide_root}, refs, args.cache)
    raw = a.json_bytes(lock)
    (args.output/'proposed-complete-lock.json').write_bytes(raw)
    diff = ''.join(difflib.unified_diff(oldraw.decode().splitlines(True),raw.decode().splitlines(True),
        fromfile=f'approved-{APPROVED[:8]}-complete-lock.json',tofile='UNAPPROVED-P13-complete-lock.json'))
    (args.output/'complete-lock.diff').write_text(diff)
    built,carried = args.output/'proposed-built',args.output/'proposed-carried'
    with patch.object(a.urllib.request,'build_opener',side_effect=AssertionError('Unexpected network during materialization')):
        a.build_from_lock(lock,built,args.cache)
        a.verify_bundle(built,lock)
        a.install_carried_bundle(lock,built,carried)
    if a.inventory(carried)!=lock['files']:
        raise a.AssetError('Carried bytes differ from proposed lock')
    oldfiles,newfiles=old['files'],lock['files']
    summary={'status':'PROPOSED: the receipt is re-pinned from this lock together with the components until AC confirms a release of the exam site; this script does not change it',
        'approved_sha256':APPROVED,'proposed_sha256':a.digest(raw),
        'approved_files':len(oldfiles),'proposed_files':len(newfiles),
        'added_files':sorted(newfiles.keys()-oldfiles.keys()),'removed_files':sorted(oldfiles.keys()-newfiles.keys()),
        'changed_files':sorted(k for k in oldfiles.keys()&newfiles.keys() if oldfiles[k]!=newfiles[k]),
        'versions_unchanged':old['versions']==lock['versions'], 'partial_sha256':reviewed['partial_sha256'],
        'private_index_sha256':reviewed['import_index_sha256'], 'application_refs':refs,
        'application':lock['application'],'application_licences':lock['application_licences'],
        'runtime_provenance_before':old['provenance']['runtime_sha256'],
        'runtime_provenance_after':lock['provenance']['runtime_sha256'],
        'diff_sha256':a.digest(diff.encode()),'diff_bytes':len(diff.encode()),'carried_network_calls':0}
    (args.output/'review-summary.json').write_bytes(a.json_bytes(summary))
    print('CTM_P13_LOCK_REVIEW '+json.dumps(summary))
if __name__=='__main__':main()
