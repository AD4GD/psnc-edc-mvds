from typing import Literal, Optional

from api.models.dto.local import KeyTypeEnum
from pydantic import Field
from pydantic_settings import BaseSettings


class ProjectSettings(BaseSettings):
    service_name: str = Field(..., alias="SERVICE_NAME")
    issuer_did: str = Field(..., alias="ISSUER_DID")
    port: int = Field(8000, alias="API_PORT")
    service_version: str = "0.0.0"
    frontend_url: str = Field("http://localhost", alias="FRONTEND_URL")
    app_url: str = Field("http://localhost:8000", alias="APP_URL")
    is_skip_init: bool = Field(False, alias="IS_SKIP_INIT")
    # Optional: when unset, admin API endpoints are publicly accessible (no key required).
    dsh_api_key: Optional[str] = Field(None, alias="DSH_API_KEY")
    admin_email: str = Field("", alias="ADMIN_EMAIL")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }


class PostgreSQLSettings(BaseSettings):
    postgres_host: str = Field(..., alias="POSTGRESQL_HOST")
    postgres_port: int = Field(..., alias="POSTGRESQL_PORT")
    postgres_db: str = Field(..., alias="POSTGRESQL_DB")
    postgres_user: str = Field(..., alias="POSTGRESQL_USERNAME")
    postgres_password: str = Field(..., alias="POSTGRESQL_PASSWORD")

    @property
    def postgres_uri(self) -> str:
        return f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }


class KeycloakSettings(BaseSettings):
    keycloak_server_url: str = Field(..., alias="KEYCLOAK_SERVER_URL")
    keycloak_realm: str = Field(..., alias="KEYCLOAK_REALM")
    keycloak_client_id: str = Field(..., alias="KEYCLOAK_CLIENT_ID")
    keycloak_client_secret: Optional[str] = Field(None, alias="KEYCLOAK_CLIENT_SECRET")
    keycloak_admin_username: str = Field("admin", alias="KEYCLOAK_ADMIN_USERNAME")
    keycloak_admin_password: str = Field(..., alias="KEYCLOAK_ADMIN_PASSWORD")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }


class KeyVaultSettings(BaseSettings):
    vault_url: str = Field("http://localhost:8200", alias="VAULT_URL")
    vault_role_id: str = Field(..., alias="VAULT_ROLE_ID")
    vault_secret_id: str = Field(..., alias="VAULT_SECRET_ID")
    vault_kv_mount: str = Field(..., alias="VAULT_KV_MOUNT")
    vault_token: str = Field("vault_token", alias="VAULT_TOKEN")
    # Optional: Namespace for Vault Enterprise
    vault_namespace: str = Field("vault_namespace", alias="VAULT_NAMESPACE")
    # Default key settings
    key_name: str = Field("key_name", alias="KEY_NAME")
    default_key_type: str = Field(KeyTypeEnum.ED25519, alias="DEFAULT_KEY_TYPE")  # For VC signing
    encryption_key_name: str = Field("encryption_key", alias="ENCRYPTION_KEY_NAME")
    default_encryption_key_type: str = Field(KeyTypeEnum.AES256_GCM96, alias="DEFAULT_ENCRYPTION_KEY_TYPE")  # For encryption
    vault_key_auto_rotate_days: int = Field(90, alias="VAULT_KEY_AUTO_ROTATE_DAYS")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }


class VerifiableCredentialsSettings(BaseSettings):
    vc_issuer_did: str = Field(..., alias="ISSUER_DID")
    ishare_issuer_did: str = Field("did:web:vc-issuer.gdds.eu", alias="ISHARE_VC_ISSUER_DID")
    contract_version: str = Field("1.0.0", alias="VC_CONTRACT_VERSION")
    vc_validity_days: int = Field(365, alias="VC_VALIDITY_DAYS")
    renew_before_days: int = Field(30, alias="VC_RENEW_BEFORE_DAYS")
    renewal_interval_hours: int = Field(24, alias="VC_RENEWAL_INTERVAL_HOURS")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }


