"""Participant-scoped contract policies: only the policy's ODRL assignee can contract the offer, and the
provider's connector, not the request, decides the assigner.

The assignee sits on the contract policy only. The Federated Catalog crawls under its own DID, so an
assignee on the access policy would keep the offer out of the catalog altogether.
"""

import pytest
import requests

from dataspace_client import DataspaceError, party

# (provider, assignee, outsider): both kinds of connector as provider and as rejected outsider
CASES = [
    ("provider", "consumer", "psnc"),
    ("psnc", "consumer", "provider"),
]


@pytest.mark.parametrize("provider_name,assignee_name,outsider_name", CASES,
                         ids=[f"{p}->{a}-only" for p, a, _ in CASES])
def test_assigned_offer_is_negotiable_by_the_assignee_only(settings, participants, federated_catalog, run_id,
                                                           provider_name, assignee_name, outsider_name):
    timeouts = settings["timeouts"]
    provider, assignee, outsider = (participants[name] for name in (provider_name, assignee_name, outsider_name))
    asset_id = f"smoke-{run_id}-{provider_name}-for-{assignee_name}"

    # the request claims the outsider as assigner; the provider's connector must overrule it
    provider.publish(asset_id, settings["asset_base_url"],
                     contract_parties={"assignee": assignee.did, "assigner": outsider.did})
    try:
        stored = provider.policy(f"{asset_id}-contract-policy")
        assert party(stored, "assigner") == provider.did
        assert party(stored, "assignee") == assignee.did

        offer = federated_catalog.find_offer(asset_id, timeouts["catalog_seconds"])
        assert offer["assigner"] == provider.did
        assert offer["assignee"] == assignee.did

        with pytest.raises(DataspaceError, match="assigned to a participant other than"):
            outsider.negotiate(offer, timeouts["negotiation_seconds"])

        agreement_id = assignee.negotiate(offer, timeouts["negotiation_seconds"])
        # the agreement's policy names the assignee too, so the transfer scope lets the data through
        edr = assignee.pull(offer["counter_party_address"], agreement_id, timeouts["transfer_seconds"])
        marker = f"smoke-{run_id}-{assignee_name}-assigned"
        response = requests.get(f"{edr['endpoint'].rstrip('/')}/{marker}",
                                headers={"Authorization": edr["authorization"]}, timeout=30)
        assert response.status_code == 200, response.text[:500]
        assert response.json()["extra_path"] == marker
    finally:
        provider.unpublish(asset_id)
