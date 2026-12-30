"""Orchestrates self-registration of a participant into the dataspace-provided
virtual connector.

Register (all on the participant's behalf, since they can't hold the connector/IH
admin credentials):
  1. reject if the participant is already registered (offboard first to re-register)
  2. uniqueness check on the chosen login
  3. create participant context in the connector (management API)
  4. push the participant context config (incl. the dataspace profile)
  5. create the participant context in the connector's Identity Hub
  6. issue + push Membership/DataProcessor VCs to that Identity Hub
  7. create a dedicated Keycloak user (in the configured connector realm) carrying
     the participant_context_id attribute; the password is emailed, never stored
  8. optionally register the connector in the Federated Catalog (URL auto-built)
  9. persist a connector row (is_virtual) so it appears in the portal

A participant that is an iSHARE party of its own supplies its party id and its CA-issued
key and certificate, either here or later through `set_ishare_identity`; the material goes
into the virtual connector's vault and the party id into the participant context config.

On any failure after step 3, best-effort rollback runs in reverse order.

Offboard removes everything the registration created, freeing the login for reuse.
"""
from uuid import uuid4

from api.core.ishare_material import IShareMaterial, IShareMaterialError
from api.core.ishare_material import describe as describe_certificate
from api.core.ishare_material import parse as parse_ishare_material
from api.core.logging_config import setup_logging
from api.core.settings import VirtualConnectorSettings as VCS
from api.models.dto.requests import InsertVcRequest, IShareIdentityRequest
from api.services.clients import (
    EmailService,
    async_postgres_service,
    federated_catalog_service,
    keycloak_service,
    virtual_connector_service,
)
from api.services.clients.virtual_connector_service import MAX_LOGIN_LENGTH, MIN_LOGIN_LENGTH
from api.templates.email import virtual_connector_credentials_template
from api.templates.template_filler import render_jinja_template
from fastapi import HTTPException, status

from .vc_saver_service import vc_saver_service
from api.services.app.status_list_service import status_list_service
from api.services.app.credential_renewal_service import virtual_connector_credential_types

logger = setup_logging()


def _dsp_endpoint(login: str) -> str:
    """The participant's DSP endpoint on the shared virtual connector."""
    return f"{VCS.dsp_url.rstrip('/')}/{login}"


def _assert_valid_login(login: str) -> None:
    """Reject a login the downstream systems cannot take.

    Keycloak refuses usernames shorter than MIN_LOGIN_LENGTH, and the participant's
    Vault key aliases are derived from the login, so it needs an upper bound too.
    Checked up front because otherwise both surface late - mid-registration, after a
    rollback - as a misleading 401.
    """
    if not MIN_LOGIN_LENGTH <= len(login) <= MAX_LOGIN_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Participant context id must be between {MIN_LOGIN_LENGTH} and "
                f"{MAX_LOGIN_LENGTH} characters (got {len(login)})."
            ),
        )


def _validate_ishare(ishare: IShareIdentityRequest | None) -> IShareMaterial | None:
    """Parse and check the material before anything is provisioned - a certificate that
    does not match the party id fails at the registry with an opaque invalid_client."""
    if ishare is None:
        return None
    try:
        return parse_ishare_material(
            client_id=ishare.client_id,
            certificate_chain_pem=ishare.certificate_chain_pem,
            private_key_pem=ishare.private_key_pem,
            private_key_password=ishare.private_key_password,
            pkcs12_base64=ishare.pkcs12_base64,
            pkcs12_password=ishare.pkcs12_password,
        )
    except IShareMaterialError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


def _ishare_info(material: IShareMaterial) -> dict:
    """What the portal shows right after an upload, when everything is already in hand."""
    return {
        "client_id": material.client_id,
        "certificate_subject": material.subject,
        "certificate_expires_at": material.not_after.isoformat(),
    }


