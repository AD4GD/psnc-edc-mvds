"""Tenants of one connector reach only their own management entities, by list and by id.

The owner publishes an asset and pulls one from provider, so it holds an entity of every kind; another
tenant of the same connector must not list, read or delete any of them. Needs two participants that
share a management_url (psnc and lab on the devstack's virtual connector).
"""

from itertools import permutations
from urllib.parse import quote

import pytest
import requests

from dataspace_client import EDC_NS, MANAGEMENT_CONTEXT, Participant, as_list, jsonld_get, jsonld_value

QUERY = {"@context": MANAGEMENT_CONTEXT, "@type": "QuerySpec", "limit": 1000}
REFUSED = (401, 403, 404)


@pytest.fixture(scope="module")
def tenant_pair(settings) -> tuple:
    """(owner, other): two participants on the same connector."""
    configs = settings["participants"]
    url = lambda name: configs[name]["management_url"].rstrip("/")
    pair = next(((a, b) for a, b in permutations(configs, 2) if url(a) == url(b)), None)
    if pair is None:
        pytest.skip("no two participants share a connector")
    return pair


@pytest.fixture(scope="module")
def owned(tenant_pair, settings, participants, federated_catalog, published_assets, run_id) -> dict:
    """Entity path -> ids the owner holds, created for this run."""
    owner = participants[tenant_pair[0]]
    timeouts = settings["timeouts"]
    asset_id = owner.publish(f"smoke-{run_id}-isolation", settings["asset_base_url"])

    offer = federated_catalog.find_offer(published_assets("provider"), timeouts["catalog_seconds"])
    agreement_id = owner.negotiate(offer, timeouts["negotiation_seconds"])
    transfer_id = owner.start_transfer(offer["counter_party_address"], agreement_id, timeouts["transfer_seconds"])
    negotiation_id = next(item["@id"] for item in as_list(owner.call("POST", "/contractnegotiations/request", QUERY))
                          if jsonld_value(jsonld_get(item, "contractAgreementId", EDC_NS)) == agreement_id)
    yield {
        "assets": [asset_id],
        "policydefinitions": [owner.contract_policies[asset_id]],
        "contractdefinitions": [owner.contract_definitions[asset_id]],
        "contractnegotiations": [negotiation_id],
        "contractagreements": [agreement_id],
        "transferprocesses": [transfer_id],
        "edrs": [transfer_id],
    }
    owner.unpublish(asset_id)


def listed_ids(participant: Participant, entity: str) -> set:
    return {item["@id"] for item in as_list(participant.call("POST", f"/{entity}/request", QUERY))}


def status(participant: Participant, method: str, path: str, base: str = None) -> int:
    url = f"{base or participant.management}{path}"
    return requests.request(method, url, headers=participant._headers(), timeout=30).status_code


def test_lists_hold_only_the_callers_entities(tenant_pair, participants, owned):
    owner, other = (participants[name] for name in tenant_pair)
    for entity, ids in owned.items():
        assert set(ids) <= listed_ids(owner, entity), f"{owner.name} does not list its own {entity}"
        assert not set(ids) & listed_ids(other, entity), f"{other.name} lists {owner.name}'s {entity}"


def test_another_tenant_cannot_read_or_delete_by_id(tenant_pair, participants, owned):
    owner, other = (participants[name] for name in tenant_pair)
    for entity, ids in owned.items():
        for entity_id in ids:
            path = f"/{entity}/{quote(entity_id, safe='')}"
            read = f"{path}/dataaddress" if entity == "edrs" else path
            assert status(other, "GET", read) in REFUSED, f"{other.name} reads {owner.name}'s {entity} {entity_id}"
            assert status(other, "DELETE", path) in REFUSED + (405,), f"{other.name} deletes {owner.name}'s {entity}"
            assert status(owner, "GET", read) == 200, f"{owner.name}'s {entity} {entity_id} is gone"


def test_another_tenants_path_is_refused(tenant_pair, participants):
    owner, other = (participants[name] for name in tenant_pair)
    assert status(other, "POST", "/assets/request", base=owner.management) in REFUSED


@pytest.mark.parametrize("path", ["/v3/assets/request", "/v3/edrs/request", "/v3/secrets/x"])
def test_management_v3_is_gone(participants, path):
    for participant in participants.values():
        base = participant.management.split("/v5beta/")[0]
        assert status(participant, "POST" if path.endswith("/request") else "GET", path, base=base) in (404, 405)
