"""Offer -> Federated Catalog -> negotiation -> consumer-pull transfer, per provider/consumer pair.

psnc is a tenant of the virtual connector, so the pairs cover single-tenant and virtual
connectors on both sides; only a virtual provider exercises the virtual connector's data plane.
"""

import pytest
import requests

FLOWS = [
    ("provider", "consumer"),
    ("provider", "psnc"),
    ("psnc", "consumer"),
]


@pytest.mark.parametrize("participant", ["provider", "consumer", "psnc"])
def test_management_api_accepts_participant_token(participants, participant):
    participants[participant].call("POST", "/assets/request", {
        "@context": ["https://w3id.org/edc/connector/management/v2"], "@type": "QuerySpec", "limit": 1,
    })


@pytest.mark.parametrize("provider_name,consumer_name", FLOWS, ids=[f"{p}->{c}" for p, c in FLOWS])
def test_offer_negotiate_and_pull(settings, participants, federated_catalog, published_assets,
                                  run_id, provider_name, consumer_name):
    timeouts = settings["timeouts"]
    consumer = participants[consumer_name]
    asset_id = published_assets(provider_name)

    offer = federated_catalog.find_offer(asset_id, timeouts["catalog_seconds"])
    assert offer["provider_id"] == participants[provider_name].did

    agreement_id = consumer.negotiate(offer, timeouts["negotiation_seconds"])
    edr = consumer.pull(offer["counter_party_address"], agreement_id, timeouts["transfer_seconds"])

    # the asset proxies paths to data-source's /data/{path} echo endpoint
    marker = f"smoke-{run_id}-{consumer_name}"
    response = requests.get(f"{edr['endpoint'].rstrip('/')}/{marker}",
                            headers={"Authorization": edr["authorization"]}, timeout=30)
    assert response.status_code == 200, response.text[:500]
    assert response.json()["extra_path"] == marker
