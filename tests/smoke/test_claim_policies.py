"""Policies on the location and on any claim of a trusted credential, .../claim/<credential type>/<path>."""
import pytest

from dataspace_client import DataspaceError

CLAIM = "https://w3id.org/psnc/policy/v1/claim/"
MEMBERSHIP_TYPE = "MembershipCredential/membershipType"


def claim(path: str, operator: str, value: str) -> list:
    return [{"action": "use", "constraint": [{"leftOperand": CLAIM + path, "operator": operator, "rightOperand": value}]}]


@pytest.fixture
def publish(settings, participants, run_id):
    provider = participants["provider"]
    published = []

    def publish(name: str, **policies) -> dict:
        published.append(provider.publish(f"smoke-{run_id}-{name}", settings["asset_base_url"], **policies))
        return published[-1]

    yield publish
    for asset_id in published:
        provider.unpublish(asset_id)


def test_the_connector_lists_the_claims_of_the_trusted_credentials(participants):
    psnc = participants["psnc"]
    base = psnc.management.split("/participants/")[0]
    credentials = {c["type"]: c for c in psnc.call("GET", "/dataspace/claims", base=base)}

    assert credentials["MembershipCredential"]["requested"] is True
    assert credentials["FederatedCatalogCredential"]["requested"] is False
    membership = {c["path"]: c for c in credentials["MembershipCredential"]["claims"]}
    assert membership["membershipType"]["values"] == ["FullMember"]
    assert {"region", "purpose"} <= {c["path"] for c in credentials["DataProcessorCredential"]["claims"]}


def test_a_contract_policy_decides_by_the_claim(settings, participants, federated_catalog, publish):
    consumer, timeouts = participants["consumer"], settings["timeouts"]
    allowed = publish("claim-allowed", contract_permission=claim(MEMBERSHIP_TYPE, "isAnyOf", "Observer,FullMember"))
    refused = publish("claim-refused", contract_permission=claim(MEMBERSHIP_TYPE, "eq", "Observer"))
    missing = publish("claim-missing", contract_permission=claim("MembershipCredential/nothing", "isNoneOf", "x"))

    assert consumer.negotiate(federated_catalog.find_offer(allowed, timeouts["catalog_seconds"]), timeouts["negotiation_seconds"])
    for asset_id in (refused, missing):
        with pytest.raises(DataspaceError, match="TERMINATED"):
            consumer.negotiate(federated_catalog.find_offer(asset_id, timeouts["catalog_seconds"]), timeouts["negotiation_seconds"])


def test_a_location_policy_accepts_any_of_several_places(settings, participants, federated_catalog, publish):
    def location(places: str) -> list:
        return [{"action": "use", "constraint": [
            {"leftOperand": "https://w3id.org/edc/v0.0.1/ns/regionLocation", "operator": "isAnyOf", "rightOperand": places}]}]

    consumer, timeouts = participants["consumer"], settings["timeouts"]
    allowed = publish("location-allowed", contract_permission=location("AQ,EU,PL"))
    refused = publish("location-refused", contract_permission=location("AQ,BV"))

    assert consumer.negotiate(federated_catalog.find_offer(allowed, timeouts["catalog_seconds"]), timeouts["negotiation_seconds"])
    with pytest.raises(DataspaceError, match="TERMINATED"):
        consumer.negotiate(federated_catalog.find_offer(refused, timeouts["catalog_seconds"]), timeouts["negotiation_seconds"])


def test_an_access_policy_hides_the_offer_from_who_lacks_the_claim(settings, participants, publish):
    consumer, seconds = participants["consumer"], settings["timeouts"]["catalog_seconds"]
    shown = publish("claim-shown", access_permission=claim(MEMBERSHIP_TYPE, "eq", "FullMember"))
    hidden = publish("claim-hidden", access_permission=claim(MEMBERSHIP_TYPE, "isNoneOf", "FullMember"))

    assert consumer.find_federated_offer(shown, seconds)
    ids = [{"operandLeft": "id", "operator": "=", "operandRight": hidden}]
    assert hidden not in consumer.federated_dataset_ids(ids)


@pytest.mark.parametrize("path, operator, value", [
    ("MembershipCredential", "eq", "x"), ("MembershipCredential/a b", "eq", "x"), (MEMBERSHIP_TYPE, "gt", "1"), (MEMBERSHIP_TYPE, "isAnyOf", " , ")])
def test_a_rule_nobody_could_evaluate_is_refused_when_saved(participants, path, operator, value):
    with pytest.raises(DataspaceError, match="400"):
        participants["provider"].create_policy("claim-malformed", permission=claim(path, operator, value))
