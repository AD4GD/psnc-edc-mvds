import os
import sys
import time
import json
from typing import Dict, List
import requests
from keycloak import KeycloakAdmin, KeycloakOpenIDConnection
from keycloak.exceptions import KeycloakGetError

def env(key, default):
    return os.environ.get(key, default)

def wait_for_keycloak(url : str):
    print(f"Waiting for Keycloak at {url}...")
    for _ in range(60):
        print(f"Checking {url}...")
        try:
            # allow_redirects=False ensures we don't follow Keycloak's 302 redirect to localhost (KC_HOSTNAME)
            r = requests.get(url, timeout=2, allow_redirects=False)
            print(f"Status code: {r.status_code}")
            # Accept 200 OK or 302 Found (Redirection means server is up)
            if r.status_code in [200, 301, 302] or r.status_code < 500:
                print("Keycloak is ready.")
                return
        except Exception as e:
            print(f"Connection attempt failed: {e}")
        time.sleep(2)
    print("[ERROR] Keycloak did not start")
    exit(1)

def get_connection(base : str, user : str, password : str) -> KeycloakOpenIDConnection:
    # user_realm_name pins the login to master: without it python-keycloak authenticates in
    # whatever realm change_current_realm last selected, e.g. as that realm's own "admin".
    return KeycloakOpenIDConnection(
        server_url=base + ("/" if not base.endswith("/") else ""),
        username=user,
        password=password,
        realm_name="master",
        user_realm_name="master",
        verify=True
    )


def get_admin(base: str = None, user: str = None, password: str = None, connection: KeycloakOpenIDConnection = None) -> KeycloakAdmin:
    # keycloak library typically appends /auth if needed, but for quarkus (kc > 17) it's just base/
    # If base is http://host:port, we use that.
    if connection is not None:
        return KeycloakAdmin(connection=connection)
    return KeycloakAdmin(
        server_url=base + ("/" if not base.endswith("/") else ""),
        username=user,
        password=password,
        realm_name="master",
        user_realm_name="master",
        verify=True
    )

def required(name: str) -> str:
    value = env(name, "")
    if not value:
        sys.exit(f"[ERROR] {name} is not set")
    return value


def ensure_realm(kc: KeycloakAdmin, realm_name: str, allow_http: bool = False, payload: dict = None, base_file: str = None):
    """Create the realm if missing. An existing realm is left alone, except that allow_http
    (the admin address is plain http, i.e. a dev stack) lets the admin console log in without TLS."""
    desired_ssl = "none"
    try:
        current = kc.get_realm(realm_name)
    except KeycloakGetError:
        current = None

    if current is not None:
        print(f"Realm '{realm_name}' exists.")
        if allow_http and current.get("sslRequired") != desired_ssl:
            print(f"Updating realm '{realm_name}' sslRequired to '{desired_ssl}'...")
            # Keycloak 26 answers a PUT of the full representation with 409 "Realm with same name exists".
            kc.update_realm(realm_name, {"sslRequired": desired_ssl})
    else:
        print(f"Creating realm '{realm_name}'...")
        if payload is None:
            if base_file is not None and os.path.exists(base_file):
                with open(base_file, "r") as f:
                    payload = json.load(f)
            else:
                # Minimal fallback
                payload = {"realm": realm_name, "enabled": True}
        
        payload["realm"] = realm_name
        payload["sslRequired"] = desired_ssl
        kc.create_realm(payload)

def ensure_idp_mapper(kc: KeycloakAdmin, realm: str, idp_alias: str, name: str,
                        mapper_type: str, config: Dict[str, str]) -> None:
    """Ensure an IdP mapper exists."""
    kc.change_current_realm(realm)
    
    # Check if exists
    try:
        mappers = kc.get_idp_mappers(idp_alias)
    except Exception:
        mappers = []
        
    for m in mappers:
        if m['name'] == name:
            # Update? Simplified: just return if exists, or delete and recreate
            print(f"    Mapper '{name}' exists for IdP '{idp_alias}'", file=sys.stderr)
            return

    print(f"=== Creating mapper '{name}' for IdP '{idp_alias}' ===", file=sys.stderr)
    kc.add_mapper_to_idp(idp_alias, {
        "name": name,
        "identityProviderAlias": idp_alias,
        "identityProviderMapper": mapper_type,
        "config": config
    })

def ensure_client(kc: KeycloakAdmin, realm: str, client_def: dict) -> str:
    """Create the client, or update an existing one to match client_def."""
    kc.change_current_realm(realm)
    cid = client_def.get("clientId")
    found_id = kc.get_client_id(cid)
    if found_id is None:
        print(f"Creating client '{cid}' in realm '{realm}'...")
        return kc.create_client(client_def)

    print(f"Updating client '{cid}' in realm '{realm}'...")
    current = kc.get_client(found_id)
    attributes = {**(current.get("attributes") or {}), **client_def.get("attributes", {})}
    kc.update_client(found_id, {**current, **client_def, "attributes": attributes})
    return found_id