class EmailServiceSettings(BaseSettings):
    email_svc_endpoint: str = Field(..., alias="EMAIL_SERVICE_SEND_EMAIL_ENDPOINT")
    email_api_key: str = Field(..., alias="EMAIL_SERVICE_API_KEY")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }

class OnboardingSettings(BaseSettings):
    mode: Literal["default", "ishare"] = Field("default", alias="ONBOARDING_MODE")

    @property
    def ishare(self) -> bool:
        return self.mode == "ishare"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }


class FederatedCatalogSettings(BaseSettings):
    did: str = Field(..., alias="FEDERATED_CATALOG_DID")
    dsp_url: str = Field(..., alias="FEDERATED_CATALOG_DSP_URL")
    management_url: str = Field(..., alias="FEDERATED_CATALOG_MANAGEMENT_URL")
    api_key: str = Field(..., alias="FEDERATED_CATALOG_API_KEY")
    identity_hub_identity_url: str = Field(..., alias="FEDERATED_CATALOG_IDENTITY_HUB_IDENTITY_URL")
    identity_hub_credentials_url: str = Field(..., alias="FEDERATED_CATALOG_IDENTITY_HUB_CREDENTIALS_URL")
    identity_hub_api_key: str = Field(..., alias="FEDERATED_CATALOG_IDENTITY_HUB_API_KEY")
    sts_public_key_pem: str = Field(..., alias="FEDERATED_CATALOG_STS_PUBLIC_KEY_PEM")
    targets_url: str = Field(..., alias="FEDERATED_CATALOG_TARGETS_URL")
    # None follows ONBOARDING_MODE: with iSHARE the catalog discovers its targets itself and its
    # directory is read-only, so the hub stops pushing but can still list what it resolves.
    push_targets: Optional[bool] = Field(None, alias="FEDERATED_CATALOG_PUSH_TARGETS")

    # used for VCs issuance on startup
    participant_context_id: str = Field("authority", alias="FEDERATED_CATALOG_PARTICIPANT_CONTEXT_ID")
    issue_credentials_on_startup: bool = Field(True, alias="FEDERATED_CATALOG_ISSUE_CREDENTIALS_ON_STARTUP")
    credentials_retries: int = Field(10, alias="FEDERATED_CATALOG_CREDENTIALS_RETRIES")
    credentials_retry_delay_seconds: int = Field(6, alias="FEDERATED_CATALOG_CREDENTIALS_RETRY_DELAY_SECONDS")
    credential_region: str = Field("EU", alias="FEDERATED_CATALOG_CREDENTIAL_REGION")
    credential_purpose: str = Field("https://w3id.org/dpv#ScientificResearch", alias="FEDERATED_CATALOG_CREDENTIAL_PURPOSE")

    # Credential types issued to the catalog. None keeps the module default (membership,
    # data processor and the catalog credential); iSHARE dataspace sets only the last one.
    credential_types: Optional[list[str]] = Field(None, alias="FEDERATED_CATALOG_CREDENTIAL_TYPES")

    provision_participant_context: bool = Field(True, alias="FEDERATED_CATALOG_PROVISION_PARTICIPANT_CONTEXT")
    identity_hub_base_url: str = Field("", alias="FEDERATED_CATALOG_IDENTITY_HUB_BASE_URL")
    vault_url: str = Field("", alias="FEDERATED_CATALOG_VAULT_URL")
    vault_token: str = Field("", alias="FEDERATED_CATALOG_VAULT_TOKEN")
    vault_secret_mount: str = Field("secret", alias="FEDERATED_CATALOG_VAULT_MOUNT")
    aes_key_alias: str = Field("ih-aes-key", alias="FEDERATED_CATALOG_AES_KEY_ALIAS")
    sts_client_secret_alias: str = Field("fc-sts-client-secret", alias="FEDERATED_CATALOG_STS_CLIENT_SECRET_ALIAS")

    @property
    def normalized_sts_public_key_pem(self) -> str:
        # Allow the PEM to be supplied with escaped newlines via env.
        return self.sts_public_key_pem.replace("\\n", "\n")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }

