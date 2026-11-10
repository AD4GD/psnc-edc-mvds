"""Server-side search of the management API (management-text-search): `text:contains` on assets, policy
definitions, contract definitions and contract agreements, paged in id order as the data dashboard queries them,
and the totals of those queries.

The connector generates the ids, so assets and policies carry this run's prefix in a searched value (the asset
and policy names, the policy's constraint value and assignee); every such query also searches for it, so entries that other runs
or people left on the connector stay out of the comparisons. Contract definitions are told apart by the generated ids
of their policies.
"""

from urllib.parse import quote

import pytest

from dataspace_client import EDC_NS, MANAGEMENT_CONTEXT, ODRL_CONTEXT, UNCONSTRAINED_USE, rules

PURPOSE = "https://w3id.org/psnc/policy/v1/purpose"


class Entries:
    def __init__(self, participant, prefix: str):
        self.participant = participant
        self.prefix = prefix
        self.created = []
        self.ids = {}

    def id(self, key: str) -> str:
        return self.ids[key]

    def sorted_ids(self, *keys: str) -> list:
        return sorted(self.ids[key] for key in keys)

    def create(self, key: str, entity: str, body: dict):
        created = self.participant.call("POST", f"/{entity}", {"@context": MANAGEMENT_CONTEXT, **body})["@id"]
        self.ids[key] = created
        self.created.append((entity, created))

    def asset(self, key: str, name: str, **properties):
        self.create(key, "assets", {"@type": "Asset", "properties": {"name": f"{self.prefix} {name}", **properties},
                                    "dataAddress": {"type": "HttpData", "baseUrl": "http://example.org"}})

    def policy(self, key: str, name: str, permission=UNCONSTRAINED_USE, **parties):
        self.create(key, "policydefinitions", {"@type": "PolicyDefinition", "privateProperties": {"name": f"{self.prefix} {name}"}, "policy": {
            "@context": ODRL_CONTEXT, "@type": "Set", **parties, **rules(permission=permission)}})

    def contract_definition(self, key: str, access_policy: str, contract_policy: str, asset: str):
        self.create(key, "contractdefinitions", {
            "@type": "ContractDefinition",
            "accessPolicyId": self.id(access_policy), "contractPolicyId": self.id(contract_policy),
            "assetsSelector": [{"@type": "Criterion", "operandLeft": f"{EDC_NS}id",
                                "operator": "=", "operandRight": self.id(asset)}],
        })

    def search(self, entity: str, *texts: str, limit: int = 50, offset: int = 0) -> list:
        """Ids matching this run's scope and every text, in id order."""
        found = self.participant.call("POST", f"/{entity}/request", {
            **self._query(entity, texts), "sortField": "id", "limit": limit, "offset": offset})
        return [item["@id"] for item in found]

    def count(self, entity: str, *texts: str) -> int:
        """Total of the same search, regardless of paging."""
        return self.participant.call("POST", f"/{entity}/request/count", self._query(entity, texts))["count"]

    def _query(self, entity: str, texts) -> dict:
        scope = [] if entity == "contractdefinitions" else [self.prefix]
        criteria = [{"@type": "Criterion", "operandLeft": "id", "operator": "text:contains", "operandRight": text}
                    for text in (*scope, *texts)]
        return {"@context": MANAGEMENT_CONTEXT, "@type": "QuerySpec", "filterExpression": criteria}

    def remove_all(self):
        # contract definitions before the policies they reference
        for entity, entry_id in reversed(self.created):
            self.participant.call("DELETE", f"/{entity}/{quote(entry_id, safe='')}", expect=(200, 204, 404))


@pytest.fixture(scope="module", params=["provider", "psnc"])
def entries(request, participants, run_id):
    entries = Entries(participants[request.param], f"smoke-{run_id}-search")
    try:
        entries.asset("a1", "Kayak rental ledger",
                      **{"dcat:keyword": ["lagoon"]})
        entries.asset("a2", "Ferry timetable", discount="50%_off")
        entries.asset("a3", "Lighthouse log")
        entries.policy("p1", "Kelp access", permission=[{"action": "use", "constraint": [
            {"leftOperand": PURPOSE, "operator": "eq", "rightOperand": f"kelp-survey-{entries.prefix}"}]}])
        entries.policy("p2", "Harbour contract", assignee=f"did:web:harbour-master-{entries.prefix}.example")
        entries.contract_definition("cd1", "p1", "p2", "a1")
        entries.contract_definition("cd2", "p2", "p2", "a2")
        yield entries
    finally:
        entries.remove_all()


