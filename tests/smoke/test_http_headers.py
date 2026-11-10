"""HTTP headers through the data plane's public API (DEM-783): Range and conditional requests reach the source, its
status and range headers come back, and nothing else crosses in either direction (see the README of
data-plane-public-api-v2)."""

import pytest
import requests

SIZE = 1000


@pytest.fixture(scope="module", params=["provider", "psnc"])
def edr(request, settings, participants, federated_catalog, run_id):
    """An EDR for an asset on data-source's root, so one transfer reaches both /ranges and the /data echo."""
    provider, consumer = participants[request.param], participants["consumer"]
    timeouts = settings["timeouts"]
    root = settings["asset_base_url"].rstrip("/").rsplit("/", 1)[0]
    asset_id = provider.publish(f"smoke-{run_id}-headers-{request.param}", root)
    try:
        offer = federated_catalog.find_offer(asset_id, timeouts["catalog_seconds"])
        agreement = consumer.negotiate(offer, timeouts["negotiation_seconds"])
        yield consumer.pull(offer["counter_party_address"], agreement, timeouts["transfer_seconds"])
    finally:
        provider.unpublish(asset_id)


def get(edr: dict, path: str, **headers) -> requests.Response:
    return requests.get(f"{edr['endpoint'].rstrip('/')}/{path}", timeout=30,
                        headers={"Authorization": edr["authorization"], **headers})


def test_range_returns_the_partial_content(edr):
    response = get(edr, f"ranges/{SIZE}", Range="bytes=10-19")

    assert response.status_code == 206, response.text[:300]
    assert response.headers["Content-Range"] == f"bytes 10-19/{SIZE}"
    assert response.content == bytes(range(10, 20))


def test_whole_object_advertises_ranges(edr):
    response = get(edr, f"ranges/{SIZE}")

    assert response.status_code == 200
    assert response.headers["Accept-Ranges"] == "bytes"
    assert response.headers["ETag"] == f'"ranges-{SIZE}"'
    assert len(response.content) == SIZE


def test_head_gives_the_size_before_the_download(edr):
    response = requests.head(f"{edr['endpoint'].rstrip('/')}/ranges/{SIZE}", headers={"Authorization": edr["authorization"]},
                             timeout=30)

    assert response.status_code == 200
    assert response.headers["Content-Length"] == str(SIZE)
    assert not response.content


def test_a_compressing_source_still_gives_the_length(edr):
    response = get(edr, f"gzip/{SIZE}")

    assert response.headers.get("Content-Length") == str(SIZE)
    assert response.content == bytes(i % 256 for i in range(SIZE))


def test_range_past_the_end_is_416(edr):
    response = get(edr, f"ranges/{SIZE}", Range=f"bytes={SIZE}-")

    assert response.status_code == 416
    assert response.headers["Content-Range"] == f"bytes */{SIZE}"


def test_only_allowed_request_headers_reach_the_source(edr):
    seen = get(edr, "data/echo", **{"Accept-Language": "pl", "Cookie": "session=1", "X-Api-Key": "consumer-key"}).json()["headers"]

    assert seen.get("accept-language") == "pl"
    assert "cookie" not in seen and "x-api-key" not in seen
    assert edr["authorization"] not in str(seen), "the EDR token must not reach the source"


def test_an_unreachable_source_is_not_named(settings, participants, federated_catalog, run_id):
    provider, consumer = participants["provider"], participants["consumer"]
    timeouts = settings["timeouts"]
    asset_id = provider.publish(f"smoke-{run_id}-headers-unreachable", "http://hidden-source.invalid/secret/path")
    try:
        offer = federated_catalog.find_offer(asset_id, timeouts["catalog_seconds"])
        agreement = consumer.negotiate(offer, timeouts["negotiation_seconds"])
        response = get(consumer.pull(offer["counter_party_address"], agreement, timeouts["transfer_seconds"]), "")
    finally:
        provider.unpublish(asset_id)

    assert response.status_code == 500
    assert "hidden-source" not in response.text and "secret" not in response.text
