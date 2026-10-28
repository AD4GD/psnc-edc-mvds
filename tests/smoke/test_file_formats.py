"""Downloads keep their format: data-source samples, published with a declared content type,
reach both of the data dashboard's download lanes with what is needed to name the file.

- Local: the dashboard pulls through the provider's data plane in the browser and names the file
  from the offer's declared type and the response Content-Type. The tests check that the offer
  carries the declared type and that the data plane passes bytes and Content-Type through.
- Storage: consumer-backend is called back with the declared type, as the dashboard composes the
  callback, and stores the payload; the stored object's name and content type are checked.

The naming rules are under "File Type Handling" in src/consumer-backend-py/README.md.
"""
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse

import pytest
import requests

PNG = b"\x89PNG\r\n\x1a\n"
ZIP = b"PK\x03\x04"


@dataclass(frozen=True)
class Format:
    source: str              # path under formats_base_url
    declared: Optional[str]  # the asset's contenttype; the asset editor defaults to application/json
    served: str              # media type data-source answers with
    extension: str           # expected at the end of the stored object's name
    stored: str              # expected media type of the stored object
    magic: bytes             # how the payload starts


FORMATS = {
    "png-untyped-source": Format("untyped/png", "image/png", "application/octet-stream", ".png", "image/png", PNG),
    "mmzx-untyped-source": Format("untyped/mmzx", "application/x-mmzx", "application/octet-stream",
                                  ".mmzx", "application/x-mmzx", ZIP),
    "png-declared-as-json": Format("untyped/png", "application/json", "application/octet-stream", ".png", "image/png", PNG),
    "csv-declared-as-json": Format("csv", "application/json", "text/csv", ".csv", "text/csv", b"Column 1"),
    "png-undeclared": Format("sample/png", None, "image/png", ".png", "image/png", PNG),
}

# psnc is a tenant of the virtual connector, so both kinds of provider data plane are covered.
CASES = [(provider, name) for provider in ("provider", "psnc") for name in FORMATS]
CASE_IDS = [f"{provider}-{name}" for provider, name in CASES]


def media_type(content_type: Optional[str]) -> str:
    return (content_type or "").split(";")[0].strip().lower()


@pytest.fixture(scope="module")
def offers(settings, participants, federated_catalog, run_id):
    """Every format at every provider, published first so that one crawl picks them all up."""
    published = {}
    try:
        for provider, name in CASES:
            asset_id = f"smoke-{run_id}-{provider}-{name}"
            fmt = FORMATS[name]
            participants[provider].publish(asset_id, f"{settings['formats_base_url']}/{fmt.source}",
                                           content_type=fmt.declared)
            published[provider, name] = asset_id
        timeout = settings["timeouts"]["catalog_seconds"]
        yield {case: federated_catalog.find_offer(asset_id, timeout) for case, asset_id in published.items()}
    finally:
        for (provider, _), asset_id in published.items():
            participants[provider].unpublish(asset_id)


@pytest.fixture(scope="module")
def consumer(participants, consumer_backend):
    return participants[consumer_backend.participant]


@pytest.fixture(scope="module")
def agreement(settings, consumer, offers):
    """One agreement per case, shared by its local and storage test."""
    agreements = {}

    def negotiated(case) -> str:
        if case not in agreements:
            agreements[case] = consumer.negotiate(offers[case], settings["timeouts"]["negotiation_seconds"])
        return agreements[case]

    return negotiated


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_local_download_gets_declared_type_and_source_bytes(settings, consumer, offers, agreement, case):
    fmt = FORMATS[case[1]]
    offer = offers[case]
    assert offer["content_type"] == fmt.declared

    edr = consumer.pull(offer["counter_party_address"], agreement(case), settings["timeouts"]["transfer_seconds"])
    response = requests.get(edr["endpoint"], headers={"Authorization": edr["authorization"]}, timeout=30)

    assert response.status_code == 200, response.text[:500]
    assert media_type(response.headers.get("Content-Type")) == fmt.served
    assert response.content.startswith(fmt.magic)


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_storage_names_object_by_format(settings, consumer, consumer_backend, offers, agreement, case):
    fmt = FORMATS[case[1]]
    offer = offers[case]
    timeout = settings["timeouts"]["transfer_seconds"]

    transfer_id = consumer.start_transfer(offer["counter_party_address"], agreement(case), timeout,
                                          [consumer_backend.callback(consumer.name, offer["content_type"])])
    consumer_backend.wait_stored(transfer_id, timeout)
    url = consumer_backend.download_url(transfer_id)
    object_name = urlparse(url).path.rsplit("/", 1)[-1]
    stored = requests.get(url, timeout=30)

    assert object_name.endswith(fmt.extension), object_name
    assert stored.status_code == 200, stored.text[:500]
    assert media_type(stored.headers.get("Content-Type")) == fmt.stored
    assert stored.content.startswith(fmt.magic)
