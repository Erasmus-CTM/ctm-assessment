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


def evidence(commit, pins, receipt, files, archive_sha256, built=None):
    """The record of an exam build. `built` holds the component commits that the build installed; a pull request's
    CTM-Review-Refs trailer can make them differ from the pins. `components` names the commits that were built, and
    `review_refs` the ones among them that differ from the pins (empty for a build from the pins). Without `built` the
    pins are recorded."""
    pinned = {name: item['commit'] for name, item in pins.items() if name != 'ctm-assessment'}
    if built is None:
        refs = pinned
    else:
        missing = sorted(set(pinned) - set(built))
        if missing:
            raise ValueError('The build record names no commit for ' + ', '.join(missing))
        refs = {name: built[name] for name in pinned}
    expected = {name: refs[name] for name in ('ctm-libs', 'pyodide-interaktiv')}
    if receipt['application_refs'] != expected:
        raise ValueError('Exam receipt does not match the ctm-libs and pyodide-interaktiv commits of the build')
    for sha in (commit, *refs.values()):
        if not re.fullmatch('[0-9a-f]{40}', sha):
            raise ValueError('A complete source commit is required')
    for digest in (receipt['sha256'], archive_sha256, *files.values()):
        if not re.fullmatch('[0-9a-f]{64}', digest):
            raise ValueError('A complete file digest is required')
    return {'version': 1, 'assessment': commit, 'components': refs,
            'review_refs': {name: sha for name, sha in refs.items() if sha != pinned[name]}, 'assets': receipt,
            'zip_sha256': archive_sha256, 'files': files}


def write_evidence(root, files, checksum, resolved):
    """Write ROOT/exam-evidence.json. RESOLVED is the course's resolved-repos.json, which names the component commits
    that the build installed (install-project.py copies it to .private-extensions/)."""
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    pins = json.loads(Path('integration/feedback/repos.json').read_text(encoding='utf-8'))['repositories']
    receipt = json.loads(Path('integration/p13-complete-assets.json').read_text(encoding='utf-8'))
    built = {name: entry['commit'] for name, entry in json.loads(Path(resolved).read_text(encoding='utf-8'))['repositories'].items()}
    record = evidence(commit, pins, receipt, files, checksum, built)
    (root / 'exam-evidence.json').write_text(json.dumps(record, sort_keys=True, indent=2) + '\n', encoding='utf-8')
