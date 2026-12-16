#!/usr/bin/env python3
"""Put the whole public site into one folder, which examples-pages.yml uploads as the one GitHub Pages artifact.

    assemble-pages.py --examples DIR [--docs DIR --runtime DIR] --out DIR

The folder holds, and only from the main commit that was built:

    /                          the examples site, with the install files (ctm-assessment.zip, ctm-assessment.tar.gz, resolved-repos.json)
    /docs/                     the draft documentation (docs/draft, built with `build.py --profile draft`)
    /runtime/maxima-<hash>/    the shared Maxima runtime that the documentation pages load

Without --docs and --runtime the folder holds the examples site alone: the workflow does that when the documentation build failed, so
that the examples site and the install files are still published.

The runtime folder is named by the content of the package: maxima-<first 16 hex digits of the SHA-256 of its package.json>,
the name that docs/draft/_tools/build.py wrote into the pages. The script stops, and nothing is published, when

  * the examples site lacks index.html or one of the install files (a site without them would break `quarto add`),
  * the examples site already has a docs or runtime folder (the parts would mix),
  * the documentation lacks index.html, or a page names a runtime folder other than the one that is being added,
  * a file that the runtime's package.json lists is missing or does not have the listed SHA-256.
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

REQUIRED_ROOT_FILES = ('index.html', 'ctm-assessment.zip', 'ctm-assessment.tar.gz', 'resolved-repos.json')
RUNTIME_URL = re.compile(r'/ctm-assessment/runtime/(maxima-[0-9a-f]{16})/')


def runtime_name(package):
    """maxima-<first 16 hex digits of the SHA-256 of package.json>: the folder name that build.py wrote into the pages."""
    return 'maxima-' + hashlib.sha256((Path(package) / 'package.json').read_bytes()).hexdigest()[:16]


def runtime_problem(package):
    """Why a staged Maxima package may not be published as the shared runtime, or None.

    Every file that package.json lists (runtimeAssets and stackFiles, each with a path and a sha256) must exist and have that hash."""
    package = Path(package)
    document = package / 'package.json'
    if not document.is_file():
        return 'the runtime folder has no package.json'
    try:
        spec = json.loads(document.read_bytes())
    except ValueError as error:
        return 'package.json is not valid JSON (%s)' % error
    if not isinstance(spec, dict):
        return 'package.json is not a JSON object'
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


def problems(examples, docs=None, runtime=None):
    """Every reason why these parts may not be assembled (an empty list when they may).

    docs and runtime go together: without them the site is the examples site alone (the documentation build failed)."""
    found = []
    if (docs is None) != (runtime is None):
        return ['--docs and --runtime go together']
    parts = [('examples', examples)] + ([('docs', docs), ('runtime', runtime)] if docs is not None else [])
    for name, folder in parts:
        if not Path(folder).is_dir():
            found.append('the %s folder %s does not exist' % (name, folder))
    if found:
        return found
    examples = Path(examples)
    missing = [name for name in REQUIRED_ROOT_FILES if not (examples / name).is_file()]
    if missing:
        found.append('the examples site lacks %s: publishing it would remove the install files' % ', '.join(missing))
    if docs is None:
        return found
    docs, runtime = Path(docs), Path(runtime)
    for name in ('docs', 'runtime'):
        if (examples / name).exists():
            found.append('the examples site already has a %s folder; it belongs to another part of the site' % name)
    if not (docs / 'index.html').is_file():
        found.append('the documentation lacks index.html')
    why = runtime_problem(runtime)
    if why:
        found.append('the runtime is not published: ' + why)
    else:
        name = runtime_name(runtime)
        for page in sorted(docs.rglob('*.html')):
            for named in sorted(set(RUNTIME_URL.findall(page.read_text(encoding='utf-8', errors='replace')))):
                if named != name:
                    found.append('%s loads the runtime %s, but the runtime being published is %s' % (page.relative_to(docs), named, name))
    return found


def assemble(examples, docs, runtime, out):
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit('the output folder %s is not empty' % out)
    shutil.copytree(examples, out, dirs_exist_ok=True, symlinks=False)
    if docs is None:
        return out
    shutil.copytree(docs, out / 'docs', symlinks=False)
    shutil.copytree(runtime, out / 'runtime' / runtime_name(runtime), symlinks=False)
    again = runtime_problem(out / 'runtime' / runtime_name(runtime))
    if again:
        raise SystemExit('the runtime changed while it was copied: ' + again)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--examples', required=True, type=Path)
    parser.add_argument('--docs', type=Path)
    parser.add_argument('--runtime', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args(argv)
    found = problems(args.examples, args.docs, args.runtime)
    if found:
        for line in found:
            print('::error::' + line, file=sys.stderr)
        return 1
    out = assemble(args.examples, args.docs, args.runtime, args.out)
    if args.docs is None:
        print('Assembled %s: the examples site alone (no documentation)' % out)
    else:
        print('Assembled %s: examples site, /docs/, /runtime/%s/' % (out, runtime_name(args.runtime)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
