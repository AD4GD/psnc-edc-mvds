#!/usr/bin/env python3
"""
configure_dataspace.py

Configures the data space authority's realm (default "dataspace"): the Data Space Hub's
confidential client, the Data Space Portal's public client, the realm roles the hub checks
and the first administrator. Participant realms are configured by configure_participant.py.
"""

try:
    from . import keycloak_utils as ku
except ImportError:
    import keycloak_utils as ku

# The hub sets these on the users it creates: registration_id in API v1, application_id when an
# applicant confirms its email address and participant_id at admission in API v2.
USER_ATTRIBUTES = ["registration_id", "participant_id", "application_id", "community_id", "issuer_id"]
# What API v2 reads from the token (src/data-space-hub/api/v2/session.py).
SESSION_CLAIMS = ["participant_id", "application_id", "community_id", "issuer_id"]
ROLES = ["admin", "participant", "applicant", "community", "issuer", "governing-authority"]
GOVERNANCE_FUNCTIONS = ["steering-function", "admission-function", "technical-function"]


def ensure_session_claims(kc, realm: str, client_uuid: str):
    for claim in SESSION_CLAIMS:
        ku.ensure_protocol_mapper(kc, realm, client_uuid, ku.user_attribute_mapper(claim))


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
    ensure_session_claims(kc, realm, uuid)


def main():
    kc_base = ku.env("KEYCLOAK_ADDRESS", "http://keycloak.domain.com")
    kc_user = ku.env("KEYCLOAK_ADMIN_USER", "admin")
    kc_pass = ku.env("KEYCLOAK_ADMIN_PASSWORD", "edc")
    realm = ku.env("REALM_NAME", "dataspace")

    hub_client_id = ku.env("HUB_CLIENT_ID", "data-space-hub")
    hub_client_secret = ku.required("HUB_CLIENT_SECRET")
    portal_client_id = ku.env("PORTAL_CLIENT_ID", "data-space-users")
    portal_url = ku.required("PORTAL_URL").rstrip("/")

    allow_http = kc_base.startswith("http://")
    ku.wait_for_keycloak(kc_base)
    conn = ku.get_connection(kc_base, kc_user, kc_pass)
    kc = ku.get_admin(connection=conn)

    print("=== Configuring Master Realm ===")
    ku.ensure_realm(kc, "master", allow_http=allow_http)

    print(f"=== Configuring Data Space Realm '{realm}' ===")
    ku.ensure_realm(kc, realm, allow_http=allow_http)
    ku.ensure_declared_user_attributes(kc, realm, USER_ATTRIBUTES)
    ku.ensure_realm_roles(kc, realm, ROLES + GOVERNANCE_FUNCTIONS)
    for function in GOVERNANCE_FUNCTIONS:
        ku.ensure_composite_realm_role(kc, realm, function, ["governing-authority"])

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
    ensure_session_claims(kc, realm, portal_uuid)
    # Keycloak 26 refuses introspection by a client that is not in the token's audience.
    ku.ensure_protocol_mapper(kc, realm, portal_uuid, ku.audience_mapper(hub_client_id))

    cli_client_id = ku.env("CLI_CLIENT_ID", "")
    if cli_client_id:
        ensure_cli_client(kc, realm, cli_client_id, hub_client_id)

    admin_username = ku.env("ADMIN_USERNAME", "")
    if admin_username:
        admin_uid = ku.ensure_user(kc, realm, admin_username, ku.required("ADMIN_PASSWORD"),
                                   email=ku.env("ADMIN_EMAIL", None))
        ku.assign_realm_roles(kc, realm, admin_uid, ["admin"])
        print(f"'{admin_username}' is a data space administrator.")

    print("=== Data Space Configuration Complete ===")


if __name__ == "__main__":
    main()