def test_asset_search(entries):
    a1, a2 = entries.id("a1"), entries.id("a2")

    assert entries.search("assets") == entries.sorted_ids("a1", "a2", "a3")
    assert entries.search("assets", "KAYAK") == [a1]
    # literal values inside the DCAT metadata
    assert entries.search("assets", "lagoon") == [a1]
    # LIKE wildcards match only themselves
    assert entries.search("assets", "%") == [a2]
    assert entries.search("assets", "_") == [a2]
    # property names and other IRIs are not searched
    assert entries.search("assets", "keyword") == []


def test_asset_filter_and_sort_by_compact_key(entries):
    a1, a2, a3 = entries.id("a1"), entries.id("a2"), entries.id("a3")

    def query(sort_order: str, operand: str, pattern: str = None) -> list:
        found = entries.participant.call("POST", "/assets/request", {
            "@context": MANAGEMENT_CONTEXT, "@type": "QuerySpec", "limit": 50, "sortField": "edc:name", "sortOrder": sort_order,
            "filterExpression": [{"@type": "Criterion", "operandLeft": operand, "operator": "like",
                                  "operandRight": pattern or f"{entries.prefix} %"}]})
        return [item["@id"] for item in found]

    # the connector expands prefix:term in the operand and the sort field; the names are Ferry, Kayak, Lighthouse
    assert query("ASC", "edc:name") == [a2, a1, a3]
    assert query("DESC", "edc:name") == [a3, a1, a2]
    # the connector mirrors name into dct:title
    assert query("ASC", "dct:title") == [a2, a1, a3]
    # like ignores the case
    assert query("ASC", "edc:name", f"{entries.prefix.upper()} %") == [a2, a1, a3]
    # bare keys are not expanded
    assert query("ASC", "name") == []


def test_policy_search(entries):
    p1, p2 = entries.id("p1"), entries.id("p2")

    assert entries.search("policydefinitions") == entries.sorted_ids("p1", "p2")
    assert entries.search("policydefinitions", "kelp-survey") == [p1]
    assert entries.search("policydefinitions", "harbour-master") == [p2]
    # the name the dashboard shows (privateProperties.name)
    assert entries.search("policydefinitions", "kelp access") == [p1]


def test_policy_sort_and_filter_by_name(entries):
    p1, p2 = entries.id("p1"), entries.id("p2")

    def query(entity_path: str, sort_order: str, pattern: str) -> list:
        found = entries.participant.call("POST", entity_path, {
            "@context": MANAGEMENT_CONTEXT, "@type": "QuerySpec", "limit": 50, "sortField": "edc:name", "sortOrder": sort_order,
            "filterExpression": [{"@type": "Criterion", "operandLeft": "name", "operator": "like", "operandRight": pattern}]})
        return found if isinstance(found, dict) else [item["@id"] for item in found]

    # the names are "Harbour contract" and "Kelp access"; like ignores the case
    pattern = f"{entries.prefix.upper()} %"
    assert query("/policydefinitions/request", "ASC", pattern) == [p2, p1]
    assert query("/policydefinitions/request", "DESC", pattern) == [p1, p2]
    assert entries.participant.call("POST", "/policydefinitions/request/count", {
        "@context": MANAGEMENT_CONTEXT, "@type": "QuerySpec",
        "filterExpression": [{"@type": "Criterion", "operandLeft": "edc:name", "operator": "like", "operandRight": pattern}]})["count"] == 2


def test_contract_definition_search(entries):
    cd1, cd2 = entries.id("cd1"), entries.id("cd2")

    # policy ids and the assets the selector names
    assert entries.search("contractdefinitions", entries.id("p1")) == [cd1]
    assert entries.search("contractdefinitions", entries.id("p2")) == entries.sorted_ids("cd1", "cd2")
    assert entries.search("contractdefinitions", entries.id("a2")) == [cd2]


def test_results_are_paged_after_the_search(entries):
    assets = entries.sorted_ids("a1", "a2", "a3")
    assert entries.search("assets", limit=2) == assets[:2]
    assert entries.search("assets", limit=2, offset=2) == assets[2:]
    both = entries.sorted_ids("cd1", "cd2")
    assert entries.search("contractdefinitions", entries.id("p2"), limit=1, offset=1) == both[1:]


def test_totals_count_every_match(entries):
    assert entries.count("assets") == 3
    assert entries.count("assets", "KAYAK") == 1
    assert entries.count("policydefinitions") == 2
    assert entries.count("contractdefinitions", entries.id("p2")) == 2


def test_contract_agreements_take_the_search_and_are_counted(entries):
    # no agreement carries this run's prefix: this checks that the agreement query accepts text:contains
    assert entries.search("contractagreements") == []
    assert entries.count("contractagreements") == 0
