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

    # 5.3 claims for management API v5: role, participant_context_id and the management-api scopes
    if ku.env("IS_VIRTUAL_CONNECTOR", "false").strip().lower() == "true":
        ensure_declared_user_attributes(kc, ("participant_context_id", "edc_role"))
        for attr in ("participant_context_id", "edc_role"):
            ensure_user_attribute_mapper(kc, users_client_uuid, users_client_id, attr)
        # The management API takes the caller's role from "role"; without it EDC 0.17 fails with a 500.
        # The dashboard reads "edc_role".
        ensure_user_attribute_mapper(kc, users_client_uuid, users_client_id, "edc_role", claim="role")
        seed_context = ku.env("PARTICIPANT_CONTEXT_ID", "").strip()
        make_provisioner(kc, dashboard_uid, test_user, seed_context)
        print(f"'{test_user}' is the provisioner of the virtual connector (context '{seed_context}').")
    else:
        # a single-tenant connector has one participant context, so every user acts in it
        context_id = ku.env("PARTICIPANT_CONTEXT_ID", "").strip()
        if not context_id:
            print("[WARN] PARTICIPANT_CONTEXT_ID not set; skipping management API v5 claims.")
        else:
            ensure_hardcoded_claim_mapper(kc, users_client_uuid, users_client_id, "participant_context_id", context_id)
            ensure_hardcoded_claim_mapper(kc, users_client_uuid, users_client_id, "role", "participant")
    ensure_management_api_scopes(kc, users_client_uuid, users_client_id)

    print(f"=== Connector '{connector_client_id}' registered successfully. ===")


def make_provisioner(kc: KeycloakAdmin, user_id: str, username: str, seed_context: str):
    """Give the user the provisioner claims; register-virtual-participant signs in with it.

    The whole representation is sent back: Keycloak 26 clears the profile fields a PUT leaves
    out, and a user without them is refused sign-in with "Account is not fully set up".
    """
    user = kc.get_user(user_id)
    attributes = user.get("attributes") or {}
    attributes["edc_role"] = ["provisioner"]
    # The connector answers 401 to a participant_context_id naming a context it does not have.
    if seed_context:
        attributes["participant_context_id"] = [seed_context]
    kc.update_user(user_id, {
        "username": user.get("username", username),
        "email": user.get("email") or f"{username}@example.com",
        "firstName": user.get("firstName") or username,
        "lastName": user.get("lastName") or username,
        "enabled": True,
        "emailVerified": True,
        "attributes": attributes,
    })


def ensure_declared_user_attributes(kc: KeycloakAdmin, names):
    """Declare the attributes in the realm's user profile.

    Keycloak 24+ silently drops undeclared ("unmanaged") user attributes, so without this the
    tenant and provisioner attributes are never stored and never reach a token.
    """
    profile = kc.get_realm_users_profile()
    declared = {a["name"] for a in profile.get("attributes", [])}
    missing = [n for n in names if n not in declared]
    if not missing:
        print(f"User profile already declares {list(names)}.")
        return
    for name in missing:
        profile.setdefault("attributes", []).append({
            "name": name,
            "displayName": name,
            "permissions": {"view": ["admin"], "edit": ["admin"]},
            "multivalued": False,
        })
    kc.update_realm_users_profile(profile)
    print(f"Declared user profile attributes {missing}.")


def ensure_hardcoded_claim_mapper(kc: KeycloakAdmin, users_client_uuid: str, users_client_id: str,
                                  claim: str, value: str):
    """Put a fixed claim into every token of the users client."""
    mapper = {
        "name": claim,
        "protocol": "openid-connect",
        "protocolMapper": "oidc-hardcoded-claim-mapper",
        "consentRequired": False,
        "config": {
            "claim.name": claim,
            "claim.value": value,
            "jsonType.label": "String",
            "id.token.claim": "true",
            "access.token.claim": "true",
            "userinfo.token.claim": "true",
        },
    }
    try:
        current = kc.get_client(client_id=users_client_uuid).get("protocolMappers", []) or []
        existing = next((m for m in current if m["name"] == claim), None)
        if existing is None:
            kc.add_mapper_to_client(client_id=users_client_uuid, payload=mapper)
            print(f"{claim}={value} mapper added to '{users_client_id}'.")
        elif existing.get("config", {}).get("claim.value") != value:
            kc.update_client_mapper(client_id=users_client_uuid, mapper_id=existing["id"], payload={**mapper, "id": existing["id"]})
            print(f"{claim} mapper on '{users_client_id}' updated to {value}.")
        else:
            print(f"{claim}={value} mapper already exists on '{users_client_id}'.")
    except Exception as e:
        print(f"[WARN] Failed to add {claim} mapper: {e}")


def ensure_management_api_scopes(kc: KeycloakAdmin, users_client_uuid: str, users_client_id: str):
    """Put the scopes that management API v5 requires into every token of the users client."""
    for scope in ("management-api:read", "management-api:write"):
        try:
            scope_id = kc.create_client_scope({
                "name": scope,
                "protocol": "openid-connect",
                "attributes": {"include.in.token.scope": "true", "display.on.consent.screen": "false"},
            }, skip_exists=True)
            if not scope_id:
                scope_id = kc.get_client_scope_by_name(scope)["id"]
            current = kc.get_client_default_client_scopes(users_client_uuid)
            if any(s["name"] == scope for s in current):
                print(f"Scope '{scope}' already on '{users_client_id}'.")
                continue
            # Keycloak ignores adding a default scope the client already has as optional, and an
            # optional one only reaches tokens that request it (register-virtual-participant does not).
            optional = kc.get_client_optional_client_scopes(users_client_uuid)
            if any(s["id"] == scope_id for s in optional):
                kc.delete_client_optional_client_scope(users_client_uuid, scope_id)
                print(f"Scope '{scope}' was optional on '{users_client_id}', making it default.")
            kc.add_client_default_client_scope(users_client_uuid, scope_id, {})
            print(f"Scope '{scope}' added to '{users_client_id}'.")
        except Exception as e:
            print(f"[WARN] Failed to add scope {scope}: {e}")


def ensure_user_attribute_mapper(kc: KeycloakAdmin, users_client_uuid: str,
                                 users_client_id: str, attribute: str, claim: str = None):
    """Expose a user attribute as a token claim (named after the attribute unless claim is given).

    Setting the attribute on the user is not enough: without a mapper the claim never
    reaches the token. The dashboard reads participant_context_id to tell which tenant
    is signed in, and edc_role to tell a provisioner from an ordinary tenant.
    """
    claim = claim or attribute
    mapper = {
        "name": claim,
        "protocol": "openid-connect",
        "protocolMapper": "oidc-usermodel-attribute-mapper",
        "consentRequired": False,
        "config": {
            "user.attribute": attribute,
            "claim.name": claim,
            "jsonType.label": "String",
            "id.token.claim": "true",
            "access.token.claim": "true",
            "userinfo.token.claim": "true",
            "multivalued": "false",
        },
    }
    try:
        client_info = kc.get_client(client_id=users_client_uuid)
        current = client_info.get("protocolMappers", []) or []
        if any(m["name"] == claim for m in current):
            print(f"{claim} mapper already exists on '{users_client_id}'.")
            return
        kc.add_mapper_to_client(client_id=users_client_uuid, payload=mapper)
        print(f"{claim} mapper added to '{users_client_id}'.")
    except Exception as e:
        print(f"[WARN] Failed to add {claim} mapper: {e}")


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
