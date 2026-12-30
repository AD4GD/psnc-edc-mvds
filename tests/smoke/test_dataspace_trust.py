"""The data space a runtime trusts: a connector's users change it, a catalog's only the holder of its API key."""
import pytest
import requests

DESCRIPTION = {"dataspaceId": "https://dataspace.test/ds", "trustedIssuers": [{"id": "did:web:issuer.test", "supportedTypes": ["TestCredential"]}]}


def token(config: dict) -> str:
    r = requests.post(config["url"], timeout=15, data={"grant_type": "password", "client_id": config["client_id"],
                                                       "username": config["username"], "password": config["password"]})
    r.raise_for_status()
    return r.json()["access_token"]


def bearer(config: dict) -> dict:
    return {"Authorization": f"Bearer {token(config)}"}


@pytest.fixture(params=["connector", "federated catalog"])
def runtime(request, settings):
    """(address, headers of who may change it, headers of those who may not)"""
    user = bearer(settings["participants"]["psnc"]["token"])
    if request.param == "connector":
        runtime = f"{settings['provisioner']['management_url']}/v5beta/dataspace", user, [{}]
    else:
        # 401: the catalog does not even let the devstack's users read, their tokens lack the `account` audience
        runtime = (f"{settings['federated_catalog_url']}/v5beta/dataspace", {"x-api-key": settings["federated_catalog_api_key"]},
                   [user, {**user, "x-api-key": "wrong"}, {}])
    # the test ends by removing the runtime's description, so it must not have one worth keeping
    if requests.get(runtime[0], headers=runtime[1], timeout=15).json()["runtime"]:
        pytest.skip("this runtime already has a data space description")
    yield runtime
    requests.delete(runtime[0], headers=runtime[1], timeout=15).raise_for_status()


def test_it_is_changed_and_goes_back_to_the_configuration(runtime):
    address, allowed, _ = runtime

    changed = requests.put(address, headers=allowed, json=DESCRIPTION, timeout=15)
    assert changed.status_code == 200, changed.text
    assert changed.json()["runtime"] == DESCRIPTION
    assert requests.get(address, headers=allowed, timeout=15).json() == changed.json()
    assert requests.delete(address, headers=allowed, timeout=15).json()["runtime"] is None


def test_others_cannot_change_it(runtime):
    address, _, others = runtime

    for headers in others:
        assert requests.put(address, headers=headers, json=DESCRIPTION, timeout=15).status_code in (401, 403)
        assert requests.delete(address, headers=headers, timeout=15).status_code in (401, 403)
        assert requests.post(f"{address}/fetch", headers=headers, json={"url": "http://dsh.localhost"}, timeout=15).status_code in (401, 403)


def test_an_issuer_without_types_or_with_all_is_rejected(runtime):
    address, allowed, _ = runtime

    for types in ([], ["*"]):
        rejected = requests.put(address, headers=allowed, json={"trustedIssuers": [{"id": "did:web:issuer.test", "supportedTypes": types}]}, timeout=15)
        assert rejected.status_code == 400, rejected.text