def ensure_client_role(kc: KeycloakAdmin, realm: str, client_uuid: str, role_name: str):
    kc.change_current_realm(realm)
    print(f"Creating client role '{role_name}' for client {client_uuid}...")
    kc.create_client_role(client_uuid, {"name": role_name}, skip_exists=True)

def ensure_group(kc: KeycloakAdmin, realm: str, group_name: str, clientRoles: Dict[str, List[str]] = {}) -> str:
    kc.change_current_realm(realm)
    print(f"Ensuring group '{group_name}' in realm '{realm}'...")
    
    group_id = None
    all_groups = kc.get_groups()
    existing = next((g for g in all_groups if g['name'] == group_name), None)
    
    if existing:
        group_id = existing['id']
    else:
        group_id = kc.create_group({"name": group_name})

    if clientRoles and group_id:
        for client_alias, role_names in clientRoles.items():
            client_uuid = kc.get_client_id(client_alias)
            if not client_uuid:
                print(f"[WARN] Client '{client_alias}' not found. Skipping group role assignment.")
                continue
            
            role_reps = []
            for rname in role_names:
                try:
                    r = kc.get_client_role(client_uuid, rname)
                    role_reps.append(r)
                except Exception:
                    print(f"[WARN] Role '{rname}' not found in client '{client_alias}'")
            
            if role_reps:
                kc.assign_group_client_roles(group_id, client_uuid, role_reps)
                print(f"Assigned roles {role_names} from client '{client_alias}' to group '{group_name}'")
    
    return group_id

def ensure_user(kc: KeycloakAdmin, realm: str, username: str, password: str, email : str = None, roles_map : Dict[str, List[str]] = None, groups : List[str] = None) -> str:
    """The password is set when the user is created; RESET_PASSWORDS=true sets it on an existing user too."""
    kc.change_current_realm(realm)
    uid = kc.get_user_id(username)
    created = not uid
    if created:
        print(f"Creating user '{username}' in realm '{realm}'...")
        kc.create_user({
            "username": username,
            "firstName": username,
            "lastName": username,
            "enabled": True, 
            "email": email or f"{username}@example.com", 
            "emailVerified": True
        })
        uid = kc.get_user_id(username)
    
    if created or env("RESET_PASSWORDS", "").lower() == "true":
        kc.set_user_password(uid, password, temporary=False)

    if roles_map:
        # roles_map = { "client_id": ["role1", "role2"] }
        for cid, roles in roles_map.items():
            client_uuid = kc.get_client_id(cid)
            if not client_uuid:
                continue
            
            # Resolve role objects
            role_objs = []
            for rname in roles:
                try:
                    ro = kc.get_client_role(client_uuid, rname)
                    role_objs.append(ro)
                except Exception as e:
                    print(f"[WARN] Role {rname} not found in {cid}: {e}")
            
            if role_objs:
                kc.assign_client_role(uid, client_uuid, role_objs)
    if groups:
        for gname in groups:
            _groups = kc.get_groups()
            group = next((g for g in _groups if g['name'] == gname), None)
            if not group:
                continue
            gid = group.get("id")
            if gid:
                kc.group_user_add(uid, gid)
    return uid


def ensure_dashboard_user(kc: KeycloakAdmin, realm: str, groups: List[str]):
    """Create the dashboard user only on request (CREATE_DASHBOARD_USER=true), so a Keycloak that does
    not need one is not filled with users. Otherwise return the existing DASHBOARD_USER_NAME user, or None."""
    name = env("DASHBOARD_USER_NAME", "")
    if env("CREATE_DASHBOARD_USER", "").lower() == "true":
        return ensure_user(kc, realm, required("DASHBOARD_USER_NAME"), required("DASHBOARD_USER_PASS"), groups=groups)
    kc.change_current_realm(realm)
    return kc.get_user_id(name) if name else None


def ensure_realm_default_groups(kc: KeycloakAdmin, realm: str, group_paths: List[str]) -> None:
    """Ensure default groups for realm self-registration.

    Keycloak stores this in RealmRepresentation.defaultGroups (paths like "/group").
    This corresponds to UI: Realm settings -> User registration -> Default groups.
    """
    kc.change_current_realm(realm)

    current = kc.get_realm(realm)
    existing = set(current.get("defaultGroups") or [])
    desired = {p if p.startswith("/") else f"/{p}" for p in group_paths}

    if desired.issubset(existing):
        return

    current["defaultGroups"] = sorted(existing | desired)
    kc.update_realm(realm, current)


