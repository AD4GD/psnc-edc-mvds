#!/usr/bin/env python3
"""
configure_dataspace.py

Configures the data space authority's realm (default "dataspace"): the Data Space Hub's
confidential client, the Data Space Portal's public client, the realm roles the hub checks
and the first administrator. Participant realms are configured by configure_participant.py.
"""

import sys

try:
    from . import keycloak_utils as ku
except ImportError:
    import keycloak_utils as ku


def required(name: str) -> str:
    value = ku.env(name, "")
    if not value:
        sys.exit(f"[ERROR] {name} is not set")
    return value


def ensure_cli_client(kc, realm: str, client_id: str, hub_client_id: str):
    """A public password-grant client for scripts; the portal client allows browser login only."""
    uuid = ku.ensure_client(kc, realm, {
        "clientId": client_id,
        "name": client_id,
        "description": "Scripted logins (development only)",
        "publicClient": True,
        "standardFlowEnabled": False,
        "directAccessGrantsEnabled": True,
    })
    ku.ensure_protocol_mapper(kc, realm, uuid, ku.audience_mapper(hub_client_id))


def main():
    kc_base = ku.env("KEYCLOAK_ADDRESS", "http://keycloak.domain.com")
    kc_user = ku.env("KEYCLOAK_ADMIN_USER", "admin")
    kc_pass = ku.env("KEYCLOAK_ADMIN_PASSWORD", "edc")
    realm = ku.env("REALM_NAME", "dataspace")

    hub_client_id = ku.env("HUB_CLIENT_ID", "data-space-hub")
    hub_client_secret = required("HUB_CLIENT_SECRET")
    portal_client_id = ku.env("PORTAL_CLIENT_ID", "data-space-users")
    portal_url = required("PORTAL_URL").rstrip("/")

    ku.wait_for_keycloak(kc_base)
    conn = ku.get_connection(kc_base, kc_user, kc_pass)
    kc = ku.get_admin(connection=conn)

    print("=== Configuring Master Realm ===")
    ku.ensure_realm(kc, "master")

    print(f"=== Configuring Data Space Realm '{realm}' ===")
    ku.ensure_realm(kc, realm)
    # The hub sets these on the users it creates when it approves a registration.
    ku.ensure_declared_user_attributes(kc, realm, ["registration_id", "participant_id"])
    ku.ensure_realm_roles(kc, realm, ["admin", "participant"])

    ku.ensure_client(kc, realm, {
        "clientId": hub_client_id,
        "name": hub_client_id,
        "description": "Data Space Hub, introspects portal tokens",
        "secret": hub_client_secret,
        "clientAuthenticatorType": "client-secret",
        "publicClient": False,
        "standardFlowEnabled": False,
        "directAccessGrantsEnabled": False,
        "serviceAccountsEnabled": True,
    })
    portal_uuid = ku.ensure_client(kc, realm, {
        "clientId": portal_client_id,
        "name": portal_client_id,
        "description": "Data Space Portal (SPA)",
        "publicClient": True,
        "standardFlowEnabled": True,
        "directAccessGrantsEnabled": False,
        "redirectUris": [f"{portal_url}/*"],
        "webOrigins": [portal_url],
        "attributes": {
            "pkce.code.challenge.method": "S256",
            "post.logout.redirect.uris": f"{portal_url}/*",
        },
    })
    ku.ensure_protocol_mapper(kc, realm, portal_uuid, ku.user_attribute_mapper("participant_id"))
    # Keycloak 26 refuses introspection by a client that is not in the token's audience.
    ku.ensure_protocol_mapper(kc, realm, portal_uuid, ku.audience_mapper(hub_client_id))

    cli_client_id = ku.env("CLI_CLIENT_ID", "")
    if cli_client_id:
        ensure_cli_client(kc, realm, cli_client_id, hub_client_id)

    admin_username = ku.env("ADMIN_USERNAME", "")
    if admin_username:
        admin_uid = ku.ensure_user(kc, realm, admin_username, required("ADMIN_PASSWORD"),
                                   email=ku.env("ADMIN_EMAIL", None))
        ku.assign_realm_roles(kc, realm, admin_uid, ["admin"])
        print(f"'{admin_username}' is a data space administrator.")

    print("=== Data Space Configuration Complete ===")


if __name__ == "__main__":
    main()
