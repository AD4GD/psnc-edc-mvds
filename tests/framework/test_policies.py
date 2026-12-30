"""The policy vocabulary (12.2), the usage terms (12.3) and a contract with its transfer (12.4), between two members."""

import json

import pytest
import requests

from dataspace_client import DataspaceError, poll
from trust import direct_offer

PSNC = "https://w3id.org/psnc/policy/v1/"
OPEN = {"permission": [{"action": "use"}], "prohibition": [{"action": "use"}]}
NOBODY = "did:web:nobody.example"


def condition(left: str, right, operator: str = "eq") -> dict:
    return {"leftOperand": left, "operator": operator, "rightOperand": right}


def only_if(left: str, right, operator: str = "eq") -> dict:
    return {**OPEN, "permission": [{"action": "use", "constraint": [condition(left, right, operator)]}]}


def either(*conditions: dict) -> dict:
    return {**OPEN, "permission": [{"action": "use", "constraint": [{"or": list(conditions)}]}]}


@pytest.fixture(scope="module")
def claims(hub, account) -> dict:
    """What the consumer's MembershipCredential states."""
    return hub.all("/credentials?type=MembershipCredential&status=valid", account("consumer"))[0]["claims"]


ADMITTING = {
    "every member": lambda did, claims: only_if(f"{PSNC}membership", "active"),
    "the named participant": lambda did, claims: only_if(f"{PSNC}participant", f"{NOBODY},{did}", "isAnyOf"),
    "its country": lambda did, claims: only_if(f"{PSNC}country", claims["country"]),
    "its assurance level": lambda did, claims: only_if(f"{PSNC}assuranceLevel", claims["assuranceLevel"]),
    "its data space": lambda did, claims: only_if(f"{PSNC}dataSpace", f"other,{claims['dataSpace']}", "isAnyOf"),
    "one of two conditions": lambda did, claims: either(
        condition(f"{PSNC}country", claims["country"]), condition(f"{PSNC}authorization", "active")),
    "after a past date": lambda did, claims: only_if(f"{PSNC}timeInterval", "2020-01-01T00:00:00Z", "gteq"),
}
REFUSING = {
    "another participant": lambda did, claims: only_if(f"{PSNC}participant", NOBODY, "isAnyOf"),
    "another country": lambda did, claims: only_if(f"{PSNC}country", "AQ"),
    "another assurance level": lambda did, claims: only_if(f"{PSNC}assuranceLevel", "none"),
    "another data space": lambda did, claims: only_if(f"{PSNC}dataSpace", "other"),
    "another community": lambda did, claims: only_if(f"{PSNC}memberOf", NOBODY),
    "an attribute credential": lambda did, claims: only_if(f"{PSNC}attribute", "NobodyHoldsThisCredential"),
    "the catalogue service": lambda did, claims: only_if(f"{PSNC}catalogue", "active"),
    "after a future date": lambda did, claims: only_if(f"{PSNC}timeInterval", "2099-01-01T00:00:00Z", "gteq"),
}


@pytest.mark.parametrize("case", ADMITTING)
def test_offer_is_shown_to(offers, participant, claims, case):
    """12.1, 12.2"""
    consumer = participant("consumer")
    assert direct_offer(consumer, offers.publish(ADMITTING[case](consumer.did, claims), OPEN)), "the offer is missing from the provider's catalogue"


@pytest.mark.parametrize("case", REFUSING)
def test_offer_is_hidden_when_it_requires(offers, participant, claims, case):
    """12.1, 12.2"""
    consumer = participant("consumer")
    assert direct_offer(consumer, offers.publish(REFUSING[case](consumer.did, claims), OPEN)) is None


@pytest.mark.parametrize("operand, value", [("country", "AQ"), ("attribute", "NobodyHoldsThisCredential"), ("catalogue", "active"), ("dataSpace", "other")])
def test_contract_is_refused_to_a_consumer_the_policy_excludes(offers, participant, settings, operand, value):
    """12.2: seeing an offer does not entitle to it."""
    consumer = participant("consumer")
    offer = direct_offer(consumer, offers.publish(OPEN, only_if(f"{PSNC}{operand}", value)))
    assert offer
    with pytest.raises(DataspaceError, match="TERMINATED"):
        consumer.negotiate(offer, settings["timeouts"]["negotiation_seconds"])


