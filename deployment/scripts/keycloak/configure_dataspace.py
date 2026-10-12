#!/usr/bin/env python3
"""Configures the Data Space Keycloak: the data-space-users client and the registration admin user."""

try:
    from . import keycloak_utils as ku
except ImportError:
    import keycloak_utils as ku


def main():
    kc_base = ku.env("KEYCLOAK_ADDRESS", "http://dsh.keycloak.localhost")
    kc_user = ku.env("KEYCLOAK_ADMIN_USER", "admin")
    kc_pass = ku.env("KEYCLOAK_ADMIN_PASSWORD", "edc")
    realm = ku.env("REALM_NAME", "Organizations")
    rs_user = ku.env("RS_USERNAME", "rs-admin")
    rs_pass = ku.env("RS_PASSWORD", "")

    ku.wait_for_keycloak(kc_base)
    conn = ku.get_connection(kc_base, kc_user, kc_pass)
    kc = ku.get_admin(connection=conn)

    print("=== Configuring Master Realm ===")
    ku.ensure_realm(kc, "master")

    print("=== Configuring Data Space Realm ===")
    ku.ensure_realm(kc, realm)
    ku.ensure_client(kc, realm, {
        "clientId": "data-space-users",
        "publicClient": True,
        "directAccessGrantsEnabled": True,
        "standardFlowEnabled": True,
        "redirectUris": ["*"],
        "webOrigins": ["*"],
    })

    if rs_user and rs_pass:
        ku.ensure_user(kc, realm, rs_user, rs_pass, email=f"{rs_user}@example.com")
    else:
        print("[WARN] RS_PASSWORD not set; skipping the registration admin user.")

    print("=== Data Space Configuration Complete ===")


if __name__ == "__main__":
    main()
