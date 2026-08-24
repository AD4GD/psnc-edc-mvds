#!/usr/bin/env python3
"""Fake EDR endpoint for frontend work on the transfer path.

Mimics what the EDC connector public API actually returns, as established by L3a
(DEM-715, docs/range-through-public-api.md):

  * requires an Authorization header (401 without it),
  * responds 200 and propagates ONLY content-type,
  * sends no Content-Length (chunked), so the client cannot know the total size,
  * ignores a Range request header - the response is never 206.

Useful whenever the real stack cannot produce an EDR (see the STS/vault issue in
docs/range-through-public-api.md) and for L2b/L4/W4b frontend work, where the only
thing that matters is that the endpoint behaves like the connector.

  bin/serve-fake-edr.py                 # 16 MiB on http://127.0.0.1:8791
  SIZE_MB=512 PORT=9100 bin/serve-fake-edr.py

Serves:
  GET /            test page (defines window.__L2A__ with token and expected sha256)
  GET /protected   the payload, Authorization required
  GET /expected    sha256 of the payload, for integrity checks
"""
import hashlib, http.server, socketserver

import os

TOKEN = os.environ.get("EDR_TOKEN", "test-edr-token")
CHUNK = 64 * 1024
TOTAL = int(os.environ.get("SIZE_MB", "16")) * 1024 * 1024
PATTERN = bytes((i * 7 + 13) % 256 for i in range(CHUNK))
def _expected_digest():
    # inkrementalnie - inaczej przy SIZE_MB=3000 zbudowalibysmy 3 GB w RAM
    h = hashlib.sha256()
    sent = 0
    while sent < TOTAL:
        n = min(CHUNK, TOTAL - sent)
        h.update(PATTERN[:n])
        sent += n
    return h.hexdigest()


EXPECTED = _expected_digest()

PAGE = ("""<!doctype html><meta charset=utf8><title>L2a</title>
<h1>L2a - test FSA + Authorization</h1><pre id=out>gotowe do testow</pre>
<button id=pick>pick file</button>
<script>window.__L2A__ = {expected: "%s", token: "%s", total: %d};</script>
""" % (EXPECTED, TOKEN, TOTAL)).encode("utf-8")


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(PAGE)))
            self.end_headers()
            self.wfile.write(PAGE)
            return
        if self.path == "/expected":
            b = EXPECTED.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
            return
        if self.path == "/protected":
            if self.headers.get("Authorization") != TOKEN:
                body = b"missing or bad Authorization"
                self.send_response(401)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            # jak public API konektora: 200, tylko content-type, brak Content-Length
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            sent = 0
            while sent < TOTAL:
                n = min(CHUNK, TOTAL - sent)
                self.wfile.write(b"%X\r\n" % n + PATTERN[:n] + b"\r\n")
                sent += n
            self.wfile.write(b"0\r\n\r\n")
            return
        self.send_error(404)


socketserver.TCPServer.allow_reuse_address = True
PORT = int(os.environ.get("PORT", "8791"))
with socketserver.ThreadingTCPServer(("127.0.0.1", PORT), H) as httpd:
    print(f"fake EDR on http://127.0.0.1:{PORT}  size={TOTAL} sha256={EXPECTED}", flush=True)
    httpd.serve_forever()
