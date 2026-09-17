#!/usr/bin/env python3
"""
configure_dataspace.py

Configures the shared Data Space Keycloak.

The Keycloak instance hosts a single shared "Onboarding" realm used by:
1. The Data Space Hub services (data-space-users client, federated-catalog, ...).
2. The iSHARE Onboarding Portal (frontend + onboarding-backend clients, eHerkenning broker).

The realm itself is imported at Keycloak startup from the realm-export baked
into the identity-provider image (onboarding-realm.json). This script only
adds runtime clients / users on top of the imported realm.

Note: the legacy DAPS realm and the sovity DAT mapper have been removed.
"""

import os
import json
import time
import requests
import keycloak_utils as ku

KC_BASE = ku.env("KC_BASE", "http://dsh.keycloak.localhost")
KC_USER = ku.env("KC_USER", "admin")
KC_PASS = ku.env("KC_PASS", "edc")
REALM = ku.env("REALM_NAME", "Organizations") # Shared Data Space / Onboarding Portal realm

RS_URL = ku.env("WEB_HTTP_RS_URI", "http://registration-service-backend:8182")
RS_USER = ku.env("RS_USERNAME", "rs-admin")
RS_PASS = ku.env("RS_PASSWORD", "edc")

# --- Main ---

def main():
    ku.wait_for_keycloak(KC_BASE)
    conn = ku.get_connection(KC_BASE, KC_USER, KC_PASS)
    kc = ku.get_admin(connection=conn)

    print("=== Configuring Master Realm ===")
    ku.ensure_realm(kc, "master")

    # --- Data Space Realm Configuration ---
    # The Organizations realm is imported at Keycloak startup from the
    # realm-export baked into the identity-provider image. ensure_realm only
    # tweaks sslRequired when the realm already exists; it does NOT recreate
    # it (so the imported broker/clients/flows are preserved).
    print("=== Configuring Data Space Realm ===")
    ku.ensure_realm(kc, REALM)
    
    # 2. Clients
    # C. Data Space UI Client
    ku.ensure_client(kc, REALM, {
        "clientId": "data-space-users",
        "publicClient": True,
        "directAccessGrantsEnabled": True,
        "standardFlowEnabled": True,
        "redirectUris": ["*"],
        "webOrigins": ["*"]
    })
    # 3. Users (RS Admin)
    if RS_USER and RS_PASS:
        ku.ensure_user(kc, REALM, RS_USER, RS_PASS, email=f"{RS_USER}@example.com")

    print("=== Data Space Configuration Complete ===")

if __name__ == "__main__":
    main()