class VirtualConnectorSettings(BaseSettings):
    """Settings for self-registration into the dataspace-provided virtual connector.

    Defaults match the local docker dev stack (virtual-connector + virtual-ih,
    sharing one vault). Override every secret for real deployments.
    """
    # EDC connector management API + DSP
    management_url: str = Field("http://virtual.connector.localhost/api/management", alias="VIRTUAL_CONNECTOR_MANAGEMENT_URL")
    dsp_url: str = Field("http://virtual.connector.localhost/api/dsp", alias="VIRTUAL_CONNECTOR_DSP_URL")
    # Never called by the hub - handed to the participant's browser, so unlike the
    # URLs around it this one must be publicly reachable.
    dashboard_url: str = Field("http://virtual.dashboard.localhost", alias="VIRTUAL_CONNECTOR_DASHBOARD_URL")
    # Identity: the DID prefix is fixed (it is the virtual connector's Identity Hub);
    # the participant only chooses the last segment (= participant context id).
    did_prefix: str = Field("did:web:virtual.ih.localhost:", alias="VIRTUAL_CONNECTOR_DID_PREFIX")
    identity_hub_identity_url: str = Field("http://virtual.ih.localhost/api/identity", alias="VIRTUAL_CONNECTOR_IH_IDENTITY_URL")
    identity_hub_credentials_url: str = Field("http://virtual.ih.localhost/api/credentials", alias="VIRTUAL_CONNECTOR_IH_CREDENTIALS_URL")
    identity_hub_api_key: str = Field("c3VwZXItdXNlcg==.c3VwZXItc2VjcmV0LWtleQo=", alias="VIRTUAL_CONNECTOR_IH_SUPERUSER_KEY")
    # Hub-issued types for managed tenants; unset = all the hub issues, [] where another issuer covers them.
    credential_types: Optional[list[str]] = Field(None, alias="VIRTUAL_CONNECTOR_CREDENTIAL_TYPES")
    # STS / dataspace profile
    sts_token_url: str = Field("http://virtual.ih.localhost/api/sts/token", alias="VIRTUAL_CONNECTOR_STS_TOKEN_URL")
    dataspace_profile: str = Field("http-dsp-profile-2025-1", alias="VIRTUAL_CONNECTOR_DATASPACE_PROFILE")

    # Virtual dataspace vault (shared by virtual-connector + virtual-ih). The hub
    # writes each participant's per-participant public/private key pair here on
    # registration and deletes them on offboard.
    vault_url: str = Field("http://virtual.vault.localhost", alias="VIRTUAL_CONNECTOR_VAULT_URL")
    vault_token: str = Field("", alias="VIRTUAL_CONNECTOR_VAULT_TOKEN")
    vault_secret_mount: str = Field("secret", alias="VIRTUAL_CONNECTOR_VAULT_MOUNT")

    # Dummy signing key pair (same for everyone for now) - stored per participant
    # under per-participant aliases so create/delete is isolated.
    public_key_pem: str = Field(
        "-----BEGIN PUBLIC KEY-----\n"
        "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE1l0Lof0a1yBc8KXhesAnoBvxZw5r\n"
        "oYnkAXuqCYfNK3ex+hMWFuiXGUxHlzShAehR6wvwzV23bbC0tcFcVgW//A==\n"
        "-----END PUBLIC KEY-----\n",
        alias="VIRTUAL_CONNECTOR_PUBLIC_KEY_PEM",
    )
    private_key_pem: str = Field(
        "-----BEGIN EC PRIVATE KEY-----\n"
        "MHcCAQEEIARDUGJgKy1yzxkueIJ1k3MPUWQ/tbQWQNqW6TjyHpdcoAoGCCqGSM49\n"
        "AwEHoUQDQgAE1l0Lof0a1yBc8KXhesAnoBvxZw5roYnkAXuqCYfNK3ex+hMWFuiX\n"
        "GUxHlzShAehR6wvwzV23bbC0tcFcVgW//A==\n"
        "-----END EC PRIVATE KEY-----\n",
        alias="VIRTUAL_CONNECTOR_PRIVATE_KEY_PEM",
    )
    # Management API service account (Keycloak Resource-Owner Password grant)
    kc_token_url: str = Field(
        "http://data-space-keycloak:8080/realms/Organizations/protocol/openid-connect/token",
        alias="VIRTUAL_CONNECTOR_KC_TOKEN_URL",
    )
    kc_client_id: str = Field("data-space-users", alias="VIRTUAL_CONNECTOR_KC_CLIENT_ID")
    kc_username: str = Field("superuser", alias="VIRTUAL_CONNECTOR_KC_USERNAME")
    kc_password: str = Field("edc", alias="VIRTUAL_CONNECTOR_KC_PASSWORD")
    # Realm the connector participant users live in - kept separate from the portal
    # realm so non-onboarded portal users can't authenticate against the connector.
    kc_realm: str = Field("Organizations", alias="VIRTUAL_CONNECTOR_KC_REALM")

    @property
    def normalized_public_key_pem(self) -> str:
        # Allow the PEM to be supplied with escaped newlines via env.
        return self.public_key_pem.replace("\\n", "\n")

    @property
    def normalized_private_key_pem(self) -> str:
        return self.private_key_pem.replace("\\n", "\n")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }


