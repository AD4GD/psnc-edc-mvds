"""Requests to addresses that participants name: their DID documents, wallets and connectors.

Only HTTPS and public addresses are contacted, so that nobody can use the hub to reach services
inside the operator's network. PTF_ALLOW_INSECURE_ENDPOINTS lifts both limits for local development.
"""
import asyncio
import ipaddress
import json
import socket
from typing import Any, Optional
from urllib.parse import urlsplit

import httpx
from api.core.settings import PtfSettings

TIMEOUT_SECONDS = 10
MAX_BYTES = 256 * 1024


class OutboundError(Exception):
    """The address may not be contacted or did not answer; the message is fit for the portal."""


def is_permitted_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
        host, _ = parts.hostname, parts.port
    except ValueError:
        return False
    schemes = ("https", "http") if PtfSettings.allow_insecure_endpoints else ("https",)
    return parts.scheme in schemes and bool(host) and not parts.username and not parts.password


async def resolve(host: str, port: int) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [info[4][0] for info in infos]


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return ip.is_global and not ip.is_multicast


class GuardedTransport(httpx.AsyncHTTPTransport):
    """Connects to the very address it checked, so that a second DNS answer cannot redirect it."""

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if not is_permitted_url(str(request.url)):
            raise OutboundError(f"{request.url} is not a permitted address: HTTPS is required (13.2).")
        if PtfSettings.allow_insecure_endpoints:
            return await super().handle_async_request(request)
        host = request.url.host
        try:
            addresses = await resolve(host, request.url.port or 443)
        except OSError as e:
            raise OutboundError(f"The host {host} cannot be found.") from e
        if not addresses or not all(_is_public(a) for a in addresses):
            raise OutboundError(f"The host {host} has no public address.")
        request.extensions = {**request.extensions, "sni_hostname": host}
        request.url = request.url.copy_with(host=addresses[0])
        return await super().handle_async_request(request)


async def request(method: str, url: str, *, headers: Optional[dict] = None, body: Any = None) -> httpx.Response:
    """Redirects are not followed, and an answer longer than MAX_BYTES is refused."""
    try:
        async with httpx.AsyncClient(transport=GuardedTransport(), timeout=TIMEOUT_SECONDS) as client:
            async with client.stream(method, url, headers=headers, json=body) as response:
                content = b""
                async for chunk in response.aiter_bytes():
                    content += chunk
                    if len(content) > MAX_BYTES:
                        raise OutboundError(f"The answer from {url} is too long.")
                # Decoded already, so the encoding headers no longer describe the content.
                kept = [(k, v) for k, v in response.headers.items() if k not in ("content-encoding", "content-length", "transfer-encoding")]
                return httpx.Response(response.status_code, headers=kept, content=content)
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise OutboundError(f"No answer from {url}.") from e


async def get_json(url: str) -> Any:
    response = await request("GET", url, headers={"Accept": "application/did+json, application/json"})
    if response.status_code != 200:
        raise OutboundError(f"{url} answered {response.status_code}.")
    try:
        return json.loads(response.content)
    except ValueError as e:
        raise OutboundError(f"{url} did not return JSON.") from e
