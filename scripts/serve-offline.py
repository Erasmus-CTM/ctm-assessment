#!/usr/bin/env python3
"""Serve a built CTM site with exam headers, static gzip and byte ranges.

Standard library only (Python 3.12 or newer). Ships in the offline website ZIP
as serve.py for exam IT; also the CI dry-run server. HTTP/1.1 with keep-alive;
each file's strong ETag is computed once per file version (path, inode, size,
modification and change times of the opened file). Assets are recognised by a
`_ctm-assets` path segment, so a site served below a prefix (for example
/dept/python/) keeps their CORS and immutable-cache headers. Production exam
deployment still needs a certificate trusted by the exam machines and the
real browser/configuration dry run (docs/exam-server.md).
"""
import argparse
import errno
from functools import partial
import hashlib
import io
import os
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import select
import ssl
import threading
import time
from urllib.parse import quote, unquote, urlsplit

COMPRESSIBLE = {".wasm", ".js", ".mjs", ".json", ".css"}
MIME = {".wasm": "application/wasm", ".mjs": "text/javascript",
        ".js": "text/javascript", ".whl": "application/octet-stream",
        ".zip": "application/zip"}
IMMUTABLE = "public, max-age=31536000, immutable"
ASSET_SEGMENT = "_ctm-assets"


class _DeadlineReader(io.RawIOBase):
    """Apply one monotonic deadline across every socket read in a header block."""

    def __init__(self, source, connection):
        super().__init__()
        self.source = source
        self.connection = connection
        self.deadline = None

    def readable(self):
        return True

    def start(self, timeout):
        self.deadline = time.monotonic() + timeout

    def readinto(self, buffer):
        if self.deadline is not None:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("request header deadline exceeded")
            # Socket timeouts otherwise restart whenever another byte arrives.
            self.connection.settimeout(remaining)
        return self.source.readinto(buffer)

    def close(self):
        try:
            self.source.close()
        finally:
            super().close()


def _tls_handshake(connection, timeout):
    """Complete a nonblocking TLS handshake within one monotonic deadline."""
    deadline = time.monotonic() + timeout
    connection.setblocking(False)
    while True:
        try:
            connection.do_handshake()
            return
        except ssl.SSLWantReadError:
            readers, writers = [connection], []
        except ssl.SSLWantWriteError:
            readers, writers = [], [connection]
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("TLS handshake deadline exceeded")
        readable, writable, _ = select.select(readers, writers, [], remaining)
        if not readable and not writable:
            raise TimeoutError("TLS handshake deadline exceeded")


