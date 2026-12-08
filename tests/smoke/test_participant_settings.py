"""Runtime participant settings, and the participant's Federated Catalogs as the first of them."""
from urllib.parse import urlsplit

import pytest

from dataspace_client import DataspaceError
from test_participant_scoped_policy import participant_permission

FC_LIST = "federatedCatalogs"


@pytest.fixture
def psnc(participants):
    participant = participants["psnc"]
    reset = {FC_LIST: None, f"{FC_LIST}.public.apiKey": None}
    participant.update_settings(reset)
    yield participant
    participant.update_settings(reset)


def test_the_catalog_list_defaults_to_the_data_space_catalog(psnc):
    catalogs = psnc.settings()[FC_LIST]

    assert catalogs["default"] is True
    assert [catalog["type"] for catalog in catalogs["value"]] == ["dsp"]


def test_unknown_and_invalid_settings_are_rejected(psnc):
    with pytest.raises(DataspaceError, match="Unknown setting"):
        psnc.update_settings({"edc.participant.id": "did:web:someone-else"})
    with pytest.raises(DataspaceError, match="address of 'local'"):
        psnc.update_settings({FC_LIST: [{"name": "local", "type": "dsp", "address": "file:///etc/passwd"}]})


def test_a_dsp_catalog_without_its_did_reads_it_from_the_catalog(settings, psnc):
    catalog = urlsplit(settings["federated_catalog_url"])
    default = psnc.settings()[FC_LIST]["value"]
    by_address = {"name": "by-address", "label": "By address", "type": "dsp", "address": f"{catalog.scheme}://{catalog.netloc}"}
    psnc.update_settings({FC_LIST: [*default, by_address]})

    # the same catalog asked as the same participant: the same offers, with or without the DID in the settings
    assert psnc.federated_count([], catalog="by-address") == psnc.federated_count([])


def test_an_api_key_catalog_shows_public_offers_and_hides_its_key(settings, psnc, participants, run_id):
    default = psnc.settings()[FC_LIST]["value"]
    # the catalog's own address: the connector finds its catalog API under /api/catalog
    catalog = urlsplit(settings["federated_catalog_url"])
    public = {"name": "public", "label": "Public Offers", "type": "api-key", "address": f"{catalog.scheme}://{catalog.netloc}"}
    view = psnc.update_settings({FC_LIST: [*default, public], f"{FC_LIST}.public.apiKey": "not-the-key"})

    assert view[f"{FC_LIST}.public.apiKey"] == {"sensitive": True, "set": True}
    assert "not-the-key" not in str(psnc.settings())
    assert psnc.call("GET", f"/settings/{FC_LIST}.public.apiKey/secret") == {"value": "not-the-key"}
    psnc.update_settings({f"{FC_LIST}.public.apiKey": "password"})

    provider = participants["provider"]
    restricted = provider.publish(f"smoke-{run_id}-settings-for-psnc", settings["asset_base_url"],
                                  access_permission=participant_permission("isAnyOf", psnc))
    open_offer = provider.publish(f"smoke-{run_id}-settings-public", settings["asset_base_url"])
    try:
        psnc.find_federated_offer(restricted, settings["timeouts"]["catalog_seconds"])
        through_key = psnc.federated_dataset_ids([], catalog="public")
        assert open_offer in through_key
        assert restricted not in through_key
        assert psnc.federated_count([], catalog="public") >= 1
    finally:
        provider.unpublish(restricted)
        provider.unpublish(open_offer)


@pytest.mark.parametrize("participant", ["consumer", "psnc"])
def test_identity_is_the_participant_did(participants, participant):
    assert participants[participant].call("GET", "/identity") == {"participantId": participants[participant].did}
