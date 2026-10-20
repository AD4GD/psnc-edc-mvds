#!/usr/bin/env python3
"""Onboards the devstack's demo participants through the Data Space Hub, as the portal does.

Local development only: it confirms registrations with the link from Mailpit and sets known
passwords through the Keycloak admin API, both of which a real participant does by hand.
Every step checks the current state first, so re-running is safe.
"""

import argparse
import json
import re
import sys
import time
from urllib.parse import quote

import requests
from keycloak import KeycloakAdmin, KeycloakOpenIDConnection

CONFIRM_LINK = re.compile(r"https?://[^\s\"'<>]+/email-confirm\?token=[^\s\"'<>&]+")
CREDENTIAL_TYPES = ("MembershipCredential", "DataProcessorCredential")
MAIL_WAIT_SECONDS = 120
SERVICE_WAIT_SECONDS = 300


class SeedError(Exception):
    pass


def log(message: str):
    print(f"[seed-onboarding] {message}", flush=True)


def credential_types(entries) -> set:
    """Types of the credentials an Identity Hub lists, wherever its version nests them."""
    types = set()
    for entry in entries or []:
        container = entry.get("verifiableCredential") or {}
        credential = container.get("credential") or entry.get("credential") or {}
        raw = credential.get("type") or entry.get("type") or []
        types.update([raw] if isinstance(raw, str) else raw)
    return types