class DigestCache:
    """sha256 of a file version, keyed by what changes when the file is
    replaced or rewritten: path, device, inode, size, mtime_ns and ctime_ns of
    the opened file (os.fstat), so the tag always describes the bytes served."""

    def __init__(self, limit=20000):
        self.limit = limit
        self.entries = {}
        self.lock = threading.Lock()

    def digest(self, path, source):
        info = os.fstat(source.fileno())
        # A coarse timestamp cannot identify two same-size writes in one tick.
        cacheable = info.st_mtime_ns % 1_000_000 != 0 and info.st_ctime_ns % 1_000_000 != 0
        key = (str(path), info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        with self.lock:
            cached = self.entries.get(key)
        if cacheable and cached is not None:
            return cached
        digest = hashlib.sha256()
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
        source.seek(0)
        value = (digest.hexdigest(), info.st_size)
        if not cacheable:
            return value
        with self.lock:
            if len(self.entries) >= self.limit:
                self.entries.clear()
            self.entries[key] = value
        return value


DIGESTS = DigestCache()


def encoding_preferences(value):
    """Parse gzip preference plus explicit identity preference/refusal."""
    encodings = {}
    for item in value.lower().split(","):
        fields = item.strip().split(";")
        if not fields[0]:
            continue
        quality = 1.0
        for parameter in fields[1:]:
            name, _, raw = parameter.strip().partition("=")
            if name == "q":
                try:
                    quality = float(raw)
                except ValueError:
                    quality = 0.0
        encodings[fields[0]] = quality if 0 <= quality <= 1 else 0
    gzip_quality = encodings.get("gzip", encodings.get("*", 0))
    identity_quality = encodings.get("identity", 0 if encodings.get("*") == 0 else None)
    return gzip_quality, identity_quality


def byte_range(value, size):
    """One byte range; ignore unknown units/multipart, reject bad byte syntax."""
    if not value.startswith("bytes=") or "," in value:
        return None
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", value)
    if not match or not any(match.groups()) or not size:
        raise ValueError("unsatisfiable byte range")
    start, end = match.groups()
    if not start:
        count = int(end)
        if not count:
            raise ValueError("empty suffix")
        return max(0, size - count), size - 1
    start = int(start)
    end = min(int(end), size - 1) if end else size - 1
    if start >= size or end < start:
        raise ValueError("unsatisfiable byte range")
    return start, end


class OfflineHandler(SimpleHTTPRequestHandler):
    """Serve contained regular files only, with headers also on error paths."""

    # Keep-alive: a page loads hundreds of assets. Each request line and its
    # complete headers share this deadline, so intermittent bytes cannot keep
    # a connection slot forever. The same duration preserves the idle limit.
    protocol_version = "HTTP/1.1"
    timeout = 60
    header_timeout = 60
    rbufsize = 0

    def setup(self):
        super().setup()
        self._deadline_reader = _DeadlineReader(self.rfile, self.connection)
        self.rfile = io.BufferedReader(self._deadline_reader)

    def _finish_header_read(self):
        if self._deadline_reader.deadline is not None:
            self._deadline_reader.deadline = None
            self.connection.settimeout(self.timeout)

    def handle_one_request(self):
        self._deadline_reader.start(self.header_timeout)
        try:
            super().handle_one_request()
        finally:
            # Covers an incomplete/oversized request line, which never reaches
            # parse_request. A normal parse clears the deadline before serving.
            self._finish_header_read()

    def parse_request(self):
        try:
            return super().parse_request()
        finally:
            self._finish_header_read()

    def send_error(self, code, message=None, explain=None):
        # parse_request can reject a malformed version before assigning it.
        # The stdlib then retains HTTP/0.9, which suppresses all headers.
        # This server requires an HTTP response with isolation even on errors.
        if self.request_version == "HTTP/0.9":
            self.request_version = "HTTP/1.0"
        super().send_error(code, message, explain)

    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
        # Local scripts need workers, WebAssembly and generated Quarto code.
        self.send_header("Content-Security-Policy",
                         "default-src 'self' data: blob:; script-src 'self' 'unsafe-inline' 'unsafe-eval' blob: data:; "
                         "style-src 'self' 'unsafe-inline' data:; worker-src 'self' blob:; "
                         "object-src 'none'; base-uri 'self'; form-action 'self'")
        if self.is_asset():
            self.send_header("Access-Control-Allow-Origin", "*")
        if not getattr(self, "_cache_sent", False):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def is_asset(self):
        # Also applies to encoded paths and errors below the asset directory.
        try:
            segments = unquote(urlsplit(getattr(self, "path", "")).path).split("/")
            return ASSET_SEGMENT in segments[:-1]
        except ValueError:
            return False

    def do_GET(self):
        self.serve_file(head=False)

    def do_HEAD(self):
        self.serve_file(head=True)

    def handle_expect_100(self):
        # No interim 100 Continue: the body a client would then send is never
        # read, and the connection closes after the response (below).
        self.close_connection = True
        return True

    def serve_file(self, *, head):
        self._cache_sent = False
        # GET and HEAD carry no body here. A request that announces one would
        # leave its bytes on a kept-alive connection, read as the next request
        # (a smuggled request): answer, then close.
        if self.headers.get("Transfer-Encoding") or self.headers.get("Expect") or \
                self.headers.get("Content-Length", "0").strip() not in ("", "0"):
            self.close_connection = True
        if self.request_version == "HTTP/0.9":
            self.send_error(HTTPStatus.HTTP_VERSION_NOT_SUPPORTED)
            return
        root = Path(self.directory).resolve()
        try:
            target = urlsplit(self.path)
            request_path = unquote(target.path)
        except ValueError:
            self.send_error(HTTPStatus.BAD_REQUEST)
            return
        # Reject traversal instead of normalizing it into a different resource.
        if "\x00" in request_path or "\\" in request_path or ".." in request_path.split("/"):
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        try:
            candidate = (root / request_path.lstrip("/")).resolve()
            try:
                # Python 3.13 resolves a symlink loop without an error unless strict.
                candidate.resolve(strict=True)
            except OSError as error:
                if error.errno == errno.ELOOP:
                    raise
            if not candidate.is_relative_to(root):
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            if candidate.is_dir():
                if not request_path.endswith("/"):
                    # A relative, encoded location cannot redirect to another
                    # host even when the request contains an encoded slash.
                    location = quote("/" + request_path.lstrip("/"), safe="/") + "/"
                    if target.query:
                        location += "?" + quote(target.query, safe="=&;%:+,?/@")
                    self.send_response(HTTPStatus.MOVED_PERMANENTLY)
                    self.send_header("Location", location)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                candidate = (candidate / "index.html").resolve()
            if not candidate.is_relative_to(root) or not candidate.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
        except (OSError, RuntimeError):
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        content_type = MIME.get(candidate.suffix.lower()) or self.guess_type(str(candidate))
        vary = candidate.suffix.lower() in COMPRESSIBLE
        compressed = False
        gzip_quality, identity_quality = encoding_preferences(self.headers.get("Accept-Encoding", ""))
        if vary and gzip_quality > 0 and (identity_quality is None or gzip_quality >= identity_quality):
            try:
                gz = Path(str(candidate) + ".gz").resolve()
                if gz.is_relative_to(root) and gz.is_file():
                    candidate, compressed = gz, True
            except (OSError, RuntimeError):
                self.send_error(HTTPStatus.FORBIDDEN)
                return
        if not compressed and identity_quality == 0:
            self.send_error(HTTPStatus.NOT_ACCEPTABLE)
            return
        try:
            source = candidate.open("rb")
        except OSError:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        with source:
            # Tag the actual selected representation: never reuse a stale tag
            # when a same-length file is replaced or when gzip is negotiated.
            digest, size = DIGESTS.digest(candidate, source)
            etag = '"' + digest + '"'
            condition = self.headers.get("If-None-Match")
            not_modified = condition is not None and (
                condition.strip() == "*" or
                any(tag.strip().removeprefix("W/") == etag for tag in condition.split(",")))
            status = HTTPStatus.NOT_MODIFIED if not_modified else HTTPStatus.OK
            selected = None
            if not head and not not_modified and "Range" in self.headers:
                # If-Range dates cannot prove this content hash unchanged.
                if self.headers.get("If-Range", etag).strip() == etag:
                    try:
                        selected = byte_range(self.headers["Range"], size)
                    except ValueError:
                        self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                        self.send_header("Content-Range", f"bytes */{size}")
                        self.send_header("Content-Length", "0")
                        self.send_header("ETag", etag)
                        self.end_headers()
                        return
                    if selected is not None:
                        status = HTTPStatus.PARTIAL_CONTENT
            self.send_response(status)
            self.send_header("ETag", etag)
            self.send_header("Accept-Ranges", "bytes")
            if vary:
                self.send_header("Vary", "Accept-Encoding")
            if compressed:
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Cache-Control", IMMUTABLE if self.is_asset() else "no-cache")
            self._cache_sent = True
            if not_modified:
                self.end_headers()
                return
            self.send_header("Content-Type", content_type)
            if selected:
                start, end = selected
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                count = end - start + 1
                source.seek(start)
            else:
                count = size
            self.send_header("Content-Length", str(count))
            self.end_headers()
            if not head:
                while count:
                    data = source.read(min(count, 1024 * 1024))
                    if not data:
                        # The file shrank while it was served: fewer bytes
                        # than Content-Length promised. Close, so the client
                        # cannot read the next response as this body.
                        self.close_connection = True
                        break
                    self.wfile.write(data)
                    count -= len(data)


class OfflineServer(ThreadingHTTPServer):
    """Bound simultaneous connections, including idle keep-alive and TLS handshakes."""

    def __init__(self, address, handler, *, connections=256):
        self.slots = threading.BoundedSemaphore(connections)
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class TLSServer(OfflineServer):
    """HTTPS with the TLS handshake in each request's own thread: done in
    accept() on the main thread, one client that connects and sends nothing
    would stall every other client."""

    handshake_timeout = 30

    def __init__(self, address, handler, context, *, connections=256):
        self.context = context
        super().__init__(address, handler, connections=connections)

    def get_request(self):
        connection, address = self.socket.accept()
        return self.context.wrap_socket(connection, server_side=True, do_handshake_on_connect=False), address

    def finish_request(self, request, client_address):
        try:
            _tls_handshake(request, self.handshake_timeout)
        except (OSError, ssl.SSLError):
            return
        request.settimeout(None)
        super().finish_request(request, client_address)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", default="_site-exam")
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--cert", help="PEM certificate (trusted by exam machines)")
    parser.add_argument("--key", help="PEM private key")
    parser.add_argument("--connections", type=int, default=256, help="maximum open connections")
    args = parser.parse_args()
    if args.connections < 1:
        parser.error("--connections must be positive")
    if bool(args.cert) != bool(args.key):
        parser.error("--cert and --key must be supplied together")
    directory = Path(args.directory).resolve()
    if not directory.is_dir():
        parser.error(f"not a directory: {directory}")
    handler = partial(OfflineHandler, directory=str(directory))
    if args.cert:
        key = Path(args.key).resolve()
        if key.is_relative_to(directory):
            parser.error("--key must be outside the served directory; every file below it is public")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(args.cert, str(key))
        server, scheme = TLSServer((args.bind, args.port), handler, context, connections=args.connections), "https"
    else:
        server, scheme = OfflineServer((args.bind, args.port), handler, connections=args.connections), "http"
    with server:
        print(f"Serving {directory} at {scheme}://{args.bind}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