def update_user_attributes(kc: KeycloakAdmin, realm: str, user_id: str, attributes: Dict[str, List[str]]) -> None:
    """Merge attributes into an existing user.

    The whole representation is sent back: Keycloak 26 clears the profile fields a PUT leaves
    out, and a user without them is refused sign-in with "Account is not fully set up".
    """
    kc.change_current_realm(realm)
    user = kc.get_user(user_id)
    user["attributes"] = {**(user.get("attributes") or {}), **attributes}
    kc.update_user(user_id, user)


def ensure_declared_user_attributes(kc: KeycloakAdmin, realm: str, names: List[str]) -> None:
    """Declare attributes in the realm's user profile.

    Keycloak 24+ silently drops undeclared ("unmanaged") user attributes, so without this they
    are never stored and never reach a token.
    """
    kc.change_current_realm(realm)
    profile = kc.get_realm_users_profile()
    declared = {a["name"] for a in profile.get("attributes", [])}
    missing = [n for n in names if n not in declared]
    if not missing:
        return
    print(f"Declaring user profile attributes {missing} in realm '{realm}'...")
    for name in missing:
        profile.setdefault("attributes", []).append({
            "name": name,
            "displayName": name,
            "permissions": {"view": ["admin"], "edit": ["admin"]},
            "multivalued": False,
        })
    kc.update_realm_users_profile(profile)


def ensure_default_client_scope(kc: KeycloakAdmin, realm: str, client_uuid: str, scope_name: str) -> None:
    """Attach a client scope, created if missing, whose name lands in the token's scope claim."""
    kc.change_current_realm(realm)
    scope = kc.get_client_scope_by_name(scope_name)
    scope_id = scope["id"] if scope else kc.create_client_scope({
        "name": scope_name,
        "protocol": "openid-connect",
        "attributes": {"include.in.token.scope": "true", "display.on.consent.screen": "false"},
    })
    attached = {s["name"] for s in kc.get_client_default_client_scopes(client_uuid)}
    if scope_name in attached:
        return
    # Keycloak ignores adding a default scope the client already has as optional, and an
    # optional one only reaches tokens that request it (register-virtual-participant does not).
    if any(s["id"] == scope_id for s in kc.get_client_optional_client_scopes(client_uuid)):
        print(f"Client scope '{scope_name}' is optional, making it default...")
        kc.delete_client_optional_client_scope(client_uuid, scope_id)
    print(f"Adding default client scope '{scope_name}'...")
    kc.add_client_default_client_scope(client_uuid, scope_id, {})


def user_attribute_mapper(attribute: str, claim: str = None) -> dict:
    claim = claim or attribute
    return {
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
            "introspection.token.claim": "true",
            "multivalued": "false",
        },
    }


def audience_mapper(audience: str) -> dict:
    return {
        "name": f"audience-{audience}",
        "protocol": "openid-connect",
        "protocolMapper": "oidc-audience-mapper",
        "consentRequired": False,
        "config": {
            "included.client.audience": audience,
            "id.token.claim": "false",
            "access.token.claim": "true",
            "introspection.token.claim": "true",
        },
    }


def ensure_protocol_mapper(kc: KeycloakAdmin, realm: str, client_uuid: str, mapper: dict) -> None:
    """Add the mapper to the client, or update the client's mapper of the same name."""
    kc.change_current_realm(realm)
    existing = next((m for m in kc.get_mappers_from_client(client_uuid) if m["name"] == mapper["name"]), None)
    # Keycloak cannot change a mapper's type in place (e.g. a former hard-coded "role" claim).
    if existing is not None and existing.get("protocolMapper") != mapper["protocolMapper"]:
        kc.remove_client_mapper(client_uuid, existing["id"])
        existing = None
    if existing is None:
        print(f"Adding protocol mapper '{mapper['name']}'...")
        kc.add_mapper_to_client(client_uuid, mapper)
    else:
        kc.update_client_mapper(client_uuid, existing["id"], {**mapper, "id": existing["id"]})


def ensure_realm_roles(kc: KeycloakAdmin, realm: str, names: List[str]) -> None:
    kc.change_current_realm(realm)
    for name in names:
        kc.create_realm_role({"name": name}, skip_exists=True)


def ensure_composite_realm_role(kc: KeycloakAdmin, realm: str, name: str, includes: List[str]) -> None:
    """Make the realm role `name` also grant `includes`; a token then lists all of them."""
    kc.change_current_realm(realm)
    present = {r["name"] for r in kc.get_composite_realm_roles_of_role(name)}
    missing = [kc.get_realm_role(n) for n in includes if n not in present]
    if missing:
        print(f"Adding {[r['name'] for r in missing]} to realm role '{name}'...")
        kc.add_composite_realm_roles_to_role(name, missing)


def assign_realm_roles(kc: KeycloakAdmin, realm: str, user_id: str, names: List[str]) -> None:
    kc.change_current_realm(realm)
    kc.assign_realm_roles(user_id, [kc.get_realm_role(name) for name in names])