class Seeder:
    def __init__(self, config: dict):
        self.cfg = config
        self.hub_url = config["hub_url"].rstrip("/")
        self.hub = self.hub_url + "/api/v1"
        self.mailpit = config["mailpit_url"].rstrip("/")
        self.password = config["password"]
        kc = config["keycloak"]
        self.kc_url = kc["url"].rstrip("/")
        self.dataspace_realm = kc["dataspace_realm"]
        self.cli_client_id = kc["cli_client_id"]
        self.virtual_realm = kc["virtual_connector_realm"]
        # user_realm_name keeps the login in master; otherwise python-keycloak authenticates in the
        # realm last selected, where "admin" is the portal administrator without admin API rights
        self.kc_admin = KeycloakAdmin(connection=KeycloakOpenIDConnection(
            server_url=self.kc_url + "/",
            username=kc["admin_user"],
            password=kc["admin_password"],
            realm_name="master",
            user_realm_name="master",
            verify=True,
        ))

    # --- plumbing ---

    def wait_until_up(self):
        # /docs rather than /health: the latter answers 503 while any of its dependencies is down
        for name, url in (("Data Space Hub", self.hub_url + "/docs"), ("Mailpit", self.mailpit + "/api/v1/info")):
            deadline = time.time() + SERVICE_WAIT_SECONDS
            while True:
                try:
                    if requests.get(url, timeout=5).status_code < 500:
                        break
                except requests.RequestException:
                    pass
                if time.time() > deadline:
                    raise SeedError(f"{name} is not reachable at {url}")
                time.sleep(3)

    def login(self, username: str, password: str) -> str:
        r = requests.post(
            f"{self.kc_url}/realms/{self.dataspace_realm}/protocol/openid-connect/token",
            data={"grant_type": "password", "client_id": self.cli_client_id,
                  "username": username, "password": password},
            timeout=15,
        )
        if not r.ok:
            raise SeedError(f"login as '{username}' failed: HTTP {r.status_code} {r.text}")
        return r.json()["access_token"]

    def admin_token(self) -> str:
        admin = self.cfg["admin"]
        return self.login(admin["username"], admin["password"])

    def call(self, method: str, path: str, token: str = None, **kwargs):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        r = requests.request(method, self.hub + path, headers=headers, timeout=180, **kwargs)
        if not r.ok:
            raise SeedError(f"{method} {path} -> HTTP {r.status_code}: {r.text}")
        return r.json() if r.content else None

    def set_known_password(self, realm: str, username: str):
        """Replace the emailed temporary password, so the account can log in without a browser."""
        self.kc_admin.change_current_realm(realm)
        user_id = self.kc_admin.get_user_id(username)
        if user_id is None:
            raise SeedError(f"Keycloak user '{username}' not found in realm '{realm}'")
        self.kc_admin.set_user_password(user_id, self.password, temporary=False)
        user = self.kc_admin.get_user(user_id)
        if user.get("requiredActions"):
            # the full representation: Keycloak 26 clears the profile fields a PUT leaves out
            user["requiredActions"] = []
            self.kc_admin.update_user(user_id, user)

    # --- registration ---

    def find_registration(self, email: str):
        registrations = self.call("GET", "/registration/request/list", self.admin_token(), params={"limit": 1000})
        mine = [r for r in registrations if (r.get("request_form") or {}).get("email", "").lower() == email.lower()]
        return max(mine, key=lambda r: r.get("created_at") or "", default=None)

    def register(self, participant: dict) -> dict:
        form = {key: participant[key] for key in ("name", "full_name", "VAT_number", "email", "location")}
        self.call("POST", "/registration/request", json=form)
        registration = self.find_registration(participant["email"])
        if registration is None:
            raise SeedError(f"{participant['email']}: registration request not found after submitting it")
        log(f"Registered {participant['email']}")
        return registration

    def confirmation_link(self, email: str, refused: set) -> str:
        deadline = time.time() + MAIL_WAIT_SECONDS
        while time.time() < deadline:
            found = requests.get(f"{self.mailpit}/api/v1/search", params={"query": f"to:{email}"}, timeout=10)
            found.raise_for_status()
            for message in found.json().get("messages", []):  # newest first
                body = requests.get(f"{self.mailpit}/api/v1/message/{message['ID']}", timeout=10).json()
                match = CONFIRM_LINK.search((body.get("HTML") or "") + (body.get("Text") or ""))
                if match and match.group(0) not in refused:
                    return match.group(0)
            time.sleep(2)
        raise SeedError(f"no confirmation email for {email} in Mailpit ({self.mailpit}) after {MAIL_WAIT_SECONDS}s")

    def confirm_email(self, email: str, refused: set) -> bool:
        link = self.confirmation_link(email, refused)
        r = requests.get(link, allow_redirects=False, timeout=15)
        if r.status_code in (301, 302, 303, 307) and "status=error" not in r.headers.get("Location", ""):
            return True
        refused.add(link)
        return False

    def ensure_approved(self, participant: dict):
        email = participant["email"]
        registration = self.find_registration(email)
        if registration and registration["status"] == "REJECTED":
            raise SeedError(f"{email}: the registration was rejected; delete it in the portal and re-run")
        if registration and registration["status"] in ("APPROVED", "ONBOARDED"):
            log(f"{email} is already onboarded")
            return

        if registration is None:
            registration = self.register(participant)
        refused = set()
        if not registration["email_confirmed"] and not self.confirm_email(email, refused):
            # the link expired (30 min) - start the registration over
            self.call("DELETE", f"/registration/request/{registration['id']}", self.admin_token())
            registration = self.register(participant)
            if not self.confirm_email(email, refused):
                raise SeedError(f"{email}: the hub refused the confirmation link")

        action = "retry" if registration.get("error_detail") else "approve"
        self.call("PUT", f"/registration/request/{registration['id']}/{action}", self.admin_token())
        registration = self.find_registration(email)
        if registration["status"] not in ("APPROVED", "ONBOARDED"):
            raise SeedError(f"{email}: approval failed: {registration.get('error_detail')}")
        log(f"Approved {email}")

    # --- connectors ---

    def ensure_connector_credentials(self, connector: dict, token: str):
        """Register a participant-run connector and push any credential its Identity Hub lacks."""
        registered = self.call("GET", "/participants/me/connectors", token)
        record = next((c for c in registered if c["did"] == connector["did"]), None)
        if record is None:
            record = self.call("POST", "/participants/me/connectors", token, json={
                key: connector[key] for key in
                ("name", "did", "participant_context_id", "dsp_url", "identity_hub_url", "visible_in_catalog")
            })
            log(f"Registered connector {connector['did']}")

        missing = [t for t in CREDENTIAL_TYPES if t not in self.identity_hub_credential_types(connector)]
        if not missing:
            log(f"{connector['did']} already holds {', '.join(CREDENTIAL_TYPES)}")
            return
        request = {"connector_id": record["id"], "credential_types": missing}
        if "DataProcessorCredential" in missing:
            request["claims"] = self.cfg["dataprocessor_claims"]
        issued = self.call("POST", "/verifiable-credentials/request", token, json=request)["credentials"]
        for credential in issued:
            self.call("POST", f"/verifiable-credentials/{credential['id']}/push", token, json={
                "identity_hub_identity_url": connector["identity_hub_url"],
                "identity_hub_api_key": connector["identity_hub_api_key"],
            })
        log(f"Pushed {', '.join(missing)} to {connector['did']}")

    def identity_hub_credential_types(self, connector: dict) -> set:
        context = quote(connector["participant_context_id"], safe="")
        r = requests.get(
            f"{connector['identity_hub_url'].rstrip('/')}/v1alpha/participants/{context}/credentials",
            headers={"x-api-key": connector["identity_hub_api_key"]},
            timeout=15,
        )
        if not r.ok:
            raise SeedError(f"listing credentials of {connector['did']} failed: HTTP {r.status_code} {r.text}")
        return credential_types(r.json())

    def ensure_virtual_connector(self, virtual: dict, token: str):
        """Register the participant in the data space's virtual connector (keys, contexts, VCs)."""
        info = self.call("GET", "/participants/me/virtual-connector-registration", token)
        if info.get("registered"):
            log(f"'{info.get('participant_context_id')}' is already registered in the virtual connector")
        else:
            self.call("POST", "/participants/me/virtual-connector-registration", token, json=virtual)
            log(f"Registered '{virtual['login']}' in the virtual connector")
        self.set_known_password(self.virtual_realm, virtual["login"])

    # --- main flow ---

    def onboard(self, participant: dict):
        log(f"--- {participant['name']} ({participant['email']}) ---")
        self.ensure_approved(participant)
        self.set_known_password(self.dataspace_realm, participant["email"])
        token = self.login(participant["email"], self.password)
        if "connector" in participant:
            self.ensure_connector_credentials(participant["connector"], token)
        if "virtual_connector" in participant:
            self.ensure_virtual_connector(participant["virtual_connector"], token)

    def ensure_federated_catalog_credentials(self):
        """Provisions the catalog's IH context and VCs.

        The hub tries at startup, but only provisions on a 404, and a fresh fc-ih answers 401
        until the identity phase has created its super-user.
        """
        result = self.call("POST", "/fc/credentials", self.admin_token())
        log(f"Federated Catalog credentials: {json.dumps(result)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", required=True, help="participants and service URLs (bin/dataspace/devstack.json)")
    args = parser.parse_args()
    with open(args.config) as f:
        config = json.load(f)

    seeder = Seeder(config)
    try:
        seeder.wait_until_up()
        for participant in config["participants"]:
            seeder.onboard(participant)
        seeder.ensure_federated_catalog_credentials()
    except SeedError as e:
        print(f"[seed-onboarding] FAIL: {e}", file=sys.stderr)
        sys.exit(1)
    log("All participants onboarded")


if __name__ == "__main__":
    main()
