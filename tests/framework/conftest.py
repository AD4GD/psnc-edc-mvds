import json
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "smoke"))

from dataspace_client import EDC_NS, MANAGEMENT_CONTEXT, ODRL_CONTEXT, Participant, with_dsp_version  # noqa: E402
from trust import Account, DidWeb, Hub  # noqa: E402

SPEC = HERE.parents[1] / "ptf" / "spec"


def pytest_addoption(parser):
    parser.addoption("--with-measures", action="store_true", help="also suspend the consumer and lift it again, and wait for a withdrawal to take effect; leaves a permanent record")


def pytest_configure(config):
    config.addinivalue_line("markers", "measures: takes a real measure or waits for a status list, only with --with-measures")


def pytest_collection_modifyitems(config, items):
    if not config.getoption("--with-measures"):
        for item in items:
            if "measures" in item.keywords:
                item.add_marker(pytest.mark.skip(reason="needs --with-measures"))


@pytest.fixture(scope="session")
def settings() -> dict:
    """The data space under test, FRAMEWORK_CONFIG or ceads-staging.json."""
    return json.loads(Path(os.environ.get("FRAMEWORK_CONFIG") or HERE / "ceads-staging.json").read_text(encoding="utf-8"))


def filled_in(config: dict, optional: tuple = ()) -> dict:
    """The entry with its ${NAME}s replaced from the environment; the test is skipped if one is missing."""
    missing = set()

    def fill(value, key=None):
        if isinstance(value, dict):
            return {k: fill(v, k) for k, v in value.items()}
        names = re.findall(r"\$\{(\w+)}", value) if isinstance(value, str) else []
        absent = [name for name in names if not os.environ.get(name)]
        if absent and key in optional:
            return None
        missing.update(absent)
        return re.sub(r"\$\{(\w+)}", lambda m: os.environ.get(m[1], ""), value) if names else value

    filled = fill(config)
    if missing:
        pytest.skip(f"not set: {', '.join(sorted(missing))}")
    return filled


@pytest.fixture(scope="session")
def hub(settings) -> Hub:
    return Hub(settings["hub_url"])


@pytest.fixture(scope="session")
def did_web(settings) -> DidWeb:
    return DidWeb(settings.get("did_scheme", "https"))


@pytest.fixture(scope="session")
def account(settings):
    known = {}

    def get(name: str) -> Account:
        if name not in known:
            config = settings["accounts"][name]
            has_token = filled_in({"access_token": config.get("access_token")}, optional=("access_token",))["access_token"]
            login = {} if has_token else {**settings.get("portal_login", {}), **filled_in({k: v for k, v in config.items() if k != "access_token"})}
            known[name] = Account(name, {**login, "access_token": has_token})
        return known[name]

    return get


@pytest.fixture(scope="session")
def participant(settings):
    """The connector side of a participant."""
    known = {}

    def get(name: str) -> Participant:
        if name not in known:
            config = filled_in(settings["participants"][name])
            known[name] = Participant(name, config)
            known[name].dsp_url = config["dsp_url"]
        return known[name]

    return get


@pytest.fixture(scope="session")
def trusted_issuers(hub, did_web, settings) -> dict:
    """The verified payload of the published trusted issuer list."""
    r = hub.request("GET", "/trusted-issuers/credential")
    assert r.status_code == 200, f"no trusted issuer list: HTTP {r.status_code} {r.text[:200]}"
    payload = did_web.verify(r.text)
    assert payload["issuer"] == settings["governing_authority_did"]
    return payload


class Offers:
    """Publishes a provider's offers and removes them with their assets and policies."""

    def __init__(self, provider: Participant, data_url: str):
        self.provider, self.data_url = provider, data_url
        self._created = []

    def _create(self, collection: str, body: dict) -> str:
        entry = self.provider.call("POST", f"/{collection}", {"@context": MANAGEMENT_CONTEXT, **body})["@id"]
        self._created.append(f"/{collection}/{entry}")
        return entry

    def policy(self, rules: dict) -> str:
        policy = {"@context": ODRL_CONTEXT, "@type": "Set", **rules}
        return self._create("policydefinitions", {"@type": "PolicyDefinition", "privateProperties": {"name": "framework check"}, "policy": policy})

    def publish(self, access: dict, contract: dict) -> dict:
        """What a consumer needs to look the offer up."""
        asset = self._create("assets", {
            "@type": "Asset", "properties": {"name": f"framework-check-{uuid.uuid4().hex[:8]}", "contenttype": "application/json"},
            "dataAddress": {"type": "HttpData", "baseUrl": self.data_url},
        })
        self._create("contractdefinitions", {
            "@type": "ContractDefinition", "accessPolicyId": self.policy(access), "contractPolicyId": self.policy(contract),
            "assetsSelector": [{"@type": "Criterion", "operandLeft": f"{EDC_NS}id", "operator": "=", "operandRight": asset}],
        })
        return {"asset_id": asset, "provider_id": self.provider.did, "counter_party_address": with_dsp_version(self.provider.dsp_url)}

    def remove(self):
        # 409: an agreement refers to the asset, which therefore stays; without its contract definition nobody sees it
        order = ("/contractdefinitions", "/policydefinitions", "/assets")
        for path in sorted(self._created, key=lambda p: order.index(p[:p.index("/", 1)])):
            self.provider.call("DELETE", path, expect=(200, 204, 404, 409))


@pytest.fixture(scope="module")
def offers(participant, settings, hub):
    created = Offers(participant("provider"), settings.get("data_url", f"{hub.url}/profile"))
    yield created
    created.remove()


@pytest.fixture(scope="session")
def schemas() -> Path:
    return SPEC / "schemas" / "core"