def test_contract_and_transfer(offers, participant, settings, hub):
    """12.4, 13.1"""
    consumer, timeouts = participant("consumer"), settings["timeouts"]
    offer = direct_offer(consumer, offers.publish(only_if(f"{PSNC}membership", "active"), only_if(f"{PSNC}membership", "active")))
    agreement = consumer.negotiate(offer, timeouts["negotiation_seconds"])
    edr = consumer.pull(offer["counter_party_address"], agreement, timeouts["transfer_seconds"])
    received = requests.get(edr["endpoint"], headers={"Authorization": edr["authorization"]}, timeout=30)
    assert received.status_code == 200 and received.json() == hub.get("/profile")
    assert requests.get(edr["endpoint"], timeout=30).status_code in (401, 403), "the data is served without the consumer's token"


def refusal(offers, rules: dict):
    """The provider's connector's answer if it does not accept the policy, else None."""
    try:
        offers.policy(rules)
    except DataspaceError as e:
        assert "HTTP 400" in str(e), e
        return str(e)


@pytest.mark.parametrize("operand", [f"{PSNC}notInTheVocabulary", "https://example.org/unknown", f"{PSNC}purpose", f"{PSNC}location"])
def test_constraint_that_cannot_be_evaluated_is_refused(offers, operand):
    """12.2: a purpose or a location is declared by the holder only, so no connector can check it."""
    assert refusal(offers, only_if(operand, "x"))


@pytest.mark.parametrize("operand, operator, value", [
    ("membership", "eq", "active"),
    ("participant", "isAnyOf", NOBODY),
    ("timeInterval", "lteq", "2099-01-01T00:00:00Z"),
    ("dataSpace", "isAnyOf", "ceads"),
    ("country", "eq", "PL"),
    ("memberOf", "eq", NOBODY),
    ("assuranceLevel", "eq", "basic"),
    ("attribute", "eq", "DataSharingInitiativeCredential"),
    ("catalogue", "eq", "active"),
    ("authorization", "eq", "active"),
])
def test_operand_of_the_framework_is_supported(offers, operand, operator, value):
    """12.2, 12.7: every connector has to be able to evaluate these."""
    assert refusal(offers, only_if(f"{PSNC}{operand}", value, operator)) is None


def test_contract_on_one_of_two_conditions(offers, participant, claims, settings):
    """12.2: a credential that only the other condition needs is not demanded."""
    consumer = participant("consumer")
    policy = either(condition(f"{PSNC}country", claims["country"]), condition(f"{PSNC}attribute", "NobodyHoldsThisCredential"))
    assert consumer.negotiate(direct_offer(consumer, offers.publish(OPEN, policy)), settings["timeouts"]["negotiation_seconds"])


def test_connectors_use_the_published_issuer_list(hub, participant, settings):
    """9.3: verifiers refresh the signed list, whoever their configuration names."""
    connector, published = participant("consumer"), hub.get("/trusted-issuers")
    address = f"{settings['participants']['consumer']['management_url']}/v5beta/dataspace"

    def refreshed():
        used = requests.get(address, headers=connector._headers(), timeout=30).json()
        assert used.get("issuerList") or used.get("issuerListProblem"), "the connector follows no signed list"
        return used["issuerList"] and used["issuerList"]["version"] == published["version"] and used["issuerList"]

    used = poll("the connector to load the published list", refreshed, settings["timeouts"]["status_seconds"], interval=10)
    assert used["signer"] == settings["governing_authority_did"]
    assert {i["did"] for i in used["issuers"]} == {i["did"] for i in published["issuers"]}


USAGE_TERMS = {
    "purpose": only_if("purpose", "https://w3id.org/dpv#ScientificResearch"),
    "distribute": {**OPEN, "prohibition": [{"action": "distribute"}]},
    "delete": {**OPEN, "obligation": [{"action": "delete", "constraint": [condition("dateTime", "2099-01-01T00:00:00Z", "lteq")]}]},
}


@pytest.mark.parametrize("term", USAGE_TERMS)
def test_usage_term_is_part_of_the_agreement(offers, participant, settings, term):
    """12.3: a term that no software checks neither prevents a contract nor gets lost on the way to it."""
    consumer = participant("consumer")
    offer = direct_offer(consumer, offers.publish(OPEN, USAGE_TERMS[term]))
    agreement = consumer.negotiate(offer, settings["timeouts"]["negotiation_seconds"])
    assert term in json.dumps(consumer.call("GET", f"/contractagreements/{agreement}")["policy"])


def test_catalogue_shows_only_what_the_member_may_see(offers, participant, settings):
    """12.1: the Federated Catalog, asked through the consumer's connector."""
    consumer = participant("consumer")
    hidden = offers.publish(only_if(f"{PSNC}participant", NOBODY, "isAnyOf"), OPEN)
    shown = offers.publish(only_if(f"{PSNC}membership", "active"), OPEN)
    consumer.find_federated_offer(shown["asset_id"], settings["timeouts"]["catalog_seconds"])
    assert hidden["asset_id"] not in consumer.federated_dataset_ids([])
