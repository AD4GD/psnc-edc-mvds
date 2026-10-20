"""Resolves *.localhost to loopback, as browsers and curl do.

glibc without nss-myhostname (the default on WSL) does not, and every devstack URL is a
*.localhost name routed by Traefik on port 80. Loaded via PYTHONPATH by bin/configure-dataspace.
"""

import socket

_getaddrinfo = socket.getaddrinfo


def _getaddrinfo_localhost(host, *args, **kwargs):
    if isinstance(host, str) and host.endswith(".localhost"):
        host = "127.0.0.1"
    return _getaddrinfo(host, *args, **kwargs)


socket.getaddrinfo = _getaddrinfo_localhost
