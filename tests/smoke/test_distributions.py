"""The DCAT distribution model end to end (src/edc-connector/extensions/dcat-distributions/README.md): the catalog
entries for both DataAddress flags, no source URL in any catalog, the PULL and PUSH conventions a plain EDC consumer
uses, and a consumer-backend bundle with one broken source.

The provider publishes three assets with the same two distributions, each served by data-source's echo endpoint
under its own path, so every response shows which source the data plane called.
"""

import json

import pytest
import requests

from dataspace_client import DCAT_NS, DCT_NS, EDC_NS, as_list, jsonld_get, jsonld_value, poll

DISTRIBUTIONS = [
    {"@id": "first", "dct:title": "First", "dct:description": "the first part", "dcat:mediaType": "application/json"},
    {"@id": "urn:part:second", "dct:title": "Second", "dcat:mediaType": "application/json"},
]
# baseUrlDownloadable, proxyPath
FLAGS = {"downloadable": ("true", "false"), "hidden": ("false", "false"), "hidden-custom-path": ("false", "true")}
TRANSFER_TYPES = {"HttpData-PULL", "HttpData-PUSH"}


def source_url(settings, path: str) -> str:
    return f"{settings['asset_base_url'].rstrip('/')}/{path}"


@pytest.fixture(scope="module")
def prefix(run_id) -> str:
    return f"smoke-{run_id}-dist"


@pytest.fixture(scope="module")
def offers(settings, participants, federated_catalog, prefix):
    """Asset name -> catalog offer: one per pair of flags, and "bundle", whose second source is broken."""
    provider = participants["provider"]
    ids = {}
    for name, (downloadable, proxy_path) in {**FLAGS, "bundle": ("false", "false")}.items():
        urls = {d["@id"]: source_url(settings, f"{prefix}/{name}/{d['@id']}") for d in DISTRIBUTIONS}
        if name == "bundle":
            urls["urn:part:second"] = settings["asset_base_url"].rstrip("/").rsplit("/", 1)[0] + "/no-such-path"
        ids[name] = provider.publish(
            f"{prefix}-{name}", source_url(settings, f"{prefix}/{name}/base"),
            properties={"dct:title": f"{prefix}-{name}", "dcat:distribution": DISTRIBUTIONS},
            data_address={"baseUrlDownloadable": downloadable, "proxyPath": proxy_path,
                          "distributionUrls": json.dumps(urls)})
    try:
        timeout = settings["timeouts"]["catalog_seconds"]
        yield {name: federated_catalog.find_offer(asset_id, timeout) for name, asset_id in ids.items()}
    finally:
        for asset_id in ids.values():
            provider.unpublish(asset_id)


@pytest.fixture(scope="module")
def agreements(settings, participants, offers):
    consumer = participants["consumer"]
    return {name: consumer.negotiate(offer, settings["timeouts"]["negotiation_seconds"]) for name, offer in offers.items()}


@pytest.fixture(scope="module")
def edrs(settings, participants, offers, agreements):
    consumer = participants["consumer"]
    timeout = settings["timeouts"]["transfer_seconds"]
    return {name: consumer.pull(offers[name]["counter_party_address"], agreements[name], timeout) for name in FLAGS}


def entries(dataset: dict) -> list:
    return as_list(jsonld_get(dataset, "distribution", DCAT_NS))


def value(entry: dict, term: str, namespace: str):
    return jsonld_value(jsonld_get(entry, term, namespace))


def source_of(entry: dict):
    return value(entry, "sourceDistribution", EDC_NS)


def get(edr: dict, path: str = "") -> requests.Response:
    url = f"{edr['endpoint'].rstrip('/')}/{path}" if path else edr["endpoint"]
    return requests.get(url, headers={"Authorization": edr["authorization"]}, timeout=30)


def echoed_path(response: requests.Response) -> str:
    assert response.status_code == 200, response.text[:300]
    return response.json()["extra_path"]


@pytest.mark.parametrize("name,generic", [("downloadable", True), ("hidden", False), ("hidden-custom-path", True)])
def test_catalog_entries_follow_the_flags(participants, offers, name, generic):
    dataset = participants["consumer"].dataset(offers[name])
    sources = [entry for entry in entries(dataset) if source_of(entry)]
    generics = [entry for entry in entries(dataset) if not source_of(entry)]

    # every entry is valid DSP 2025-1: a transfer type and the connector's access service
    for entry in entries(dataset):
        assert value(entry, "format", DCT_NS) in TRANSFER_TYPES
        assert jsonld_get(entry, "accessService", DCAT_NS)
    assert {(source_of(entry), value(entry, "format", DCT_NS)) for entry in sources} == \
        {(d["@id"], t) for d in DISTRIBUTIONS for t in TRANSFER_TYPES}
    first = next(entry for entry in sources if source_of(entry) == "first")
    assert value(first, "title", DCT_NS) == "First"
    assert value(first, "description", DCT_NS) == "the first part"
    assert {value(entry, "format", DCT_NS) for entry in generics} == (TRANSFER_TYPES if generic else set())
    # the flags the data plane enforces, published for consumer UIs
    assert jsonld_value(jsonld_get(dataset, "proxyPath", EDC_NS)) == FLAGS[name][1]
    assert jsonld_value(jsonld_get(dataset, "baseUrlDownloadable", EDC_NS)) == FLAGS[name][0]