class PtfSettings(BaseSettings):
    """API v2, which follows the PCSS Trust Framework (README, "API v2")."""

    # Holds profile.json and accession-agreement.json; the bundled CEADS profile when unset.
    profile_dir: Optional[str] = Field(None, alias="PTF_PROFILE_DIR")
    email_confirmation_hours: int = Field(168, alias="PTF_EMAIL_CONFIRMATION_HOURS")
    # The authority signs the trusted issuer list and issues the issuer's own membership (1.2, 9.3).
    # Unset, its DID is <ISSUER_DID>:governance, whose document the hub serves itself.
    governing_authority_did: Optional[str] = Field(None, alias="PTF_GOVERNING_AUTHORITY_DID")
    governing_authority_name: Optional[str] = Field(None, alias="PTF_GOVERNING_AUTHORITY_NAME")
    governing_authority_key_name: Optional[str] = Field(None, alias="PTF_GOVERNING_AUTHORITY_KEY_NAME")
    # Permits HTTP and private addresses for participants' DIDs and endpoints. Local development only.
    allow_insecure_endpoints: bool = Field(False, alias="PTF_ALLOW_INSECURE_ENDPOINTS")
    # How often unfinished issuances and deliveries are repeated; 0 turns it off.
    retry_minutes: int = Field(5, alias="PTF_RETRY_MINUTES")
    # The test participant of the conformance test: a tenant of the hosted connector (README).
    conformance_participant_context: Optional[str] = Field(None, alias="PTF_CONFORMANCE_PARTICIPANT_CONTEXT")
    # The connector lets VIRTUAL_CONNECTOR_KC_USERNAME create tenants, but not request catalogues or negotiate for them.
    conformance_username: Optional[str] = Field(None, alias="PTF_CONFORMANCE_USERNAME")
    conformance_password: Optional[str] = Field(None, alias="PTF_CONFORMANCE_PASSWORD")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }


ProjectSettings = ProjectSettings()
PostgreSQLSettings = PostgreSQLSettings()
KeycloakSettings = KeycloakSettings()
KeyVaultSettings = KeyVaultSettings()
VerifiableCredentialsSettings = VerifiableCredentialsSettings()
EmailServiceSettings = EmailServiceSettings()
FederatedCatalogSettings = FederatedCatalogSettings()
OnboardingSettings = OnboardingSettings()
VirtualConnectorSettings = VirtualConnectorSettings()
PtfSettings = PtfSettings()