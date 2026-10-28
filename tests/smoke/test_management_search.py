"""Server-side search of the management API (management-text-search): `text:contains` on assets, policy
definitions, contract definitions and contract agreements, paged in id order as the data dashboard queries them,
and the totals of those queries.

Every query also searches for this run's prefix, so entries that other runs or people left on the connector
stay out of the comparisons.
"""

from urllib.parse import quote

import pytest

from dataspace_client import EDC_NS, MANAGEMENT_CONTEXT, ODRL_CONTEXT, UNCONSTRAINED_USE, rules

PURPOSE = "https://w3id.org/psnc/policy/v1/purpose"
DATASET_CONTEXT = {"dcat": "http://www.w3.org/ns/dcat#"}


class Entries:
    def __init__(self, participant, prefix: str):
        self.participant = participant
        self.prefix = prefix
        self.created = []

    def id(self, name: str) -> str:
        return f"{self.prefix}-{name}"

    def create(self, entity: str, body: dict):
        self.participant.call("POST", f"/{entity}", {"@context": MANAGEMENT_CONTEXT, **body})
        self.created.append((entity, body["@id"]))

    def asset(self, key: str, **properties):
        self.create("assets", {"@type": "Asset", "@id": self.id(key), "properties": properties,
                               "dataAddress": {"type": "HttpData", "baseUrl": "http://example.org"}})

    def policy(self, name: str, permission=UNCONSTRAINED_USE, **parties):
        self.create("policydefinitions", {"@type": "PolicyDefinition", "@id": self.id(name), "policy": {
            "@context": ODRL_CONTEXT, "@type": "Set", **parties, **rules(permission=permission)}})

    def contract_definition(self, name: str, access_policy: str, contract_policy: str, asset: str):
        self.create("contractdefinitions", {
            "@type": "ContractDefinition", "@id": self.id(name),
            "accessPolicyId": self.id(access_policy), "contractPolicyId": self.id(contract_policy),
            "assetsSelector": [{"@type": "Criterion", "operandLeft": f"{EDC_NS}id",
                                "operator": "=", "operandRight": self.id(asset)}],
        })

    def search(self, entity: str, *texts: str, limit: int = 50, offset: int = 0) -> list:
        """Ids matching this run's prefix and every text, in id order."""
        found = self.participant.call("POST", f"/{entity}/request", {
            **self._query(texts), "sortField": "id", "limit": limit, "offset": offset})
        return [item["@id"] for item in found]

    def count(self, entity: str, *texts: str) -> int:
        """Total of the same search, regardless of paging."""
        return self.participant.call("POST", f"/{entity}/request/count", self._query(texts))["count"]

    def _query(self, texts) -> dict:
        criteria = [{"@type": "Criterion", "operandLeft": "id", "operator": "text:contains", "operandRight": text}
                    for text in (self.prefix, *texts)]
        return {"@context": MANAGEMENT_CONTEXT, "@type": "QuerySpec", "filterExpression": criteria}

    def remove_all(self):
        # contract definitions before the policies they reference
        for entity, entry_id in reversed(self.created):
            self.participant.call("DELETE", f"/{entity}/{quote(entry_id, safe='')}", expect=(200, 204, 404))


@pytest.fixture(scope="module", params=["provider", "psnc"])
def entries(request, participants, run_id):
    entries = Entries(participants[request.param], f"smoke-{run_id}-search")
    try:
        entries.asset("a1", name="Kayak rental ledger",
                      metadata={"@context": DATASET_CONTEXT, "@type": "dcat:Dataset", "dcat:keyword": ["lagoon"]})
        entries.asset("a2", name="Ferry timetable", discount="50%_off")
        entries.asset("a3", name="Lighthouse log")
        entries.policy("p1", permission=[{"action": "use", "constraint": [
            {"leftOperand": PURPOSE, "operator": "eq", "rightOperand": "kelp-survey"}]}])
        entries.policy("p2", assignee="did:web:harbour-master.example")
        entries.contract_definition("cd1", "p1", "p2", "a1")
        entries.contract_definition("cd2", "p2", "p2", "a2")
        yield entries
    finally:
        entries.remove_all()


def test_asset_search(entries):
    a1, a2, a3 = (entries.id(name) for name in ("a1", "a2", "a3"))

    assert entries.search("assets") == [a1, a2, a3]
    assert entries.search("assets", "KAYAK") == [a1]
    # literal values inside the metadata
    assert entries.search("assets", "lagoon") == [a1]
    # LIKE wildcards match only themselves
    assert entries.search("assets", "%") == [a2]
    assert entries.search("assets", "_") == [a2]
    # property names and other IRIs are not searched
    assert entries.search("assets", "keyword") == []


def test_policy_search(entries):
    p1, p2 = entries.id("p1"), entries.id("p2")

    assert entries.search("policydefinitions") == [p1, p2]
    assert entries.search("policydefinitions", "kelp-survey") == [p1]
    assert entries.search("policydefinitions", "harbour-master") == [p2]


def test_contract_definition_search(entries):
    cd1, cd2 = entries.id("cd1"), entries.id("cd2")

    assert entries.search("contractdefinitions") == [cd1, cd2]
    # policy ids and the assets the selector names
    assert entries.search("contractdefinitions", entries.id("p1")) == [cd1]
    assert entries.search("contractdefinitions", entries.id("p2")) == [cd1, cd2]
    assert entries.search("contractdefinitions", entries.id("a2")) == [cd2]


def test_results_are_paged_after_the_search(entries):
    assert entries.search("assets", limit=2) == [entries.id("a1"), entries.id("a2")]
    assert entries.search("assets", limit=2, offset=2) == [entries.id("a3")]
    assert entries.search("contractdefinitions", entries.id("p2"), limit=1, offset=1) == [entries.id("cd2")]


def test_totals_count_every_match(entries):
    assert entries.count("assets") == 3
    assert entries.count("assets", "KAYAK") == 1
    assert entries.count("policydefinitions") == 2
    assert entries.count("contractdefinitions", entries.id("p2")) == 2


def test_contract_agreements_take_the_search_and_are_counted(entries):
    # no agreement carries this run's prefix: this checks that the agreement query accepts text:contains
    assert entries.search("contractagreements") == []
    assert entries.count("contractagreements") == 0
