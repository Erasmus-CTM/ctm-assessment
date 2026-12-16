"""check-gh-pages.py compares gh-pages with the live site, and does not crash when there is no sitemap."""
import http.server
import importlib.util
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tools' / 'ci' / 'check-gh-pages.py'
FILES = {'index.html': b'home', 'ctm-assessment.zip': b'zip', 'ctm-assessment.tar.gz': b'tgz', 'resolved-repos.json': b'{}', '.ctm-gh-pages': b'm'}


def git(cwd, *args):
    return subprocess.run(['git', *args], cwd=cwd, check=True, text=True, capture_output=True).stdout.strip()


class Serve:
    def __init__(self, files):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(handler):
                body = files.get(handler.path.lstrip('/') or 'index.html')
                handler.send_response(200 if body is not None else 404)
                handler.end_headers()
                handler.wfile.write(body or b'')

            def log_message(handler, *a):
                pass
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:%d/' % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Check(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='ctm-chk-')
        self.base = Path(self.tmp.name)
        spec = importlib.util.spec_from_file_location('check_gh_pages', SCRIPT)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def tearDown(self):
        self.tmp.cleanup()

    def remote(self, files):
        work = self.base / 'w'
        work.mkdir()
        git(work, 'init', '-q', '-b', 'gh-pages')
        for name, data in files.items():
            (work / name).write_bytes(data)
        git(work, 'add', '-A')
        git(work, '-c', 'user.name=t', '-c', 'user.email=t@example.org', 'commit', '-q', '-m', 'x')
        return str(work)

    def run_check(self, branch, live, *extra):
        remote = self.remote(branch)
        server = Serve(live)
        try:
            return subprocess.run(['python3', str(SCRIPT), '--remote', remote, '--site-url', server.url, *extra], text=True, capture_output=True)
        finally:
            server.close()

    def test_a_branch_that_matches_a_live_site_without_a_sitemap_passes(self):
        done = self.run_check(FILES, {k: v for k, v in FILES.items() if not k.startswith('.')})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('no sitemap and no search index', done.stdout)
        self.assertNotIn('Traceback', done.stderr)

    def test_a_file_that_differs_from_the_live_one_fails(self):
        for name in ('ctm-assessment.zip', 'ctm-assessment.tar.gz', 'resolved-repos.json'):
            live = {k: v for k, v in FILES.items() if not k.startswith('.')}
            live[name] = b'other'
            done = self.run_check(FILES, live)
            self.assertEqual(done.returncode, 1, name)
            self.assertIn('differs from the one the live site serves', done.stdout)
            self.assertIn(name, done.stdout)
            self.tearDown(); self.setUp()

    def test_a_required_url_the_live_site_lacks_fails(self):
        live = {k: v for k, v in FILES.items() if k not in ('resolved-repos.json', '.ctm-gh-pages')}
        done = self.run_check(FILES, live)
        self.assertEqual(done.returncode, 1)
        self.assertIn('resolved-repos.json: the live site does not serve it', done.stdout)

    def test_a_missing_install_file_on_the_branch_fails(self):
        branch = {k: v for k, v in FILES.items() if k != 'ctm-assessment.zip'}
        done = self.run_check(branch, {k: v for k, v in FILES.items() if not k.startswith('.')})
        self.assertEqual(done.returncode, 1)
        self.assertIn('ctm-assessment.zip is not on gh-pages', done.stdout)

    def test_a_sitemap_page_missing_from_the_branch_fails(self):
        live = {k: v for k, v in FILES.items() if not k.startswith('.')}
        server_url_placeholder = 'http://x/'
        live['sitemap.xml'] = b'<urlset><url><loc>%sguide/page.html</loc></url></urlset>' % server_url_placeholder.encode()
        done = self.run_check(FILES, live)
        self.assertEqual(done.returncode, 1)
        self.assertIn('is not on gh-pages', done.stdout)

    def test_without_a_sitemap_the_pages_of_the_search_index_are_checked(self):
        live = {k: v for k, v in FILES.items() if not k.startswith('.')}
        live['search.json'] = b'[{"href": "index.html#top"}, {"href": "examples.html"}, {"href": "examples.html#a"}, {"href": "guide/page.html"}]'
        branch = dict(FILES, **{'examples.html': b'e', 'search.json': b'[]'})
        done = self.run_check(branch, live)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn('guide/page.html (in the live search index) is not on gh-pages', done.stdout)
        self.assertNotIn('examples.html (in', done.stdout)
        self.assertIn('Checked the 3 page(s) of the live search index', done.stdout)
        self.tearDown(); self.setUp()
        done = self.run_check(branch, dict(live, **{'search.json': b'[{"href": "examples.html"}]'}))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_listing_that_cannot_be_read_is_a_problem_not_a_missing_file(self):
        # The fixed URLs come from a working fetch; the sitemap request goes to a closed port.
        found, notes = self.module.problems(set(FILES), 'http://127.0.0.1:9/', blob=lambda p: FILES[p],
                                            fetch=lambda url: FILES.get(url.rsplit('/', 1)[-1] or 'index.html'))
        self.assertEqual(len(found), 1, found)
        self.assertIn('sitemap.xml: cannot be reached', found[0])
        self.assertFalse(any('no sitemap' in note for note in notes), notes)

    def test_search_index_hrefs_are_read_as_paths_below_the_site(self):
        index = b'[{"href": "index.html"}, {"href": "#top"}, {"href": "a.html?x=1#s"}, {"href": "/site/b%20c.html"}, {"href": "sub/"}]'
        pages = self.module.live_search_pages('https://h.example/site/', fetch=lambda url: index)
        self.assertEqual(pages, ['index.html', 'a.html', 'b c.html', 'sub/'])

    def test_a_search_index_that_is_not_json_is_a_problem(self):
        with self.assertRaises(self.module.Unreadable):
            self.module.live_search_pages('http://x/', fetch=lambda url: b'<html>')


if __name__ == '__main__':
    unittest.main()
