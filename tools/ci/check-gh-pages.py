#!/usr/bin/env python3
"""Check that gh-pages holds everything the live site serves, before Pages is switched to it.

    check-gh-pages.py --remote URL [--site-url https://erasmus-ctm.github.io/ctm-assessment/]

Lists the files of the gh-pages branch and checks that the install files and every page that the live site
lists in its sitemap (or in the extra list below) are there. Exit 0: the branch can be switched to.
"""
import argparse
import re
import subprocess
import sys
import urllib.request

REQUIRED = ['index.html', 'ctm-assessment.zip', 'ctm-assessment.tar.gz', 'resolved-repos.json', '.ctm-gh-pages']


def branch_files(remote):
    import tempfile
    with tempfile.TemporaryDirectory(prefix='ctm-check-') as work:
        subprocess.run(['git', 'init', '-q'], cwd=work, check=True)
        subprocess.run(['git', 'fetch', '-q', '--depth=1', remote, 'gh-pages'], cwd=work, check=True)
        out = subprocess.run(['git', 'ls-tree', '-r', '--name-only', 'FETCH_HEAD'], cwd=work, check=True, text=True, capture_output=True).stdout
    return set(out.splitlines())


def live_pages(base):
    """Paths in the live site's sitemap, relative to base. A missing sitemap is reported, not guessed."""
    with urllib.request.urlopen(base.rstrip('/') + '/sitemap.xml', timeout=30) as response:
        text = response.read().decode('utf-8')
    pages = []
    for url in re.findall(r'<loc>(.*?)</loc>', text):
        path = url[len(base):] if url.startswith(base) else url.split('/', 3)[-1]
        pages.append(path or 'index.html')
    return pages


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--remote', required=True)
    parser.add_argument('--site-url')
    args = parser.parse_args()
    files = branch_files(args.remote)
    missing = [name for name in REQUIRED if name not in files]
    if args.site_url:
        for path in live_pages(args.site_url):
            if path.endswith('/') or not path:
                path += 'index.html'
            if path not in files and path + '.html' not in files:
                missing.append(path)
    if missing:
        print('gh-pages is missing %d file(s):' % len(missing))
        print('\n'.join('  ' + name for name in missing))
        return 1
    print('gh-pages holds all %d required files and every page of the live sitemap%s.' % (len(REQUIRED), '' if args.site_url else ' (not checked: no --site-url)'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