async def _read_ishare_info(connector) -> dict | None:
    """The identity as the connector and the vault actually hold it - nothing about it is
    stored here, so it cannot go stale behind an out-of-band rotation.

    The certificate is the cheap read (vault token only) and answers everything, since the
    party id is its subject serialNumber; the participant context config is consulted only
    for a certificate that carries none. Best-effort: the card is not worth a 502.
    """
    if not connector.connector_ctx_id:
        return None
    try:
        chain = await virtual_connector_service.read_ishare_certificate(connector.connector_ctx_id)
        if not chain:
            return None
        certificate = describe_certificate(chain)
        client_id = certificate.party_id
        if client_id is None:
            token = await virtual_connector_service.get_management_token()
            entries = await virtual_connector_service.get_config_entries(token, connector.connector_ctx_id)
            client_id = entries.get("ishare.client.id")
        if not client_id:
            return None
        return {
            "client_id": client_id,
            "certificate_subject": certificate.subject,
            "certificate_expires_at": certificate.not_after.isoformat(),
        }
    except Exception as exc:  # pylint: disable=W0718
        logger.warning(f"Could not read the iSHARE identity of '{connector.connector_ctx_id}': {exc}")
        return None


class VirtualRegistrationService:
    async def get_registration(self, participant) -> dict:
        connector = await async_postgres_service.get_virtual_connector(participant.id)
        if not connector:
            return {"registered": False}
        # Asked live: Keycloak never tells the hub about the change, so a stored flag rots.
        password_temporary = (
            keycloak_service.connector_password_is_temporary(connector.keycloak_user_id, realm=VCS.kc_realm)
            if connector.keycloak_user_id
            else None
        )
        return {
            "registered": True,
            "connector_id": str(connector.id),
            "did": connector.did,
            "participant_context_id": connector.participant_context_id,
            "keycloak_username": connector.participant_context_id,
            "sts_secret_alias": connector.sts_secret_alias,
            "visible_in_catalog": bool(connector.visible_in_catalog),
            "dsp_endpoint": _dsp_endpoint(connector.participant_context_id),
            "password_temporary": password_temporary,
            "dashboard_url": VCS.dashboard_url,
            "ishare": await _read_ishare_info(connector),
        }

    async def register(self, participant, login: str, visible_in_catalog: bool = False,
                       ishare: IShareIdentityRequest | None = None) -> dict:
        _assert_valid_login(login)
        material = _validate_ishare(ishare)

        did = f"{VCS.did_prefix}{login}"
        sts_secret_alias = f"{login}-sts-secret"

        await vc_saver_service.assert_membership_issuable()
        # 1: one registration per participant
        if await async_postgres_service.get_virtual_connector(participant.id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You are already registered in the virtual connector. Offboard first to register again.",
            )
        # 2: global uniqueness of the login
        await self._assert_unique(login, did)

        token = await virtual_connector_service.get_management_token()

        created: dict = {}
        try:
            # 3-4: connector participant context + config (config carries the dataspace profile)
            ctx_id = await virtual_connector_service.create_participant_context(token, login, did)
            created["connector_ctx"] = ctx_id

            # provision the per-participant key pair into the virtual dataspace vault
            # before it is referenced by the config and the IH participant context.
            await virtual_connector_service.provision_keys(did)
            created["keys"] = did

            if material:
                await virtual_connector_service.provision_ishare_material(
                    ctx_id, material.private_key_pem, material.certificate_chain_pem)
                created["ishare"] = ctx_id

            await virtual_connector_service.set_config(
                token, ctx_id, did, sts_secret_alias, material.client_id if material else None)

            # 5: identity hub participant context
            await virtual_connector_service.create_ih_participant_context(login, did, sts_secret_alias)
            created["ih_ctx"] = login

            # 6: issue + push VCs (path keyed by login = IH participant context id)
            await vc_saver_service.issue_and_store_vcs(
                credential_types=virtual_connector_credential_types(),
                ctx=InsertVcRequest(
                    connector_did=did,
                    participant_context_id=login,
                    connector_dsp_url=VCS.dsp_url,
                    identity_hub_identity_url=VCS.identity_hub_identity_url,
                    identity_hub_api_key=VCS.identity_hub_api_key,
                ),
                participant_id=str(participant.id),
            )

            # 7: dedicated Keycloak user (in the connector realm) with the participant_context_id attribute
            kc_user_id, temp_password = keycloak_service.create_connector_user(login, login, realm=VCS.kc_realm)
            created["kc_user"] = kc_user_id

            # 8: optional Federated Catalog registration (DSP URL built from dsp_url + login)
            if visible_in_catalog:
                await federated_catalog_service.create_target_node(did, VCS.dsp_url, login)
                created["fc_target"] = did

            # 9: persist connector row (password is NOT stored - it is emailed)
            connector = await async_postgres_service.create_connector({
                "id": uuid4(),
                "participant_id": participant.id,
                "name": f"{login} (virtual connector)",
                "did": did,
                "participant_context_id": login,
                "dsp_url": VCS.dsp_url,
                "identity_hub_url": VCS.identity_hub_identity_url,
                "visible_in_catalog": visible_in_catalog,
                "is_virtual": True,
                "connector_ctx_id": ctx_id,
                "sts_secret_alias": sts_secret_alias,
                "keycloak_user_id": kc_user_id,
            })
            if not connector:
                raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to persist connector record")
        except Exception:
            await self._rollback(token, created, did)
            raise

        # Deliver the connector password by email (never stored/displayed).
        credentials_emailed = self._email_credentials(participant, login, temp_password, did)

        return {
            "message": "Registered in the dataspace virtual connector",
            "connector_id": str(connector.id),
            "did": did,
            "participant_context_id": login,
            "keycloak_username": login,
            "sts_secret_alias": sts_secret_alias,
            "visible_in_catalog": visible_in_catalog,
            "dsp_endpoint": _dsp_endpoint(login),
            "credentials_emailed": credentials_emailed,
            "credentials_emailed_to": participant.email if credentials_emailed else None,
            "dashboard_url": VCS.dashboard_url,
            "ishare": _ishare_info(material) if material else None,
        }

    def _email_credentials(self, participant, login: str, password: str, did: str) -> bool:
        """Email the connector credentials to the participant. Best-effort: a send
        failure is logged and reported, but does not roll back the registration."""
        try:
            EmailService.send_email(
                recipients=[participant.email],
                subject="Your virtual connector credentials",
                body=render_jinja_template(
                    virtual_connector_credentials_template,
                    {
                        "participant_name": participant.full_name or participant.name,
                        "connector_username": login,
                        "connector_password": password,
                        "did": did,
                        "participant_context_id": login,
                        "dashboard_url": VCS.dashboard_url,
                    },
                ),
                body_type="html",
            )
            return True
        except Exception as exc:  # pylint: disable=W0718
            logger.error(f"Failed to email virtual connector credentials to {participant.email}: {exc}")
            return False

    async def offboard(self, participant) -> dict:
        connector = await async_postgres_service.get_virtual_connector(participant.id)
        if not connector:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="You are not registered in the virtual connector.")

        login = connector.participant_context_id
        did = connector.did

        # Federated Catalog target (best-effort)
        if connector.visible_in_catalog:
            try:
                await federated_catalog_service.delete_target_node(did)
            except Exception as exc:  # pylint: disable=W0718
                logger.warning(f"Offboard: failed to remove FC target for {did}: {exc}")

        # Keycloak user (in the connector realm)
        if connector.keycloak_user_id:
            try:
                keycloak_service.delete_user(connector.keycloak_user_id, realm=VCS.kc_realm)
            except Exception as exc:  # pylint: disable=W0718
                logger.warning(f"Offboard: failed to delete Keycloak user {connector.keycloak_user_id}: {exc}")

        # Identity Hub participant context (removes its stored VCs too)
        await virtual_connector_service.delete_ih_participant_context(login)

        # Per-participant key pair in the virtual dataspace vault
        await virtual_connector_service.delete_keys(did)
        if connector.connector_ctx_id:
            # Unconditional: an upload that failed halfway can leave material the row never recorded.
            await virtual_connector_service.delete_ishare_material(connector.connector_ctx_id)

        # Connector participant context
        if connector.connector_ctx_id:
            token = await virtual_connector_service.get_management_token()
            await virtual_connector_service.delete_participant_context(token, connector.connector_ctx_id)

        # Hub-side issued credential records for this connector
        try:
            await status_list_service.revoke(holder_did=did)
            creds = await async_postgres_service.list_issued_credentials(participant_id=str(participant.id))
            for c in creds:
                if (c.credential_metadata or {}).get("connector_did") == did:
                    await async_postgres_service.delete_issued_credential(c.id)
        except Exception as exc:  # pylint: disable=W0718
            logger.warning(f"Offboard: failed to clean issued credentials for {did}: {exc}")

        await async_postgres_service.delete_connector(connector.id)
        return {"message": "Offboarded from the virtual connector. You can register again."}

    async def set_ishare_identity(self, participant, ishare: IShareIdentityRequest) -> dict:
        """Give the participant's managed context its own iSHARE identity, or replace the one
        it has (certificate rotation). The key goes from the request into the vault, nowhere else."""
        connector = await self._require_registration(participant)
        material = _validate_ishare(ishare)

        token = await virtual_connector_service.get_management_token()
        had_identity = await virtual_connector_service.read_ishare_certificate(connector.connector_ctx_id) is not None
        await virtual_connector_service.provision_ishare_material(
            connector.connector_ctx_id, material.private_key_pem, material.certificate_chain_pem)
        try:
            await virtual_connector_service.set_config(
                token, connector.connector_ctx_id, connector.did, connector.sts_secret_alias,
                material.client_id)
        except Exception:
            # A first upload that never reached the config leaves nothing behind; a replacement
            # stays, because it has already overwritten the material the config points at.
            if not had_identity:
                await virtual_connector_service.delete_ishare_material(connector.connector_ctx_id)
            raise

        logger.info(
            f"iSHARE identity set for virtual connector context '{connector.connector_ctx_id}' "
            f"(party '{material.client_id}', certificate valid until {material.not_after:%Y-%m-%d})")
        return {
            "message": "iSHARE identity stored. Participant Registry calls use it from now on.",
            "ishare": _ishare_info(material),
        }

    async def remove_ishare_identity(self, participant) -> dict:
        """Drop the identity; the context falls back to the virtual connector's own party."""
        connector = await self._require_registration(participant)
        if await virtual_connector_service.read_ishare_certificate(connector.connector_ctx_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                detail="This connector has no iSHARE identity of its own.")

        # Config first: the connector stops using the material before it disappears.
        token = await virtual_connector_service.get_management_token()
        await virtual_connector_service.set_config(
            token, connector.connector_ctx_id, connector.did, connector.sts_secret_alias, None)
        await virtual_connector_service.delete_ishare_material(connector.connector_ctx_id)
        return {"message": "iSHARE identity removed. The connector acts as the host party again."}

    async def _require_registration(self, participant):
        connector = await async_postgres_service.get_virtual_connector(participant.id)
        if not connector:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                detail="You are not registered in the virtual connector.")
        if not connector.connector_ctx_id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                                detail="This registration predates participant-context configuration; "
                                       "offboard and register again to use an iSHARE identity.")
        return connector

    async def _assert_unique(self, login: str, did: str) -> None:
        if await async_postgres_service.get_connector_by_did(did):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"'{login}' is already registered (DID {did} exists).")
        try:
            existing_user = keycloak_service.get_user_by_username(login, realm=VCS.kc_realm)
        except Exception as exc:  # pylint: disable=W0718
            logger.warning(f"Could not check Keycloak for existing user '{login}': {exc}")
            existing_user = None
        if existing_user:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"A Keycloak user '{login}' already exists. Choose a different login.")

    async def _rollback(self, token: str, created: dict, did: str) -> None:
        logger.warning(f"Rolling back virtual-connector registration: {list(created)}")
        if created.get("fc_target"):
            try:
                await federated_catalog_service.delete_target_node(did)
            except Exception as exc:  # pylint: disable=W0718
                logger.warning(f"Rollback: failed to delete FC target {did}: {exc}")
        if created.get("kc_user"):
            try:
                keycloak_service.delete_user(created["kc_user"], realm=VCS.kc_realm)
            except Exception as exc:  # pylint: disable=W0718
                logger.warning(f"Rollback: failed to delete Keycloak user {created['kc_user']}: {exc}")
        if created.get("ih_ctx"):
            await virtual_connector_service.delete_ih_participant_context(created["ih_ctx"])
        if created.get("ishare"):
            await virtual_connector_service.delete_ishare_material(created["ishare"])
        if created.get("keys"):
            await virtual_connector_service.delete_keys(created["keys"])
        if created.get("connector_ctx"):
            await virtual_connector_service.delete_participant_context(token, created["connector_ctx"])


virtual_registration_service = VirtualRegistrationService()