def federated_datasets(federated_catalog, prefix) -> list:
    response = requests.post(federated_catalog.url, timeout=30, headers=federated_catalog.headers, data=json.dumps({
        "@context": ["https://w3id.org/edc/connector/management/v2"], "@type": "QuerySpec", "limit": 1000,
        "filterExpression": [{"@type": "Criterion", "operandLeft": "*", "operator": "text:contains", "operandRight": prefix}]}))
    response.raise_for_status()
    return [dataset for catalog in as_list(response.json()) for dataset in as_list(jsonld_get(catalog, "dataset", DCAT_NS))]


def test_no_source_url_leaves_the_provider(settings, participants, federated_catalog, offers, prefix):
    consumer = participants["consumer"]
    responses = {
        "Federated Catalog": json.dumps(federated_datasets(federated_catalog, prefix)),
        "DSP catalog": json.dumps(consumer.catalog(offers["downloadable"])),
        **{f"dataset/request {name}": json.dumps(consumer.dataset(offer)) for name, offer in offers.items()},
    }

    host = settings["asset_base_url"].split("/")[2]
    for where, body in responses.items():
        assert prefix in body, f"{where} does not contain the test assets"
        assert host not in body, f"{where} reveals a source URL"


def test_federated_catalog_keeps_whole_entries(federated_catalog, offers, prefix):
    dataset = next(d for d in federated_datasets(federated_catalog, prefix) if d["@id"] == offers["downloadable"]["asset_id"])
    first = next(entry for entry in entries(dataset) if source_of(entry) == "first")
    assert value(first, "description", DCT_NS) == "the first part"
    assert value(first, "mediaType", DCAT_NS) is not None


@pytest.mark.parametrize("name", list(FLAGS))
def test_pull_reads_the_chosen_distribution(edrs, prefix, name):
    edr = edrs[name]
    assert echoed_path(get(edr, "distributions/first")) == f"{prefix}/{name}/first"
    assert echoed_path(get(edr, "distributions/urn:part:second")) == f"{prefix}/{name}/urn:part:second"


def test_pull_without_a_choice_follows_the_base_url_flag(edrs, prefix):
    assert echoed_path(get(edrs["downloadable"])) == f"{prefix}/downloadable/base"
    for name in ("hidden", "hidden-custom-path"):
        refused = get(edrs[name])
        assert refused.status_code == 400
        assert "first" in refused.text and "urn:part:second" in refused.text, "the 400 lists the distribution ids"


@pytest.mark.parametrize("path", ["distributions/unknown", "distributions/first/more", "distributions", "../first"])
def test_pull_rejects_unknown_paths(edrs, path):
    assert get(edrs["hidden"], path).status_code in (400, 404)


def test_custom_path_needs_the_proxy_path_flag(edrs, prefix):
    assert get(edrs["downloadable"], "sub/file").status_code == 404
    assert get(edrs["hidden"], "sub/file").status_code == 404
    # with proxyPath a custom path stays under the base URL, even when the base URL itself is not downloadable
    assert echoed_path(get(edrs["hidden-custom-path"], "sub/file")) == f"{prefix}/hidden-custom-path/base/sub/file"


def sink(settings):
    sink_url, public_url = settings.get("sink_url"), settings.get("sink_public_url")
    if not sink_url or not public_url:
        pytest.skip("no sink_url / sink_public_url in the smoke config")
    return sink_url.rstrip("/"), public_url.rstrip("/")


def test_push_sends_the_selected_distribution(settings, participants, offers, agreements, prefix):
    sink_url, public_url = sink(settings)
    consumer = participants["consumer"]
    address = offers["hidden"]["counter_party_address"]
    for distribution in ("first", "urn:part:second"):
        key = f"{prefix}/push/{distribution}"
        transfer_id = consumer.push(address, agreements["hidden"], f"{sink_url}/{key}", distribution)

        def received():
            r = requests.get(f"{public_url}/{key}", timeout=10)
            return r.json() if r.ok else None

        body = poll(f"PUSH of {distribution} to the sink", received, settings["timeouts"]["transfer_seconds"])
        assert body["extra_path"] == f"{prefix}/hidden/{distribution}"
        poll(f"PUSH of {distribution} to complete", lambda: consumer.transfer_state(transfer_id) == "COMPLETED",
             settings["timeouts"]["transfer_seconds"])


