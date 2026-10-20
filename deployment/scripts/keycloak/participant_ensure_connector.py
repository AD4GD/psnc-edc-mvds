#!/usr/bin/env python3
"""
participant_add_connector.py

Registers a new Connector in the Participant Keycloak.
This involves:
1. Creating a Client for the Connector (The Audience).
2. Creating a Role (Permission) for accessing this connector.
3. Creating a Group and assigning the Role to it.
4. Updating the 'data-space-users' client to allow it to issue tokens with this Audience (Scope/Mapper).
"""

try:
    from . import keycloak_utils as ku
except ImportError:
    import keycloak_utils as ku
from keycloak import KeycloakAdmin

# The EDC 0.17 management API authorizes by the token's "role" (provisioner / participant /
# admin) and "scope" claims; the dashboard picks the tenant from participant_context_id.
MANAGEMENT_SCOPES = ("management-api:read", "management-api:write")

def add_connector(kc: KeycloakAdmin, realm: str, connector_client_id: str, connector_secret: str, audience_role: str = "access-connector"):
    """
    Registers the connector in Keycloak.
    """
    print(f"=== Adding Connector '{connector_client_id}' to realm '{realm}' ===")
    
    # 1. Ensure Connector Client
    connector_uuid = ku.ensure_client(kc, realm, {
        "clientId": connector_client_id,
        "name": connector_client_id,
        "description": f"Connector Client for {connector_client_id}",
        "secret": connector_secret,
        "serviceAccountsEnabled": False,
        "standardFlowEnabled": False,
        "directAccessGrantsEnabled": False,
        "publicClient": False,
        "bearerOnly": False,
        "fullScopeAllowed": False
    })
    
    # 2. Ensure Role
    ku.ensure_client_role(kc, realm, connector_uuid, audience_role)
    
    # 3. Ensure Group
    group_name = f"group-{connector_client_id}"
    ku.ensure_group(kc, realm, group_name, clientRoles={
        connector_client_id: [audience_role]
    })

    # 4. User: test
    test_user = ku.env("DASHBOARD_USER_NAME", "psnc")
    test_pass = ku.env("DASHBOARD_USER_PASS", "edc")
    print(f"Ensuring test user '{test_user}' with access to connector...")
    dashboard_uid = ku.ensure_user(kc, realm, test_user, test_pass, groups=[group_name])

    # 5. Update 'data-space-users' scope
    users_client_id = ku.env("USER_CLIENT_ID", "data-space-users")
    users_client_uuid = kc.get_client_id(users_client_id)
    if not users_client_uuid:
        print(f"[WARN] User client '{users_client_id}' not found. Skipping scope update.")
        return

    # 5.1 Assign Role to Scope
    print(f"Adding role '{audience_role}' to scope of '{users_client_id}'...")
    role_rep = kc.get_client_role(connector_uuid, audience_role)
    kc.assign_client_roles_to_client_scope(users_client_uuid, connector_uuid, [role_rep])

    # 5.2 Audience Mapper
    resolve_mapper = {
        "name": "audience-resolve",
        "protocol": "openid-connect",
        "protocolMapper": "oidc-audience-resolve-mapper",
        "consentRequired": False,
        "config": {} 
    }

    try:
        client_info = kc.get_client(client_id=users_client_uuid)
        current_mappers = client_info.get("protocolMappers", []) or []
        if not any(m['name'] == "audience-resolve" for m in current_mappers):
            kc.add_mapper_to_client(client_id=users_client_uuid, payload=resolve_mapper)
            print(f"Audience Resolve mapper added to '{users_client_id}'.")
        else:
            print(f"Audience Resolve mapper already exists on '{users_client_id}'.")
    except Exception as e:
        print(f"[WARN] Failed to add resolve mapper: {e}")

    # 5.3 claims for management API v5, taken from each user's own attributes
    configure_management_claims(kc, realm, users_client_uuid)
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
        print(f"[WARN] PARTICIPANT_CONTEXT_ID not set; '{test_user}' gets no participant_context_id.")
    ku.update_user_attributes(kc, realm, dashboard_uid, attributes)
    print(f"'{test_user}' has edc_role={attributes['edc_role'][0]}.")

    print(f"=== Connector '{connector_client_id}' registered successfully. ===")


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


def main():
    kc_base = ku.env("KEYCLOAK_ADDRESS", "http://keycloak.domain.com")
    kc_user = ku.env("KEYCLOAK_ADMIN_USER", "admin")
    kc_pass = ku.env("KEYCLOAK_ADMIN_PASSWORD", "edc")
    realm_name = ku.env("REALM_NAME", "Organizations")

    connector_client_id = ku.env("CONNECTOR_ID", "connector")
    connector_secret = ku.env("CONNECTOR_CLIENT_SECRET", "connector-secret")
    connector_role = ku.env("CONNECTOR_ROLE", "access-connector")

    ku.wait_for_keycloak(kc_base)
    conn = ku.get_connection(kc_base, kc_user, kc_pass)
    kc = ku.get_admin(connection=conn)
    kc.get_realm("master")

    add_connector(kc, realm_name, connector_client_id, connector_secret, connector_role)

if __name__ == "__main__":
    main()
