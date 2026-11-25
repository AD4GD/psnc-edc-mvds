from datetime import datetime, timedelta, timezone
from uuid import uuid4

from api.core.logging_config import setup_logging
from api.core.settings import KeyVaultSettings, VerifiableCredentialsSettings
from api.models.dto.local import PublicKeyType
from api.models.dto.requests import GenerateVcRequest
from api.services.app.status_list_service import status_entry, status_list_service
from api.services.clients import async_postgres_service, vault_service
from api.templates.credentials import (
    dataprocessor_context_template,
    jsonld_vc_template,
    jsonld_vc_credential_template,
    membership_context_template,
)
from api.templates.dict_templates import JsonLdDict
from api.templates.template_filler import render_json_template_string

logger = setup_logging()

MEMBERSHIP_CREDENTIAL = "MembershipCredential"
DATAPROCESSOR_CREDENTIAL = "DataProcessorCredential"
FEDERATED_CATALOG_CREDENTIAL = "FederatedCatalogCredential"
# what participants can obtain; FEDERATED_CATALOG_CREDENTIAL is issued to the Federated Catalog only
SUPPORTED_CREDENTIAL_TYPES = [MEMBERSHIP_CREDENTIAL, DATAPROCESSOR_CREDENTIAL]
# Default set for the catalog. A dataspace can narrow it (iSHARE keeps only the catalog credential).
FEDERATED_CATALOG_CREDENTIAL_TYPES = [*SUPPORTED_CREDENTIAL_TYPES, FEDERATED_CATALOG_CREDENTIAL]

# JSON-LD term mappings per credential type - must cover the claims the builders below emit.
CONTEXTS_BY_TYPE = {
    MEMBERSHIP_CREDENTIAL: membership_context_template,
    DATAPROCESSOR_CREDENTIAL: dataprocessor_context_template,
    FEDERATED_CATALOG_CREDENTIAL: membership_context_template,
}

# The catalog's credential carries only its own type: a second MembershipCredential type in the same
# credential would make the catalog satisfy membership policies (EDC accepts an issuer trusted for any
# of a credential's types). Connectors ask for it with a default DCP scope of its own.
VC_TYPES_BY_CREDENTIAL = {
    FEDERATED_CATALOG_CREDENTIAL: [FEDERATED_CATALOG_CREDENTIAL],
}


def _iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_membership_claims(participant=None, participant_context_id: str | None = None) -> dict:
    """Membership claims come from the participant's organization profile.

    The bootstrap /issue flow has no participant row - it falls back to minimal
    defaults so init-identity-hub keeps producing policy-compatible credentials.
    """
    if participant is None:
        return {
            "membershipType": "FullMember",
            "name": participant_context_id or "unknown",
            "since": _iso_now(),
        }

    claims = {
        "membershipType": "FullMember",
        "name": participant.name,
        "legalName": participant.full_name,
        "vatNumber": participant.VAT_number,
        "contact": participant.email,
        "since": participant.created_at.replace(microsecond=0).isoformat().replace("+00:00", "Z") if participant.created_at else _iso_now(),
    }
    if participant.location and participant.location.country:
        claims["country"] = participant.location.country
    return claims


def build_dataprocessor_claims(region: str, purpose: str) -> dict:
    """DataProcessor claims are declared by the user at issue time (unverified for now)."""
    return {
        "region": region,
        "purpose": purpose,
        "contractVersion": VerifiableCredentialsSettings.contract_version,
        "level": "processing",
    }