def test_push_without_a_choice_fails_when_the_base_url_is_hidden(settings, participants, offers, agreements, prefix):
    sink_url, _ = sink(settings)
    consumer, provider = participants["consumer"], participants["provider"]
    transfer_id = consumer.push(offers["hidden"]["counter_party_address"], agreements["hidden"], f"{sink_url}/{prefix}/push/none")

    def failed():
        transfer = provider.provider_transfer(transfer_id)
        state = jsonld_value(jsonld_get(transfer, "state")) if transfer else None
        return transfer if state in ("TERMINATING", "TERMINATED") else None

    transfer = poll("the provider failing the PUSH", failed, settings["timeouts"]["transfer_seconds"])
    detail = jsonld_value(jsonld_get(transfer, "errorDetail"))
    assert "selectedDistribution" in detail and "first" in detail


def test_storage_bundle_records_a_broken_source(settings, participants, consumer_backend, offers, agreements, prefix):
    """One transfer, two distributions, one of whose sources fails: the other is stored and the manifest says which."""
    consumer = participants["consumer"]
    bundle = [{"id": d["@id"], "title": d["dct:title"], "mediaType": d["dcat:mediaType"]} for d in DISTRIBUTIONS]
    transfer_id = consumer.start_transfer(
        offers["bundle"]["counter_party_address"], agreements["bundle"], settings["timeouts"]["transfer_seconds"],
        [consumer_backend.callback(consumer_backend.participant, distributions=bundle)])
    # the broken source is retried before it is given up
    status = consumer_backend.wait_stored(transfer_id, settings["timeouts"]["transfer_seconds"] * 3)
    assert (status["state"], status["filesFailed"], status["partial"]) == ("COMPLETED", 1, True)
    stored = consumer_backend.bundle(transfer_id)

    manifest = requests.get(stored["manifest"], timeout=30).json()
    assert {entry["id"]: entry["status"] for entry in manifest["files"]} == {"first": "COMPLETED", "urn:part:second": "FAILED"}
    first = next(entry for entry in stored["files"] if entry["id"] == "first")
    assert first["objectKey"].endswith("/distributions/first.json")
    assert requests.get(first["url"], timeout=30).json()["extra_path"] == f"{prefix}/bundle/first"


@pytest.fixture(scope="module")
def query_edr(settings, participants, federated_catalog, prefix):
    """An EDR for an asset whose base URL and first distribution carry a query of their own."""
    provider, consumer = participants["provider"], participants["consumer"]
    urls = {"first": source_url(settings, f"{prefix}/query/first?a=1&k=provider"), "urn:part:second": source_url(settings, f"{prefix}/query/second")}
    asset_id = provider.publish(
        f"{prefix}-query", source_url(settings, f"{prefix}/query/base?b=2"),
        properties={"dct:title": f"{prefix}-query", "dcat:distribution": DISTRIBUTIONS},
        data_address={"proxyPath": "false", "proxyQueryParams": "true", "distributionUrls": json.dumps(urls)})
    try:
        offer = federated_catalog.find_offer(asset_id, settings["timeouts"]["catalog_seconds"])
        agreement = consumer.negotiate(offer, settings["timeouts"]["negotiation_seconds"])
        yield consumer.pull(offer["counter_party_address"], agreement, settings["timeouts"]["transfer_seconds"])
    finally:
        provider.unpublish(asset_id)


def echoed_query(edr: dict, path: str, params: dict) -> dict:
    url = f"{edr['endpoint'].rstrip('/')}/{path}" if path else edr["endpoint"]
    response = requests.get(url, params=params, headers={"Authorization": edr["authorization"]}, timeout=30)
    assert response.status_code == 200, response.text[:300]
    return response.json()["query_params"]


def test_request_query_params_add_to_the_source_query(query_edr):
    """The provider's query stays and wins for the same name; the consumer's other parameters are added."""
    assert echoed_query(query_edr, "distributions/first", {"k": "consumer", "x": "2"}) == {"a": "1", "k": "provider", "x": "2"}
    assert echoed_query(query_edr, "distributions/first", {}) == {"a": "1", "k": "provider"}
    assert echoed_query(query_edr, "distributions/urn:part:second", {"x": "2"}) == {"x": "2"}
    assert echoed_query(query_edr, "", {"b": "9", "z": "1"}) == {"b": "2", "z": "1"}
