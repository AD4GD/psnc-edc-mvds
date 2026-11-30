#!/usr/bin/env python3
"""
configure_management_claims.py

Makes the dashboard sign-in carry what management API v5beta authorizes by: the claims
participant_context_id and role, and the scopes management-api:read/write.

Touches no passwords, client secrets or client definitions, so it is the step to run on a
realm that is already in use and lacks them. participant_ensure_connector.py runs it as part
of the full bootstrap.
"""

import sys

try:
    from . import keycloak_utils as ku
except ImportError:
    import keycloak_utils as ku
from keycloak import KeycloakAdmin

# The EDC 0.17 management API authorizes by the token's "role" (provisioner / participant /
# admin) and "scope" claims; the dashboard picks the tenant from participant_context_id.
MANAGEMENT_SCOPES = ("management-api:read", "management-api:write")


def configure_management_claims(kc: KeycloakAdmin, realm: str, users_client_uuid: str):
    """The management API authorizes by role, participant_context_id and scope; the first two come
    from the user attributes edc_role and participant_context_id, so every user carries its own."""
    ku.ensure_declared_user_attributes(kc, realm, ["participant_context_id", "edc_role"])
    for mapper in (
        ku.user_attribute_mapper("participant_context_id"),
        ku.user_attribute_mapper("edc_role"),
        ku.user_attribute_mapper("edc_role", claim="role"),
    ):
        ku.ensure_protocol_mapper(kc, realm, users_client_uuid, mapper)
    for scope in MANAGEMENT_SCOPES:
        ku.ensure_default_client_scope(kc, realm, users_client_uuid, scope)


def configure_dashboard_user(kc: KeycloakAdmin, realm: str, user_id: str, username: str):
    if ku.env("IS_VIRTUAL_CONNECTOR", "false").strip().lower() == "true":
        attributes = {"edc_role": ["provisioner"]}
    else:
        attributes = {"edc_role": [ku.env("DASHBOARD_USER_ROLE", "participant")]}
    # In virtual mode this is the seed context the connector boots with; a participant_context_id
    # naming a context the connector does not have gets every request a 401.
    context_id = ku.env("PARTICIPANT_CONTEXT_ID", "").strip()
    if context_id:
        attributes["participant_context_id"] = [context_id]
    else:
        print(f"[WARN] PARTICIPANT_CONTEXT_ID not set; '{username}' gets no participant_context_id.")
    ku.update_user_attributes(kc, realm, user_id, attributes)
    print(f"'{username}' has edc_role={attributes['edc_role'][0]}.")


def main():
    kc_base = ku.required("KEYCLOAK_ADDRESS")
    kc_user = ku.env("KEYCLOAK_ADMIN_USER", "admin")
    kc_pass = ku.required("KEYCLOAK_ADMIN_PASSWORD")
    realm = ku.env("REALM_NAME", "Organizations")
    users_client_id = ku.env("USER_CLIENT_ID", "data-space-users")
    username = ku.env("DASHBOARD_USER_NAME", "")

    ku.wait_for_keycloak(kc_base)
    kc = ku.get_admin(connection=ku.get_connection(kc_base, kc_user, kc_pass))
    kc.change_current_realm(realm)

    users_client_uuid = kc.get_client_id(users_client_id)
    user_id = kc.get_user_id(username) if username else None
    if not users_client_uuid:
        sys.exit(f"[ERROR] client '{users_client_id}' not found in realm '{realm}'")
    if username and not user_id:
        sys.exit(f"[ERROR] user '{username}' not found in realm '{realm}'")

    configure_management_claims(kc, realm, users_client_uuid)
    if user_id:
        configure_dashboard_user(kc, realm, user_id, username)
    else:
        print("DASHBOARD_USER_NAME not set: no user got the claims.")


if __name__ == "__main__":
    main()
