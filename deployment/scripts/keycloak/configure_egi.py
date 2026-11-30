#!/usr/bin/env python3
"""Configures EGI Check-in as an OIDC identity provider in one Keycloak realm; run once per realm."""

import sys

import requests

try:
    from . import keycloak_utils as ku
except ImportError:
    import keycloak_utils as ku
from keycloak import KeycloakAdmin
from keycloak.exceptions import KeycloakGetError

# (name, mapper type, config)
IDP_MAPPERS = [
    ("subject", "oidc-user-attribute-idp-mapper", {"syncMode": "IMPORT", "claim": "sub", "user.attribute": "oidc_sub"}),
    ("username", "oidc-username-idp-mapper", {"syncMode": "IMPORT", "template": "${CLAIM.preferred_username}"}),
    ("email", "oidc-user-attribute-idp-mapper", {"syncMode": "INHERIT", "claim": "email", "user.attribute": "email"}),
    ("firstName", "oidc-user-attribute-idp-mapper", {"syncMode": "INHERIT", "claim": "given_name", "user.attribute": "firstName"}),
    ("lastName", "oidc-user-attribute-idp-mapper", {"syncMode": "INHERIT", "claim": "family_name", "user.attribute": "lastName"}),
    ("entitlements", "oidc-user-attribute-idp-mapper", {"syncMode": "INHERIT", "claim": "eduperson_entitlement", "user.attribute": "entitlements"}),
    ("aarc", "oidc-user-attribute-idp-mapper", {"syncMode": "INHERIT", "claim": "aarc", "user.attribute": "aarc"}),
    ("homeOrganization", "oidc-user-attribute-idp-mapper", {"syncMode": "INHERIT", "claim": "schac_home_organization", "user.attribute": "homeOrganization"}),
    ("externalAffiliation", "oidc-user-attribute-idp-mapper", {"syncMode": "INHERIT", "claim": "voperson_external_affiliation", "user.attribute": "externalAffiliation"}),
]


def configure_egi_idp(kc: KeycloakAdmin, realm_name: str, discovery_endpoint: str, idp_alias: str,
                      idp_display_name: str, client_id: str, client_secret: str, scopes: str):
    print(f"=== Configuring EGI Check-in in realm '{realm_name}' ===")
    kc.change_current_realm(realm_name)

    discovery = requests.get(discovery_endpoint, timeout=10)
    discovery.raise_for_status()
    endpoints = discovery.json()
    if not endpoints.get("jwks_uri"):
        raise ValueError("JWKS URL not found in the discovery document.")
    if not endpoints.get("authorization_endpoint") or not endpoints.get("token_endpoint"):
        raise ValueError("Authorization and token endpoints not found in the discovery document.")

    idp_payload = {
        "alias": idp_alias,
        "displayName": idp_display_name,
        "providerId": "oidc",
        "enabled": True,
        "trustEmail": True,
        "storeToken": False,
        "config": {
            "authorizationUrl": endpoints.get("authorization_endpoint"),
            "tokenUrl": endpoints.get("token_endpoint"),
            "userInfoUrl": endpoints.get("userinfo_endpoint"),
            "tokenIntrospectionUrl": endpoints.get("introspection_endpoint"),
            "issuer": endpoints.get("issuer"),
            "jwksUrl": endpoints.get("jwks_uri"),
            "logoutUrl": endpoints.get("end_session_endpoint"),
            "clientId": client_id,
            "clientSecret": client_secret,
            "defaultScope": scopes,
            "useJwksUrl": "true",
            "validateSignature": "true",
            "clientAuthMethod": "client_secret_post",
            "tokenIntrospectionEndpointAuthMethod": "client_secret_post",
            "syncMode": "IMPORT",
            "userNameAttributeName": "sub",
            "linkOnly": "false",
            "pkceEnabled": "true",
            "pkceMethod": "S256",
            "frontchannelLogout": "false",
            "backchannelSupported": "true",
            "validateLogoutSignature": "false",
        },
    }

    # Updated in place: deleting an IdP also deletes the users' links to it.
    try:
        kc.get_idp(idp_alias)
    except KeycloakGetError:
        kc.create_idp(idp_payload)
        print(f"IdP '{idp_alias}' created.")
    else:
        kc.update_idp(idp_alias, idp_payload)
        print(f"IdP '{idp_alias}' updated.")

    for name, mapper_type, config in IDP_MAPPERS:
        ku.ensure_idp_mapper(kc, realm_name, idp_alias, name, mapper_type, config)
        print(f"{name} mapper configured.")

    print("=== EGI Check-in configuration complete ===")


def main():
    kc_base = ku.env("KEYCLOAK_ADDRESS", "")
    kc_user = ku.env("KEYCLOAK_ADMIN_USER", "admin")
    kc_pass = ku.env("KEYCLOAK_ADMIN_PASSWORD", "")
    realm = ku.env("REALM_NAME", "Organizations")
    client_id = ku.env("EGI_CLIENT_ID", "")
    client_secret = ku.env("EGI_CLIENT_SECRET", "")

    missing = [name for name, value in [("KEYCLOAK_ADDRESS", kc_base), ("KEYCLOAK_ADMIN_PASSWORD", kc_pass),
                                        ("EGI_CLIENT_ID", client_id), ("EGI_CLIENT_SECRET", client_secret)] if not value]
    if missing:
        print(f"Missing required environment variables: {', '.join(missing)}")
        sys.exit(1)

    ku.wait_for_keycloak(kc_base)
    conn = ku.get_connection(kc_base, kc_user, kc_pass)
    kc = ku.get_admin(connection=conn)
    kc.get_realm("master")

    configure_egi_idp(
        kc=kc,
        realm_name=realm,
        discovery_endpoint=ku.env("EGI_DISCOVERY_ENDPOINT", "https://aai-dev.egi.eu/auth/realms/id/.well-known/openid-configuration"),
        idp_alias=ku.env("EGI_IDP_ALIAS", "EGI-Check-in"),
        idp_display_name=ku.env("EGI_IDP_DISPLAY_NAME", "EGI Check-in"),
        client_id=client_id,
        client_secret=client_secret,
        scopes=ku.env("EGI_SCOPES", "openid voperson_id email profile aarc offline_access"),
    )


if __name__ == "__main__":
    main()
