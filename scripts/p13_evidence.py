"""Record exactly which offline files were tested, including rendered HTML."""
import hashlib
import json
from pathlib import Path
import re
import subprocess


def inventory(site):
    files = {}
    for path in sorted(site.rglob('*')):
        if path.is_symlink():
            raise ValueError(f'Unexpected link in exam site: {path}')
        if path.is_file():
            with path.open('rb') as stream:
                files[path.relative_to(site).as_posix()] = hashlib.file_digest(stream, 'sha256').hexdigest()
    if 'index.html' not in files:
        raise ValueError('Missing exam index.html')
    return files


def verify_copy(site, expected):
    actual = inventory(site)
    if actual != expected:
        changed = sorted(k for k in set(actual) | set(expected) if actual.get(k) != expected.get(k))
        raise ValueError('Exam files differ from the tested build: ' + ', '.join(changed[:10]))


def evidence(commit, pins, receipt, files, archive_sha256):
    refs = {name: item['commit'] for name, item in pins.items() if name != 'ctm-assessment'}
    expected = {name: refs[name] for name in ('ctm-libs', 'pyodide-interaktiv')}
    if receipt['application_refs'] != expected:
        raise ValueError('Exam receipt does not match component pins')
    for sha in (commit, *refs.values()):
        if not re.fullmatch('[0-9a-f]{40}', sha):
            raise ValueError('A complete source commit is required')
    for digest in (receipt['sha256'], archive_sha256, *files.values()):
        if not re.fullmatch('[0-9a-f]{64}', digest):
            raise ValueError('A complete file digest is required')
    return {'version': 1, 'assessment': commit, 'components': refs, 'assets': receipt,
            'zip_sha256': archive_sha256, 'files': files}


def write_evidence(root, files, checksum):
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    pins = json.loads(Path('integration/feedback/repos.json').read_text())['repositories']
    receipt = json.loads(Path('integration/p13-complete-assets.json').read_text())
    record = evidence(commit, pins, receipt, files, checksum)
    (root / 'exam-evidence.json').write_text(json.dumps(record, sort_keys=True, indent=2) + '\n')
