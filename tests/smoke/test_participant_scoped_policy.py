"""Participant-scoped policies: only the participants a policy names can contract the offer, and the provider's
connector, not the request, decides the assigner. A policy names one participant as its ODRL assignee, or several in
a participant constraint, as the data dashboard writes it.

The restriction sits on the contract policy, or on the access policy. The Federated Catalog crawls every offer with
its FederatedCatalogCredential, the access policies included, and lists an access-restricted offer only over DSP to the
participants the policy admits; its API-key query lists public offers only.
"""

import json

import pytest
import requests

from dataspace_client import DataspaceError, party

PARTICIPANT = "https://w3id.org/psnc/policy/v1/participant"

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
    # the request claims the outsider as assigner; the provider's connector must overrule it
    asset_id = provider.publish(f"smoke-{run_id}-{provider_name}-for-{assignee_name}", settings["asset_base_url"],
                                contract_parties={"assignee": assignee.did, "assigner": outsider.did})
    try:
        stored = provider.policy(provider.contract_policies[asset_id])
        assert party(stored, "assigner") == provider.did
        assert party(stored, "assignee") == assignee.did

        offer = federated_catalog.find_offer(asset_id, timeouts["catalog_seconds"])
        assert offer["assigner"] == provider.did
        assert offer["assignee"] == assignee.did

        with pytest.raises(DataspaceError, match="assigned to a participant other than"):
            outsider.negotiate(offer, timeouts["negotiation_seconds"])

        agreement_id = assignee.negotiate(offer, timeouts["negotiation_seconds"])
        # the agreement's policy names the assignee too, so the transfer scope lets the data through
        assert_data_flows(assignee, offer, agreement_id, f"smoke-{run_id}-{assignee_name}-assigned", timeouts)
    finally:
        provider.unpublish(asset_id)


def participant_permission(operator: str, *participants) -> list:
    """A "use" permission for (isAnyOf) or against (isNoneOf) participants, as the data dashboard writes it."""
    return [{"action": "use", "constraint": [{"leftOperand": PARTICIPANT, "operator": operator,
                                              "rightOperand": ",".join(p.did for p in participants)}]}]


# (provider, the two other participants): both kinds of connector as provider and as counter-party
LIST_CASES = [
    ("provider", "consumer", "psnc"),
    ("psnc", "consumer", "provider"),
]


@pytest.mark.parametrize("provider_name,first_name,second_name", LIST_CASES,
                         ids=[f"{p}->{a}+{b}" for p, a, b in LIST_CASES])
def test_offer_for_a_participant_list(settings, participants, federated_catalog, run_id,
                                      provider_name, first_name, second_name):
    timeouts = settings["timeouts"]
    provider, first, second = (participants[name] for name in (provider_name, first_name, second_name))
    for_both = provider.publish(f"smoke-{run_id}-{provider_name}-for-{first_name}-and-{second_name}",
                                settings["asset_base_url"],
                                contract_permission=participant_permission("isAnyOf", first, second))
    not_second = provider.publish(f"smoke-{run_id}-{provider_name}-not-for-{second_name}", settings["asset_base_url"],
                                  contract_permission=participant_permission("isNoneOf", second))
    try:
        offer = federated_catalog.find_offer(for_both, timeouts["catalog_seconds"])
        # the list travels as one string, through the catalog and back in the contract request
        assert f"{first.did},{second.did}" in json.dumps(offer["permission"])

        first.negotiate(offer, timeouts["negotiation_seconds"])
        agreement_id = second.negotiate(offer, timeouts["negotiation_seconds"])
        assert_data_flows(second, offer, agreement_id, f"smoke-{run_id}-{second_name}-listed", timeouts)

        excluding = federated_catalog.find_offer(not_second, timeouts["catalog_seconds"])
        with pytest.raises(DataspaceError, match="not fulfilled.*/participant"):
            second.negotiate(excluding, timeouts["negotiation_seconds"])
        first.negotiate(excluding, timeouts["negotiation_seconds"])
    finally:
        provider.unpublish(for_both)
        provider.unpublish(not_second)


@pytest.mark.parametrize("provider_name,listed_name,outsider_name", CASES,
                         ids=[f"{p}->{a}-only" for p, a, _ in CASES])
def test_offer_with_a_participant_scoped_access_policy(settings, participants, federated_catalog, run_id,
                                                       provider_name, listed_name, outsider_name):
    timeouts = settings["timeouts"]
    provider, listed, outsider = (participants[name] for name in (provider_name, listed_name, outsider_name))
    asset_id = provider.publish(f"smoke-{run_id}-{provider_name}-access-for-{listed_name}", settings["asset_base_url"],
                                access_permission=participant_permission("isAnyOf", listed))
    try:
        offer = listed.find_federated_offer(asset_id, timeouts["catalog_seconds"])
        assert asset_id not in outsider.federated_dataset_ids([])
        assert asset_id not in federated_catalog.dataset_ids([])
        assert listed.sees_in_catalog(offer)
        assert not outsider.sees_in_catalog(offer)

        with pytest.raises(DataspaceError, match="not fulfilled"):
            outsider.negotiate(offer, timeouts["negotiation_seconds"])

        agreement_id = listed.negotiate(offer, timeouts["negotiation_seconds"])
        assert_data_flows(listed, offer, agreement_id, f"smoke-{run_id}-{listed_name}-access", timeouts)
    finally:
        provider.unpublish(asset_id)


@pytest.mark.parametrize("participant_name", ["provider", "psnc"])
def test_several_odrl_assignees_are_rejected(participants, run_id, participant_name):
    """EDC would keep only the first assignee; the connector refuses the policy instead."""
    participant = participants[participant_name]
    with pytest.raises(DataspaceError, match="HTTP 400.*one ODRL assignee"):
        participant.create_policy(f"smoke-{run_id}-{participant_name}-two-assignees",
                                  {"assignee": [participants["consumer"].did, participants["psnc"].did]})


def assert_data_flows(consumer, offer: dict, agreement_id: str, marker: str, timeouts: dict):
    edr = consumer.pull(offer["counter_party_address"], agreement_id, timeouts["transfer_seconds"])
    response = requests.get(f"{edr['endpoint'].rstrip('/')}/{marker}",
                            headers={"Authorization": edr["authorization"]}, timeout=30)
    assert response.status_code == 200, response.text[:500]
    assert response.json()["extra_path"] == marker