class VcGeneratorService:
    """
    Builds and signs the requested set of Verifiable Credentials:
      - per requested credential type, render the JSON-LD credential with the
        supplied claims and real issuance/expiration dates
      - sign the JWT-VC via Vault Transit
      - wrap each credential in the Identity Hub manifest shape
    """

    def __init__(self):
        self.postgres = async_postgres_service
        self.vault = vault_service
        # transit key name and jwt alg from settings
        self.key_name = getattr(KeyVaultSettings, "key_name", "key_name")
        self.jwt_alg = getattr(KeyVaultSettings, "rs_jwt_alg", "RS256")

    async def get_raw_vc(self, req: GenerateVcRequest, credential, verification_method, credential_type, expires_at: datetime) -> str:

        vc = {
            "@context": [
                "https://www.w3.org/2018/credentials/v1",
                "https://w3id.org/security/suites/jws-2020/v1",
                "https://www.w3.org/ns/did/v1",
                CONTEXTS_BY_TYPE[credential_type],
            ],
            **credential
        }

        issuer = vc.get("issuer")
        vc["issuer"] = issuer.get("id")

        cs = vc.get("credentialSubject")
        entry = cs[0]

        subject_id = entry.get("id")
        claims = entry.get("claims", {})

        vc["credentialSubject"] = {
            "id": subject_id,
            **claims
        }

        statuses = vc.get("credentialStatus") or []
        if statuses:
            vc["credentialStatus"] = {"id": statuses[0]["id"], "type": statuses[0]["type"], **statuses[0]["additionalProperties"]}

        vc = {k: v for k, v in vc.items() if v is not None}

        now = datetime.now(timezone.utc)
        claims = {
            "iss": VerifiableCredentialsSettings.vc_issuer_did,
            "sub": req.connector_did,
            "aud": req.connector_did,
            "iat": int(now.timestamp()),
            "exp": int(expires_at.timestamp()),
            "vc": vc
        }
        token = await vault_service.make_jwt(claims, key_name=self.key_name, verification_method=verification_method)

        return token

    async def create_vc_set(self, req: GenerateVcRequest, allowed_types=SUPPORTED_CREDENTIAL_TYPES) -> list[tuple[dict, str]]:

        public_key: PublicKeyType = vault_service.get_public_key(self.key_name)
        now = datetime.now(timezone.utc).replace(microsecond=0)
        expires_at = now + timedelta(days=VerifiableCredentialsSettings.vc_validity_days)
        now_iso = now.isoformat().replace("+00:00", "Z")
        expiration_iso = expires_at.isoformat().replace("+00:00", "Z")

        verification_method = f"{VerifiableCredentialsSettings.vc_issuer_did}#key-{public_key['version']}"

        generated_vcs = []
        for credential_type in req.credential_types:
            if credential_type not in allowed_types:
                raise ValueError(f"Unsupported credential type: {credential_type}")

            cred_props_json = {
                "claims": dict(req.claims_by_type.get(credential_type, {})),
                "id": req.connector_did,
            }

            vc_id = uuid4()
            vc_credential_str = render_json_template_string(
                jsonld_vc_credential_template,
                JsonLdDict(
                    vc_id=str(vc_id),
                    credential_props=cred_props_json,
                    credential_types=["VerifiableCredential", *VC_TYPES_BY_CREDENTIAL.get(credential_type, [credential_type])],
                    issuer_did=VerifiableCredentialsSettings.vc_issuer_did,
                    issuance_date=now_iso,
                    expiration_date=expiration_iso,
                ),
            )

            status = status_entry(await status_list_service.allocate(vc_id, credential_type, req.connector_did))
            # the Identity Hub manifest carries EDC's CredentialStatus shape; the signed VC the W3C one (get_raw_vc)
            vc_credential_str["credentialStatus"] = [{
                "id": status["id"], "type": status["type"],
                "additionalProperties": {k: v for k, v in status.items() if k not in ("id", "type")},
            }]

            raw_vc = await self.get_raw_vc(req, vc_credential_str, verification_method, credential_type, expires_at)

            jsonld_vc_manifest_str = render_json_template_string(
                jsonld_vc_template,
                JsonLdDict(
                    participant_context_id=req.participant_context_id,
                    vc_format=req.vc_format,
                    raw_vc=raw_vc,
                    credential=vc_credential_str
                ),
            )

            generated_vcs.append((jsonld_vc_manifest_str, credential_type))

        return generated_vcs


vc_generator_service = VcGeneratorService()
