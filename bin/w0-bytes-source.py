#!/usr/bin/env python3
"""Provider-side data source serving payloads of a requested size.

W0 (harness timingowy) needs the provider to serve files of a controlled size.
The assets in this stack point at `jsonplaceholder` (5 kB, external) and
`src/data-source` has no size-parametrised endpoint, so neither can produce a
baseline across sizes.

Runs on a bare `python:3.13-slim` (stdlib only, no pip install) - see
`compose/w0.yaml`. The provider connector fetches from it by container name,
the same path real data takes, so nothing about the measurement is special-cased.

  GET /bytes/16MiB              the payload, streamed, Content-Length set
  GET /bytes/16MiB?rate=1Mbit   the same, paced to a link speed
  GET /sha256/16MiB             expected digest, for the integrity check in the harness
  GET /health                   readiness

Sizes accept `16MiB`, `1GiB`, `1024KiB`, `500MB` or a raw byte count. `rate` accepts
`0.5Mbit`, `10Mbit`, `500kbit` or a raw bits-per-second count, and shapes the whole
chain: the connector and consumer-backend both pass bytes through as they arrive,
so a slow source is what a slow provider link looks like from the other end.

S6 (DEM-704) break modes, for forced-disconnection tests. Both emulate a source
that dies mid-stream; they differ in *how* the client sees the death, which is
exactly the distinction S6 must survive:

  ?cut=N      send headers + the first N bytes, then close cleanly. Content-Length
              is set to N (not to the real size), so the client reads exactly N
              bytes and sees a legitimate EOF - no exception. This is the silent
              truncation: without a size oracle the object would be accepted as
              complete. S6 detects it by re-fetching and comparing.
  ?rst=N      send headers + the first N bytes, then RST the TCP connection
              (SO_LINGER=0). httpx raises - the hard-break path that makes
              s3transfer abort an in-flight multipart.
  ?failfirst=M apply the chosen break only to the first M /bytes/ requests served
              since the process started; request M+1 onwards is served whole.
              Lets a retry-and-succeed test express "the source died once".

  bin/w0-bytes-source.py            # port 8000
  PORT=9000 bin/w0-bytes-source.py
"""
import hashlib
import http.server
import os
import re
import socket
import socketserver
import struct
import sys
import time
from urllib.parse import parse_qs, urlparse

PORT = int(os.environ.get("PORT", "8000"))
CHUNK = 1024 * 1024

_UNITS = {
    "": 1, "b": 1,
    "k": 1000, "kb": 1000, "m": 1000**2, "mb": 1000**2, "g": 1000**3, "gb": 1000**3,
    "ki": 1024, "kib": 1024, "mi": 1024**2, "mib": 1024**2, "gi": 1024**3, "gib": 1024**3,
}

# One reusable block, so streaming a GiB costs a MiB of RAM. Deterministic and
# not trivially compressible - a run of zeroes would let any layer on the path
# cheat on the wire and make the numbers meaningless.
BLOCK = bytes((i * 2654435761 >> 13) & 0xFF for i in range(CHUNK))
# Doubled, so any chunk size can be sliced out with one wrap-around read. The
# payload is BLOCK repeated cyclically, which makes the bytes - and therefore the
# digest - independent of how the stream happens to be chunked. It has to be:
# rate limiting picks a smaller chunk, and a chunk-dependent payload would fail
# the integrity check for no reason at all.
BLOCK2 = BLOCK + BLOCK


_RATE_UNITS = {
    "": 1, "bit": 1, "bps": 1,
    "k": 1_000, "kbit": 1_000, "kbps": 1_000,
    "m": 1_000_000, "mbit": 1_000_000, "mbps": 1_000_000,
    "g": 1_000_000_000, "gbit": 1_000_000_000, "gbps": 1_000_000_000,
}


def parse_rate(text: str) -> float:
    """Bits per second from `1Mbit`, `0.5Mbit`, `500kbit` or a raw number."""
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([a-zA-Z]*)\s*", text)
    if not m:
        raise ValueError(f"cannot parse rate: {text!r}")
    unit = m.group(2).lower()
    if unit not in _RATE_UNITS:
        raise ValueError(f"unknown rate unit: {unit!r}")
    return float(m.group(1)) * _RATE_UNITS[unit]


def parse_size(text: str) -> int:
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([a-zA-Z]*)\s*", text)
    if not m:
        raise ValueError(f"cannot parse size: {text!r}")
    value, unit = float(m.group(1)), m.group(2).lower()
    if unit not in _UNITS:
        raise ValueError(f"unknown size unit: {unit!r}")
    return int(value * _UNITS[unit])


