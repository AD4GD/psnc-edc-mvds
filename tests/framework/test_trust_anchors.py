"""What anybody can read and verify: identities, the trusted issuer list, the directory and the operators."""

import socket
import ssl
from datetime import datetime, timezone
from urllib.parse import urlsplit

import pytest
import requests

from trust import ALLOWED_CURVES, FrameworkGap, services, signing_keys, unauthenticated_catalogue_status

NOW = datetime.now(timezone.utc)


def at(timestamp: str) -> datetime:
    return datetime.fromisoformat(timestamp.replace("Z", "+00:00"))


@pytest.fixture(scope="module")
def directory(hub) -> list:
    entries = hub.all("/directory")
    if not entries:
        pytest.skip("the directory lists nobody yet")
    return entries


@pytest.mark.parametrize("role", ["issuer_did", "governing_authority_did"])
def test_trust_anchor_did_resolves_with_allowed_keys(settings, did_web, role):
    """9.1, 9.4"""
    keys = signing_keys(did_web.resolve(settings[role]))
    assert keys and all(k.get("crv") in ALLOWED_CURVES for k in keys), keys


def test_trusted_issuer_list_names_issuers_in_effect(trusted_issuers, did_web, settings):
    """9.3"""
    issuers = trusted_issuers["credentialSubject"]["issuers"]
    assert settings["issuer_did"] in [i["did"] for i in issuers]
    for issuer in issuers:
        assert issuer["credentialTypes"] and issuer["population"], issuer
        assert at(issuer["validFrom"]) <= NOW < at(issuer["validUntil"]), issuer
        did_web.resolve(issuer["did"])


def test_trusted_issuer_list_shown_is_the_signed_one(hub, trusted_issuers):
    """9.3"""
    shown, signed = hub.get("/trusted-issuers"), trusted_issuers["credentialSubject"]
    assert shown["version"] == signed["version"]
    assert [(i["did"], i["credentialTypes"]) for i in shown["issuers"]] == [(i["did"], i["credentialTypes"]) for i in signed["issuers"]]


def test_mandatory_services_have_a_named_operator(hub):
    """11.1, 11.2"""
    operators = hub.get("/operators")
    assert any(o["role"] == "issuer" for o in operators), operators
    assert all(o["operator"] and o["did"] for o in operators), operators


def test_profile_follows_the_framework(hub):
    """14"""
    profile = hub.get("/profile")
    assert profile["coreVersion"] == "0.2"
    assert profile["dataSpace"]["id"] and profile["governingAuthority"]
    assert hub.get("/accession-agreement")["version"]


@pytest.mark.xfail(strict=True, raises=FrameworkGap, reason="the CEADS profile still has values that are not agreed (Annex B)")
def test_profile_values_are_agreed(hub):
    """14.1"""
    timing = hub.get("/profile")["timing"]
    if provisional := [name for name, value in timing.items() if value.get("provisional")]:
        raise FrameworkGap(", ".join(provisional))


def test_listed_participants_resolve(directory, did_web):
    """9.1, 9.4, 11.1"""
    for entry in directory:
        document = did_web.resolve(entry["did"])
        assert all(k.get("crv") in ALLOWED_CURVES for k in signing_keys(document)), entry["did"]
        assert services(document, "CredentialService"), f"{entry['did']} names no CredentialService"


def test_listed_connectors_refuse_a_request_without_credentials(directory):
    """10.5, 13.2"""
    endpoints = {e["name"]: e["connectorEndpoint"] for e in directory if e.get("connectorEndpoint")}
    assert {name: unauthenticated_catalogue_status(url) for name, url in endpoints.items()} == dict.fromkeys(endpoints, 401)


@pytest.mark.parametrize("path", ["/session", "/applications", "/participants", "/credentials", "/measures", "/appointments", "/status-lists"])
def test_hub_records_need_a_sign_in(hub, path):
    """13.2"""
    assert hub.request("GET", path).status_code == 401


def test_management_apis_need_a_sign_in(settings):
    """13.2"""
    for participant in settings["participants"].values():
        r = requests.get(f"{participant['management_url']}/v5beta/participants/nobody/assets/x", timeout=15)
        assert r.status_code in (401, 403), f"{r.url} -> HTTP {r.status_code}"


def test_endpoints_use_tls_1_2_or_later(settings):
    """13.2; the default context also requires a publicly trusted certificate."""
    if settings.get("did_scheme") == "http":
        pytest.skip("a local stack without TLS")
    hosts = {urlsplit(url).hostname for url in [settings["hub_url"], *(p["management_url"] for p in settings["participants"].values())]}
    for host in hosts:
        with socket.create_connection((host, 443), timeout=15) as raw, ssl.create_default_context().wrap_socket(raw, server_hostname=host) as tls:
            assert tls.version() in ("TLSv1.2", "TLSv1.3"), host
