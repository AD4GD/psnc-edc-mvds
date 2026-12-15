import json
import os
import uuid
from pathlib import Path

import pytest

from dataspace_client import ConsumerBackend, FederatedCatalog, Participant

DEFAULT_CONFIG = Path(__file__).with_name("devstack.json")


@pytest.fixture(scope="session")
def settings() -> dict:
    """The stack under test: devstack.json, or the file named by SMOKE_CONFIG (e.g. in CI)."""
    with open(os.environ.get("SMOKE_CONFIG", DEFAULT_CONFIG)) as f:
        return json.load(f)


@pytest.fixture(scope="session")
def run_id() -> str:
    """Keeps this run's assets apart from earlier runs against the same stack."""
    return uuid.uuid4().hex[:8]


@pytest.fixture(scope="session")
def participants(settings) -> dict:
    return {name: Participant(name, config) for name, config in settings["participants"].items()}


@pytest.fixture(scope="session")
def federated_catalog(settings) -> FederatedCatalog:
    return FederatedCatalog(settings["federated_catalog_url"], settings.get("federated_catalog_api_key"))


@pytest.fixture(scope="session")
def consumer_backend(settings) -> ConsumerBackend:
    return ConsumerBackend(settings["consumer_backend"])


@pytest.fixture(scope="session")
def published_assets(settings, participants, run_id):
    """Publishes at most one asset per provider for the whole session."""
    published = {}

    def publish(provider_name: str) -> str:
        if provider_name not in published:
            published[provider_name] = participants[provider_name].publish(
                f"smoke-{run_id}-{provider_name}", settings["asset_base_url"])
        return published[provider_name]

    yield publish
    for provider_name, asset_id in published.items():
        participants[provider_name].unpublish(asset_id)