def digest_of(total: int) -> str:
    h = hashlib.sha256()
    sent = 0
    while sent < total:
        n = min(CHUNK, total - sent)
        h.update(BLOCK[:n])
        sent += n
    return h.hexdigest()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "w0-bytes-source"

    # Per-process counter of /bytes/ requests, for ?failfirst (S6 break tests).
    bytes_requests = 0

    def _text(self, code: int, body: str) -> None:
        payload = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _rst(self) -> None:
        """Abort the connection with a TCP RST instead of a clean FIN.

        A clean close (returning from the handler) tells the client the body is
        over; a RST tells it the transfer was cut. `SO_LINGER` with zero timeout
        makes the kernel discard the send buffer and send RST on close.
        """
        try:
            sock = self.connection
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        except OSError:
            pass
        self.close_connection = True
        self.connection.close()

    def _bytes_break(self, query: dict) -> tuple:
        """Break parameters for one /bytes/ request, or (None, None) for a clean one.

        Returns `(mode, n)` where mode is "cut" (clean EOF after n bytes) or
        "rst" (TCP RST after n bytes). `failfirst` limits the break to the first
        M /bytes/ requests served by this process, which is what lets a
        retry-and-succeed test say "the source died once, then recovered".
        """
        Handler.bytes_requests += 1
        failfirst = None
        raw_failfirst = (query.get("failfirst") or [""])[0]
        if raw_failfirst:
            try:
                failfirst = int(raw_failfirst)
            except ValueError:
                failfirst = None
            if failfirst is not None and Handler.bytes_requests > failfirst:
                return None, None

        raw_cut = (query.get("cut") or [""])[0]
        if raw_cut:
            try:
                return "cut", max(0, int(raw_cut))
            except ValueError:
                return None, None
        raw_rst = (query.get("rst") or [""])[0]
        if raw_rst:
            try:
                return "rst", max(0, int(raw_rst))
            except ValueError:
                return None, None
        return None, None

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        query = parse_qs(parsed.query)

        self.rate_bps = None
        raw_rate = (query.get("rate") or [""])[0]
        if raw_rate:
            try:
                self.rate_bps = parse_rate(raw_rate)
            except ValueError as exc:
                self._text(400, f"{exc}\n")
                return
            if self.rate_bps <= 0:
                self._text(400, "rate must be positive\n")
                return

        if path in ("/health", ""):
            self._text(200, "ok\n")
            return

        for prefix, handler in (("/bytes/", self._serve_bytes), ("/sha256/", self._serve_digest)):
            if path.startswith(prefix):
                try:
                    total = parse_size(path[len(prefix):])
                except ValueError as exc:
                    self._text(400, f"{exc}\n")
                    return
                handler(total)
                return

        self._text(404, "use /bytes/<size>, /sha256/<size> or /health\n")

    def _serve_digest(self, total: int) -> None:
        self._text(200, digest_of(total) + "\n")

    def _serve_bytes(self, total: int) -> None:
        rate_bps = getattr(self, "rate_bps", None)
        # Small enough chunks that pacing is smooth rather than bursty: ~20 per
        # second at the requested rate, never below 4 KiB.
        chunk = CHUNK if not rate_bps else max(4096, min(CHUNK, int(rate_bps / 8 / 20)))

        # S6 break modes. "cut" advertises exactly the truncated length, so the
        # client sees a clean EOF with no exception - the silent truncation that
        # S6 must catch by re-fetching. "rst" aborts the TCP connection, the
        # hard-break path. `total` here is the *real* payload size; the break
        # decides how much of it the client actually gets.
        break_mode, break_at = self._bytes_break(parse_qs(urlparse(self.path).query))

        if break_mode == "cut":
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(min(break_at, total)))
            self.end_headers()
            sent = 0
            while sent < min(break_at, total):
                n = min(chunk, min(break_at, total) - sent)
                offset = sent % CHUNK
                try:
                    self.wfile.write(BLOCK2[offset:offset + n])
                except (BrokenPipeError, ConnectionResetError):
                    return
                sent += n
            return

        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(total))
        self.end_headers()

        sent = 0
        started = time.monotonic()
        # No logging inside the loop: P3 lists "nie logowac w petli czytania
        # strumienia" among the traps, and it would also distort the timing.
        while sent < total:
            n = min(chunk, total - sent)
            offset = sent % CHUNK
            try:
                self.wfile.write(BLOCK2[offset:offset + n])
            except (BrokenPipeError, ConnectionResetError):
                return
            sent += n
            if rate_bps:
                # Pace against total bytes sent, not per chunk, so the average
                # rate holds even when a write blocks longer than its slot.
                due = started + (sent * 8) / rate_bps
                delay = due - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
            if break_mode == "rst" and sent >= break_at:
                self._rst()
                return

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    print(f"w0-bytes-source listening on 0.0.0.0:{PORT}", flush=True)
    Server(("0.0.0.0", PORT), Handler).serve_forever()  # nosec
