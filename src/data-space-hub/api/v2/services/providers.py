"""What onboarding needs from outside the database: accounts, email and registers.

Each is a small interface with one default implementation, which the tests replace.
"""
from dataclasses import dataclass
from typing import Optional, Protocol

from api.services.clients import EmailService, keycloak_service
from api.v2.clock import now
from api.v2.schemas import LegalIdentifier, RegistryLookupResult


class AccountConflict(Exception):
    """The email address already belongs to an account of another application."""


class MailError(Exception):
    pass


@dataclass
class ApplicantAccount:
    user_id: str
    # Set only when the account was created now; an existing account keeps its password.
    temporary_password: Optional[str]


class Accounts(Protocol):
    def ensure_applicant(self, email: str, name: str, application_id: str) -> ApplicantAccount: ...

    def link_participant(self, user_id: str, participant_id: str) -> None: ...


class Mailer(Protocol):
    def send(self, recipient: str, subject: str, html_body: str) -> None: ...


class RegistryProvider(Protocol):
    name: str
    # Whether `lookup` really consults a register, so that a missing entry means something.
    automated: bool

    def lookup(self, identifier: LegalIdentifier, country: str) -> RegistryLookupResult: ...


def _split_name(name: str) -> tuple[str, str]:
    first, _, last = name.strip().partition(" ")
    return first or name, last or first or name


class KeycloakAccounts:
    """Accounts in the portal's realm, with the roles and attributes that api.v2.session reads."""

    def _admin(self):
        return keycloak_service.keycloak_admin

    def _set_attribute(self, user_id: str, name: str, value: str) -> None:
        # The whole representation goes back: Keycloak 26 clears the profile fields a PUT leaves
        # out, and such a user is refused sign-in with "Account is not fully set up".
        admin = self._admin()
        user = admin.get_user(user_id)
        user["attributes"] = {**(user.get("attributes") or {}), name: [value]}
        admin.update_user(user_id, user)

    def ensure_applicant(self, email: str, name: str, application_id: str) -> ApplicantAccount:
        existing = keycloak_service.get_user_by_email(email)
        if existing:
            linked = ((existing.get("attributes") or {}).get("application_id") or [None])[0]
            if linked and linked != application_id:
                raise AccountConflict(email)
            if not linked:
                self._set_attribute(existing["id"], "application_id", application_id)
                keycloak_service.assign_realm_role(existing["id"], "applicant")
            return ApplicantAccount(user_id=existing["id"], temporary_password=None)

        first, last = _split_name(name)
        user_id = keycloak_service.create_user(email, first, last, attributes={"application_id": [application_id]})
        keycloak_service.assign_realm_role(user_id, "applicant")
        password = keycloak_service.set_temporary_password(user_id)
        return ApplicantAccount(user_id=user_id, temporary_password=password)

    def link_participant(self, user_id: str, participant_id: str) -> None:
        self._set_attribute(user_id, "participant_id", participant_id)


class MailServiceMailer:
    def send(self, recipient: str, subject: str, html_body: str) -> None:
        try:
            result = EmailService.send_email(recipients=[recipient], subject=subject, body=html_body, body_type="html")
        except Exception as e:
            raise MailError(str(e)) from e
        if result.get("code", 500) >= 400:
            raise MailError(f"the mail service answered {result.get('code')}: {result.get('message')}")


class ManualRegistry:
    """No register is connected: the issuer looks the identifier up itself, and the hub records that."""

    name = "manual"
    automated = False

    def lookup(self, identifier: LegalIdentifier, country: str) -> RegistryLookupResult:
        default = "VIES and the national business register" if identifier.type == "vat" else "National business register"
        register = identifier.register_name or default
        return RegistryLookupResult(
            identifier=identifier,
            country=country,
            register=f"{register} (no automated lookup; consult the register directly)",
            found=False,
            checked_at=now(),
        )


accounts: Accounts = KeycloakAccounts()
mailer: Mailer = MailServiceMailer()
registry: RegistryProvider = ManualRegistry()


def get_accounts() -> Accounts:
    return accounts


def get_mailer() -> Mailer:
    return mailer


def get_registry() -> RegistryProvider:
    return registry
