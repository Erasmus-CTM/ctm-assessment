"""Exercise the actual HTTP server, not a second model of its headers."""
from contextlib import closing
from functools import partial
import gzip
import hashlib
import http.client
import importlib.util
from io import StringIO
from pathlib import Path
import tempfile
import socket
import sys
import threading
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "serve_offline", Path(__file__).resolve().parents[1] / "scripts" / "serve-offline.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class QuietHandler(MODULE.OfflineHandler):
    def log_message(self, *args):
        pass


class OfflineHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        assets = cls.root / "_ctm-assets" / "pyodide" / "1.0"
        assets.mkdir(parents=True)
        (cls.root / "site_libs").mkdir()
        (cls.root / "index.html").write_text("<h1>Exam</h1>", encoding="utf-8")
        (cls.root / "site_libs" / "quarto.js").write_text("quarto()", encoding="utf-8")
        cls.wheel = bytes(range(256)) * 4097  # more than two 512 KiB requests
        (assets / "package.whl").write_bytes(cls.wheel)
        (assets / "stdlib.zip").write_bytes(cls.wheel)
        cls.wasm = b"wasm" * 300
        (assets / "core.wasm").write_bytes(cls.wasm)
        cls.compressed = gzip.compress(cls.wasm, mtime=0)
        (assets / "core.wasm.gz").write_bytes(cls.compressed)
        (assets / "module.mjs").write_text("export const x=1;", encoding="utf-8")
        (assets / "empty.whl").write_bytes(b"")
        nested = cls.root / "dept" / "python" / "_ctm-assets" / "pyodide"
        nested.mkdir(parents=True)
        (nested / "module.mjs").write_text("export const y=2;", encoding="utf-8")
        (cls.root / "dept" / "python" / "index.html").write_text("<h1>Dept</h1>", encoding="utf-8")
        cls.server = MODULE.OfflineServer(
            ("127.0.0.1", 0), partial(QuietHandler, directory=str(cls.root)))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        cls.temp.cleanup()

    def request(self, path, headers=None, method="GET"):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request(method, path, headers=headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def check_headers(self, headers, *, assets=False):
        self.assertIn("default-src 'self' data: blob:", headers["Content-Security-Policy"])
        self.assertIn("object-src 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cross-Origin-Opener-Policy"], "same-origin")
        self.assertEqual(headers["Cross-Origin-Embedder-Policy"], "require-corp")
        self.assertEqual(headers["Cross-Origin-Resource-Policy"], "cross-origin")
        if assets:
            self.assertEqual(headers["Access-Control-Allow-Origin"], "*")
        else:
            self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_course_reload_after_asset_range_on_one_connection(self):
        with closing(http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)) as client:
            client.request("GET", "/_ctm-assets/pyodide/1.0/package.whl", headers={"Range": "bytes=0-127"})
            response = client.getresponse()
            self.assertEqual(response.status, 206)
            self.assertEqual(response.read(), self.wheel[:128])
            connection = client.sock
            self.assertIsNotNone(connection)
            for method in ("HEAD", "GET"):
                client.request(method, "/")
                page = client.getresponse()
                self.assertEqual(page.status, 200)
                self.check_headers(dict(page.getheaders()))
                self.assertEqual(page.read(), b"" if method == "HEAD" else b"<h1>Exam</h1>")
                self.assertIs(client.sock, connection)

    def test_html_quarto_and_asset_cache_boundaries(self):
        for path in ["/", "/site_libs/quarto.js"]:
            with self.subTest(path=path):
                status, headers, body = self.request(path)
                self.assertEqual(status, 200)
                self.check_headers(headers)
                self.assertEqual(headers["Cache-Control"], "no-cache")
                self.assertTrue(body)
        status, headers, body = self.request("/_ctm-assets/pyodide/1.0/module.mjs")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/javascript")
        self.assertEqual(headers["Cache-Control"], MODULE.IMMUTABLE)
        self.check_headers(headers, assets=True)

    def test_assets_below_a_prefix_keep_cors_and_immutable_cache(self):
        # A site served below /dept/python/.
        status, headers, body = self.request("/dept/python/_ctm-assets/pyodide/module.mjs")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"export const y=2;")
        self.assertEqual(headers["Cache-Control"], MODULE.IMMUTABLE)
        self.check_headers(headers, assets=True)
        status, headers, _ = self.request("/dept/python/")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-cache")
        self.check_headers(headers)
        # A file merely named like the folder is not an asset.
        status, headers, _ = self.request("/dept/_ctm-assets")
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_keep_alive_serves_several_requests_on_one_connection(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            for path in ["/", "/_ctm-assets/pyodide/1.0/module.mjs", "/absent", "/site_libs/quarto.js"]:
                connection.request("GET", path)
                response = connection.getresponse()
                response.read()
                self.assertEqual(response.version, 11)
                self.assertIn("Content-Length", dict(response.getheaders()))
                if response.status == 404:
                    # The standard library closes the connection after an error.
                    connection.close()
        finally:
            connection.close()

    def test_connection_slot_is_released_on_failure(self):
        from unittest.mock import patch
        with MODULE.OfflineServer(("127.0.0.1", 0), QuietHandler, connections=1) as server:
            with patch.object(threading.Thread, "start", side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    server.process_request(None, None)
            self.assertTrue(server.slots.acquire(blocking=False))
            with patch.object(server, "shutdown_request") as close:
                server.process_request(None, None)
                close.assert_called_once_with(None)
            server.slots.release()

    def test_connection_slot_is_released_after_handler(self):
        from unittest.mock import patch
        request, address = object(), ("127.0.0.1", 1234)
        with MODULE.OfflineServer(("127.0.0.1", 0), QuietHandler, connections=1) as server:
            self.assertTrue(server.slots.acquire(blocking=False))
            with patch.object(MODULE.ThreadingHTTPServer, "process_request_thread", autospec=True) as handle:
                server.process_request_thread(request, address)
                handle.assert_called_once_with(server, request, address)
            self.assertTrue(server.slots.acquire(blocking=False))
            server.slots.release()

    def test_header_deadline_shrinks_across_reads(self):
        from unittest.mock import Mock, patch
        source, connection = Mock(), Mock()
        source.readinto.return_value = 1
        reader = MODULE._DeadlineReader(source, connection)
        try:
            with patch.object(MODULE.time, "monotonic", side_effect=[100, 104, 109, 111]):
                reader.start(10)
                self.assertEqual(reader.readinto(bytearray(1)), 1)
                self.assertEqual(reader.readinto(bytearray(1)), 1)
                with self.assertRaises(TimeoutError):
                    reader.readinto(bytearray(1))
            self.assertEqual([call.args[0] for call in connection.settimeout.call_args_list], [6, 1])
        finally:
            reader.close()

    def test_tls_handshake_deadline_shrinks_across_records(self):
        from unittest.mock import Mock, patch
        connection = Mock()
        connection.do_handshake.side_effect = [MODULE.ssl.SSLWantReadError(), MODULE.ssl.SSLWantReadError()]
        with patch.object(MODULE.time, "monotonic", side_effect=[100, 104, 111]), \
                patch.object(MODULE.select, "select", return_value=([connection], [], [])) as ready:
            with self.assertRaises(TimeoutError):
                MODULE._tls_handshake(connection, 10)
        connection.setblocking.assert_called_once_with(False)
        ready.assert_called_once_with([connection], [], [], 6)

    def test_coarse_timestamp_does_not_cache_stale_content(self):
        import os
        path = self.root / "coarse.js"
        for body in (b"one", b"two"):
            path.write_bytes(body)
            os.utime(path, (1600000000, 1600000000))
            etag = self.request("/coarse.js")[1]["ETag"]
            self.assertEqual(etag, '"' + hashlib.sha256(body).hexdigest() + '"')

    def test_digest_is_computed_once_per_file_version(self):
        path = self.root / "site_libs" / "cached.js"
        path.write_text("a()", encoding="utf-8")
        first = self.request("/site_libs/cached.js")[1]["ETag"]
        calls = []
        original = MODULE.hashlib.sha256
        MODULE.hashlib.sha256 = lambda *a: calls.append(1) or original(*a)
        try:
            self.assertEqual(self.request("/site_libs/cached.js")[1]["ETag"], first)
            info = path.stat()
            if info.st_mtime_ns % 1_000_000 and info.st_ctime_ns % 1_000_000:
                self.assertEqual(calls, [])
            else:
                self.assertTrue(calls)
            path.write_text("b()", encoding="utf-8")
            second = self.request("/site_libs/cached.js")[1]["ETag"]
        finally:
            MODULE.hashlib.sha256 = original
        self.assertNotEqual(first, second)
        self.assertEqual(second, '"' + hashlib.sha256(b"b()").hexdigest() + '"')

    def raw(self, data, timeout=3):
        with socket.create_connection(("127.0.0.1", self.server.server_port), timeout=timeout) as sock:
            sock.sendall(data)
            chunks = []
            try:
                while chunk := sock.recv(65536):
                    chunks.append(chunk)
            except socket.timeout:
                pass
        return b"".join(chunks)

    def test_a_request_body_is_never_read_as_the_next_request(self):
        # With keep-alive, a GET body was once served as a second request.
        smuggled = b"GET /site_libs/quarto.js HTTP/1.1\r\nHost: x\r\n\r\n"
        for headers in (b"Content-Length: %d\r\n" % len(smuggled),
                        b"Content-Length: %d\r\nExpect: 100-continue\r\n" % len(smuggled),
                        b"Transfer-Encoding: chunked\r\n"):
            with self.subTest(headers=headers):
                reply = self.raw(b"GET / HTTP/1.1\r\nHost: x\r\n" + headers + b"\r\n" + smuggled)
                self.assertEqual(reply.count(b"HTTP/1.1 "), 1, reply[:300])
                self.assertNotIn(b"100 Continue", reply)
                self.assertNotIn(b"quarto()", reply)

    def test_errors_keep_isolation_but_never_immutable(self):
        for path in ["/absent", "/_ctm-assets/missing.whl"]:
            with self.subTest(path=path):
                status, headers, _ = self.request(path)
                self.assertEqual(status, 404)
                self.check_headers(headers, assets=path.startswith("/_ctm-assets/"))
                self.assertEqual(headers["Cache-Control"], "no-cache")
        status, headers, _ = self.request("/_ctm-assets/../index.html")
        self.assertEqual(status, 403)
        self.check_headers(headers, assets=True)
        self.assertEqual(headers["Cache-Control"], "no-cache")
        status, headers, _ = self.request("/", method="POST")
        self.assertEqual(status, 501)
        self.check_headers(headers)
        self.assertEqual(headers["Cache-Control"], "no-cache")

    def test_prefetch_512k_ranges_are_identity_bytes(self):
        for extension in ["whl", "zip"]:
            path = "/_ctm-assets/pyodide/1.0/" + ("package.whl" if extension == "whl" else "stdlib.zip")
            for start in [0, 524288, 1048576]:
                with self.subTest(extension=extension, start=start):
                    end = min(start + 524287, len(self.wheel) - 1)
                    status, headers, body = self.request(path, {
                        "Range": f"bytes={start}-{end}", "Accept-Encoding": "gzip"})
                    self.assertEqual(status, 206)
                    self.assertEqual(body, self.wheel[start:end + 1])
                    self.assertEqual(headers["Content-Range"], f"bytes {start}-{end}/{len(self.wheel)}")
                    self.assertEqual(int(headers["Content-Length"]), len(body))
                    self.assertNotIn("Content-Encoding", headers)
                    self.check_headers(headers, assets=True)

    def test_open_suffix_and_clamped_ranges(self):
        for value, expected in [("bytes=1048576-", self.wheel[1048576:]),
                                ("bytes=-17", self.wheel[-17:]),
                                ("bytes=5-999999999", self.wheel[5:])]:
            with self.subTest(value=value):
                status, headers, body = self.request("/_ctm-assets/pyodide/1.0/package.whl", {"Range": value})
                self.assertEqual(status, 206)
                self.assertEqual(body, expected)
                self.assertEqual(int(headers["Content-Length"]), len(expected))

    def test_unsatisfiable_ranges_include_error_headers(self):
        for value in ["bytes=999999999-", "bytes=9-1", "bytes=-0", "bytes=bad"]:
            status, headers, body = self.request("/_ctm-assets/pyodide/1.0/package.whl", {"Range": value})
            self.assertEqual(status, 416)
            self.assertEqual(headers["Content-Range"], f"bytes */{len(self.wheel)}")
            self.assertEqual(body, b"")
            self.assertEqual(headers["Cache-Control"], "no-cache")
            self.check_headers(headers, assets=True)
        status, headers, _ = self.request("/_ctm-assets/pyodide/1.0/empty.whl", {"Range": "bytes=0-"})
        self.assertEqual(status, 416)
        self.assertEqual(headers["Content-Range"], "bytes */0")

    def test_unknown_and_multiple_ranges_are_ignored(self):
        for value in ["items=0-1", "bytes=0-1,3-4"]:
            status, _, body = self.request("/_ctm-assets/pyodide/1.0/package.whl", {"Range": value})
            self.assertEqual(status, 200)
            self.assertEqual(body, self.wheel)

    def test_strong_etag_revalidation_precedes_range(self):
        path = "/_ctm-assets/pyodide/1.0/package.whl"
        _, headers, _ = self.request(path)
        tag = '"' + hashlib.sha256(self.wheel).hexdigest() + '"'
        self.assertEqual(headers["ETag"], tag)
        for condition in [tag, "W/" + tag, '"other", ' + tag, "*"]:
            status, headers, body = self.request(path, {"If-None-Match": condition, "Range": "bytes=0-1"})
            self.assertEqual(status, 304)
            self.assertEqual(body, b"")
            self.assertEqual(headers["ETag"], tag)
            self.check_headers(headers, assets=True)
        status, _, body = self.request(path, {"If-None-Match": '"other"'})
        self.assertEqual((status, body), (200, self.wheel))

    def test_if_range_requires_exact_strong_etag(self):
        path = "/_ctm-assets/pyodide/1.0/package.whl"
        _, headers, _ = self.request(path)
        tag = headers["ETag"]
        for condition, expected in [(tag, 206), ("W/" + tag, 200), ('"stale"', 200)]:
            status, _, body = self.request(path, {"Range": "bytes=0-1", "If-Range": condition})
            self.assertEqual(status, expected)
            self.assertEqual(body, self.wheel[:2] if expected == 206 else self.wheel)

    def test_precompressed_mime_vary_and_representation_specific_etag(self):
        path = "/_ctm-assets/pyodide/1.0/core.wasm"
        _, identity, body = self.request(path)
        self.assertEqual(body, self.wasm)
        for accept, compressed in [("gzip", True), ("gzip;q=0", False),
                                   ("br, *;q=0.5", True), ("*;q=1,gzip;q=0", False)]:
            status, headers, body = self.request(path, {"Accept-Encoding": accept})
            self.assertEqual(status, 200)
            self.assertEqual(body, self.compressed if compressed else self.wasm)
            self.assertEqual(headers["Content-Type"], "application/wasm")
            self.assertEqual(headers["Vary"], "Accept-Encoding")
            if compressed:
                self.assertEqual(headers["Content-Encoding"], "gzip")
                self.assertNotEqual(headers["ETag"], identity["ETag"])
            else:
                self.assertNotIn("Content-Encoding", headers)
        status, _, _ = self.request(path, {"Accept-Encoding": "gzip", "If-None-Match": identity["ETag"]})
        self.assertEqual(status, 200)

    def test_encoding_preferences_and_unavailable_representations(self):
        wasm = "/_ctm-assets/pyodide/1.0/core.wasm"
        status, headers, body = self.request(wasm, {"Accept-Encoding": "gzip;q=0.1, identity;q=1"})
        self.assertEqual((status, body), (200, self.wasm))
        self.assertNotIn("Content-Encoding", headers)
        status, headers, body = self.request(wasm, {"Accept-Encoding": "gzip;q=1, identity;q=0"})
        self.assertEqual((status, body), (200, self.compressed))
        self.assertEqual(headers["Content-Encoding"], "gzip")
        for path, accept in [(wasm, "gzip;q=0, identity;q=0"),
                             (wasm, "*;q=0"),
                             ("/_ctm-assets/pyodide/1.0/module.mjs", "gzip, identity;q=0"),
                             ("/_ctm-assets/pyodide/1.0/package.whl", "gzip, identity;q=0")]:
            with self.subTest(path=path, accept=accept):
                status, headers, _ = self.request(path, {"Accept-Encoding": accept})
                self.assertEqual(status, 406)
                self.assertEqual(headers["Cache-Control"], "no-cache")
                self.check_headers(headers, assets=True)

    def test_head_and_empty_files(self):
        status, headers, body = self.request("/_ctm-assets/pyodide/1.0/package.whl",
                                             {"Range": "bytes=0-1"}, method="HEAD")
        self.assertEqual(status, 200)  # Range applies only to GET.
        self.assertEqual(int(headers["Content-Length"]), len(self.wheel))
        self.assertEqual(body, b"")
        status, headers, body = self.request("/_ctm-assets/pyodide/1.0/empty.whl")
        self.assertEqual((status, body), (200, b""))
        self.assertEqual(headers["Content-Length"], "0")

    def test_same_length_replacement_invalidates_etag(self):
        target = self.root / "replace.txt"
        target.write_bytes(b"first")
        _, before, _ = self.request("/replace.txt")
        target.write_bytes(b"other")
        status, after, body = self.request("/replace.txt", {"If-None-Match": before["ETag"]})
        self.assertEqual((status, body), (200, b"other"))
        self.assertNotEqual(before["ETag"], after["ETag"])

    def test_protocol_error_has_headers_before_a_path_is_parsed(self):
        with socket.create_connection(("127.0.0.1", self.server.server_port), timeout=5) as connection:
            connection.sendall(b"GET / HTTP/2.0\r\n\r\n")
            parts = []
            while part := connection.recv(8192):
                parts.append(part)
        raw = b"".join(parts)
        self.assertIn(b"505", raw)
        self.assertIn(b"Cross-Origin-Embedder-Policy: require-corp", raw)
        self.assertIn(b"Cache-Control: no-cache", raw)

    def test_malformed_target_returns_header_bearing_bad_request(self):
        # http.client validates this target itself; send raw bytes so this
        # regression reaches the actual server parser.
        with socket.create_connection(("127.0.0.1", self.server.server_port), timeout=5) as connection:
            connection.sendall(b"GET http://[ HTTP/1.1\r\nHost: localhost\r\n\r\n")
            parts = []
            while part := connection.recv(8192):
                parts.append(part)
        raw = b"".join(parts)
        self.assertIn(b"400 Bad Request", raw)
        self.assertIn(b"Cross-Origin-Opener-Policy: same-origin", raw)
        self.assertIn(b"Cross-Origin-Embedder-Policy: require-corp", raw)
        self.assertIn(b"Cross-Origin-Resource-Policy: cross-origin", raw)
        self.assertIn(b"Cache-Control: no-cache", raw)

    def test_directory_redirect_preserves_relative_assets_and_query(self):
        directory = self.root / "subdir"
        directory.mkdir(exist_ok=True)
        (directory / "index.html").write_text("subdirectory")
        for method in ["GET", "HEAD"]:
            status, headers, body = self.request("/subdir?view=exam", method=method)
            self.assertEqual(status, 301)
            self.assertEqual(headers["Location"], "/subdir/?view=exam")
            self.assertEqual(body, b"")
            self.check_headers(headers)
            self.assertEqual(headers["Cache-Control"], "no-cache")
        status, _, body = self.request("/subdir/")
        self.assertEqual((status, body), (200, b"subdirectory"))

    def test_symlink_loop_is_a_header_bearing_error(self):
        loop = self.root / "_ctm-assets" / "loop"
        try:
            loop.symlink_to(loop)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable on this platform")
        status, headers, _ = self.request("/_ctm-assets/loop")
        self.assertEqual(status, 403)
        self.check_headers(headers, assets=True)
        self.assertEqual(headers["Cache-Control"], "no-cache")

    def test_encoded_traversal_and_symlink_escape(self):
        status, _, _ = self.request("/%2e%2e/secret")
        self.assertEqual(status, 403)
        status, _, _ = self.request("/%00")
        self.assertEqual(status, 403)
        with tempfile.TemporaryDirectory() as outside:
            secret = Path(outside) / "secret.txt"
            secret.write_text("outside")
            link = self.root / "escape.txt"
            try:
                link.symlink_to(secret)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable on this platform")
            status, headers, body = self.request("/escape.txt")
            self.assertEqual(status, 403)
            self.assertNotIn(b"outside", body)
            self.check_headers(headers)


class OfflineMainTests(unittest.TestCase):
    def test_private_key_inside_document_root_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            key = root / "exam.key"
            key.write_text("private", encoding="utf-8")
            argv = ["serve.py", str(root), "--cert", str(root / "exam.crt"), "--key", str(key)]
            with patch.object(sys, "argv", argv), \
                    patch.object(sys, "stderr", new_callable=StringIO) as stderr, \
                    self.assertRaises(SystemExit) as raised:
                MODULE.main()
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("--key must be outside the served directory", stderr.getvalue())

    def test_private_key_outside_document_root_starts_tls(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "site"
            root.mkdir()
            cert, key = base / "exam.crt", base / "exam.key"
            argv = ["serve.py", str(root), "--cert", str(cert), "--key", str(key)]
            with patch.object(sys, "argv", argv), \
                    patch.object(MODULE.ssl, "SSLContext") as context_type, \
                    patch.object(MODULE, "TLSServer") as server_type:
                server_type.return_value.server_port = 8443
                server_type.return_value.serve_forever.side_effect = KeyboardInterrupt
                MODULE.main()
        context_type.return_value.load_cert_chain.assert_called_once_with(str(cert), str(key.resolve()))
        server_type.assert_called_once()


if __name__ == "__main__":
    unittest.main()


class OfflineHTTPSTests(unittest.TestCase):
    """The --cert/--key server the exam dry run uses."""

    def setUp(self):
        import shutil
        import ssl
        import subprocess
        if not shutil.which("openssl"):
            self.skipTest("openssl unavailable")
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        root = base / "site"
        root.mkdir()
        (root / "index.html").write_text("<h1>Exam</h1>", encoding="utf-8")
        cert, key = base / "cert.pem", base / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=127.0.0.1", "-keyout", str(key), "-out", str(cert)],
                       check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(cert), str(key))
        self.server = MODULE.TLSServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(root)), context)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.temp.cleanup()

    def get(self):
        import ssl
        client = ssl.create_default_context()
        client.check_hostname = False
        client.verify_mode = ssl.CERT_NONE
        connection = http.client.HTTPSConnection("127.0.0.1", self.server.server_port, timeout=5, context=client)
        try:
            connection.request("GET", "/")
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_an_idle_connection_does_not_stall_other_clients(self):
        idle = socket.create_connection(("127.0.0.1", self.server.server_port))
        try:
            status, headers, body = self.get()  # timed out after 5 s while the handshake ran in accept()
        finally:
            idle.close()
        self.assertEqual((status, body), (200, b"<h1>Exam</h1>"))
        self.assertEqual(headers["Cross-Origin-Embedder-Policy"], "require-corp")
