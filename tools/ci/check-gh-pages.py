#!/usr/bin/env python3
"""Check that gh-pages holds everything the live site serves, before Pages is switched to it.

    check-gh-pages.py --remote URL [--site-url https://erasmus-ctm.github.io/ctm-assessment/]

Without --site-url: the branch must hold the install files and the marker.
With --site-url (the live site):
  * every URL of a fixed list (the site's front page and the three install files) must be on the branch;
  * the zip, the tar.gz and resolved-repos.json on the branch must be byte for byte what the live site serves;
  * every page that the live site lists must be on the branch too: the pages of its sitemap, or, when it has no
    sitemap (the root _quarto.yml has no site-url, so Quarto writes none), the pages of its search index
    (search.json). A site with neither is fine; the fixed list is then all that is checked. A sitemap or search
    index that cannot be read for another reason than "not found" is a problem, not a missing file.
Exit 0: the branch can be switched to.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

REQUIRED = ['index.html', 'ctm-assessment.zip', 'ctm-assessment.tar.gz', 'resolved-repos.json', '.ctm-gh-pages']
# Paths below the site root that the live site must serve, and the branch must hold.
REQUIRED_URLS = ['', 'ctm-assessment.zip', 'ctm-assessment.tar.gz', 'resolved-repos.json']
SAME_BYTES = ['ctm-assessment.zip', 'ctm-assessment.tar.gz', 'resolved-repos.json']


def git(work, *args, text=True):
    return subprocess.run(['git', *args], cwd=work, check=True, text=text, capture_output=True).stdout


def fetch_branch(remote, work):
    git(work, 'init', '-q')
    git(work, 'fetch', '-q', '--depth=1', remote, 'gh-pages')
    return set(git(work, 'ls-tree', '-r', '--name-only', 'FETCH_HEAD').splitlines())


def get(url):
    """The bytes at url, or None when the server answers with an error status or cannot be reached."""
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            return response.read()
    except (urllib.error.URLError, OSError):
        return None


class Unreadable(Exception):
    """A listing the live site has, or may have, could not be read (not a plain "not found")."""


def get_listing(url):
    """The bytes at url; None when the server says it is not there (404 or 410); Unreadable otherwise."""
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        if error.code in (404, 410):
            return None
        raise Unreadable('%s: the live site answered %d' % (url, error.code))
    except (urllib.error.URLError, OSError) as error:
        raise Unreadable('%s: cannot be reached (%s)' % (url, error))


def relative(url, base):
    """url as a path below base; a relative url (as in search.json) is already one."""
    if url.startswith(base):
        return url[len(base):]
    return url.split('/', 3)[-1] if '://' in url else url


def live_sitemap_pages(base, fetch=get_listing):
    """Paths in the live site's sitemap, relative to base; None when the site has no sitemap."""
    data = fetch(base.rstrip('/') + '/sitemap.xml')
    if data is None:
        return None
    pages = []
    for url in re.findall(r'<loc>(.*?)</loc>', data.decode('utf-8', 'replace')):
        pages.append(relative(url, base) or 'index.html')
    return pages


def live_search_pages(base, fetch=get_listing):
    """Pages in the live site's Quarto search index (search.json), relative to base; None when it has none."""
    data = fetch(base.rstrip('/') + '/search.json')
    if data is None:
        return None
    try:
        entries = json.loads(data.decode('utf-8'))
    except ValueError:
        raise Unreadable('%ssearch.json: not a search index' % base)
    pages = []
    for entry in entries if isinstance(entries, list) else []:
        href = str(entry.get('href', '')) if isinstance(entry, dict) else ''
        if not href:
            continue
        path = urllib.parse.unquote(urllib.parse.urlsplit(urllib.parse.urljoin(base, href)).path)
        root = urllib.parse.urlsplit(base).path
        path = (path[len(root):] if path.startswith(root) else path).lstrip('/') or 'index.html'
        if path not in pages:
            pages.append(path)
    return pages


def in_branch(path, files):
    if not path or path.endswith('/'):
        path += 'index.html'
    return path in files or path + '.html' in files


def problems(files, base=None, blob=None, fetch=get):
    """The list of things wrong. `blob(path)` gives the branch's bytes of a file."""
    found = ['%s is not on gh-pages' % name for name in REQUIRED if name not in files]
    if base is None:
        return found, []
    base = base.rstrip('/') + '/'
    notes = []
    for path in REQUIRED_URLS:
        live = fetch(base + path)
        label = path or '(front page)'
        if live is None:
            found.append('%s: the live site does not serve it (or cannot be reached)' % label)
        if not in_branch(path, files):
            found.append('%s is not on gh-pages' % label)
        elif path in SAME_BYTES and live is not None and blob(path) != live:
            found.append('%s: the file on gh-pages differs from the one the live site serves' % label)
    try:
        listing, pages = 'sitemap', live_sitemap_pages(base)
        if pages is None:
            listing, pages = 'search index', live_search_pages(base)
    except Unreadable as error:
        found.append(str(error))
        return found, notes
    if pages is None:
        notes.append('The live site has no sitemap and no search index: only the fixed list of URLs was checked.')
    else:
        notes.append('Checked the %d page(s) of the live %s.' % (len(pages), listing))
        found.extend('%s (in the live %s) is not on gh-pages' % (path, listing) for path in pages if not in_branch(path, files))
    return found, notes


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--remote', required=True)
    parser.add_argument('--site-url')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='ctm-check-') as work:
        files = fetch_branch(args.remote, work)
        found, notes = problems(files, args.site_url, blob=lambda path: git(work, 'show', 'FETCH_HEAD:' + path, text=False))
    for note in notes:
        print(note)
    if found:
        print('gh-pages is not ready (%d problem(s)):' % len(found))
        print('\n'.join('  ' + line for line in found))
        return 1
    print('gh-pages holds the %d required files%s.' % (len(REQUIRED), ' and matches the live site' if args.site_url else ' (the live site was not compared: no --site-url)'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
