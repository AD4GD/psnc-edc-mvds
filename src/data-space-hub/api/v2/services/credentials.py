"""The issued credentials (core 10): who sees them, their status (10.6) and their renewal (10.4)."""
from datetime import timedelta
from typing import Optional

from api.v2 import db
from api.v2.clock import now
from api.v2.errors import conflict, forbidden, invalid, not_found
from api.v2.identities import GOVERNING_AUTHORITY_ID
from api.v2.ids import parse_id
from api.v2.paging import Paging, contains, fetch_page
from api.v2.profile import profile
from api.v2.schemas import Credential, LegalIdentifier, Page, RegistryLookupInput, Session, StatusEntry
from api.v2.services import applications, audit, delivery, issuing, lifecycle
from api.v2.services.conformance import ConformanceTester, subject_of, tested
from api.v2.services.providers import RegistryProvider
from api.v2.wallets import Wallets
from sqlalchemy import String, and_, case, cast, exists, false, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

RENEWAL_WINDOW = timedelta(days=30)
# Issued again on a new decision rather than renewed.
NOT_RENEWED = ("DelegationCredential", "AccessAuthorizationCredential")


def effective_status(credential: db.Credential) -> str:
    """Expiry is not stored: it follows from the validity period, unless the credential was revoked."""
    return "expired" if credential.status != "revoked" and credential.valid_until <= now() else credential.status


def _status_column():
    return case((and_(db.Credential.status != "revoked", db.Credential.valid_until <= now()), "expired"), else_=db.Credential.status)


def renewal_due(credential: db.Credential) -> bool:
    return (
        effective_status(credential) == "valid"
        and credential.replaced_by is None
        and credential.type not in NOT_RENEWED
        and credential.valid_until - now() <= RENEWAL_WINDOW
    )


def to_api(c: db.Credential) -> Credential:
    return Credential(
        id=str(c.id),
        type=c.type,
        holder_id=str(c.holder_id),
        holder_did=c.holder_did,
        holder_name=c.holder.legal_name,
        issuer_id=str(c.issuer_id) if c.issuer_id else GOVERNING_AUTHORITY_ID,
        issuer_did=c.issuer_did,
        issuer_name=c.issuer_name,
        issued_at=c.issued_at,
        valid_from=c.valid_from,
        valid_until=c.valid_until,
        status=effective_status(c),
        status_reason=c.status_reason,
        status_changed_at=c.status_changed_at,
        claims=c.claims,
        replaces=str(c.replaces_id) if c.replaces_id else None,
        replaced_by=str(c.replaced_by.id) if c.replaced_by else None,
        delivery=c.delivery,
        status_entries=[
            StatusEntry(purpose=e.purpose, status_list_id=str(e.status_list_id), status_list_credential=e.status_list.url, index=e.position)
            for e in c.status_entries
        ],
    )


# ── Reading ───────────────────────────────────────────────────────


def _visible_to(caller: Session):
    p = profile()
    hidden = [
        t for t, module in (("DelegationCredential", p.delegation), ("AccessAuthorizationCredential", p.access_authorization)) if not module.enabled
    ]
    statement = select(db.Credential).where(db.Credential.type.not_in(hidden)) if hidden else select(db.Credential)
    if caller.has_role("governingAuthority"):
        return statement
    visible = []
    if caller.has_role("issuer") and parse_id(caller.issuer_id or ""):
        visible.append(db.Credential.issuer_id == parse_id(caller.issuer_id))
    if caller.has_role("community") and parse_id(caller.community_id or ""):
        visible.append(db.Credential.holder.has(db.Participant.member_of_id == parse_id(caller.community_id)))
    if caller.has_role("participant") and parse_id(caller.participant_id or ""):
        visible.append(db.Credential.holder_id == parse_id(caller.participant_id))
    return statement.where(or_(*visible) if visible else false())


def _due():
    successor = aliased(db.Credential)
    return and_(
        db.Credential.status == "valid",
        db.Credential.valid_until > now(),
        db.Credential.valid_until <= now() + RENEWAL_WINDOW,
        db.Credential.type.not_in(NOT_RENEWED),
        ~exists().where(successor.replaces_id == db.Credential.id),
    )


async def list_credentials(
    session: AsyncSession,
    caller: Session,
    page: Paging,
    *,
    holder_id: Optional[str] = None,
    issuer_id: Optional[str] = None,
    statuses: Optional[list[str]] = None,
    credential_type: Optional[str] = None,
    only_due: bool = False,
    q: Optional[str] = None,
) -> Page[Credential]:
    statement = _visible_to(caller)
    if holder_id:
        statement = statement.where(db.Credential.holder_id == parse_id(holder_id))
    if issuer_id == GOVERNING_AUTHORITY_ID:
        statement = statement.where(db.Credential.issuer_id.is_(None))
    elif issuer_id:
        wanted = parse_id(issuer_id)
        statement = statement.where(db.Credential.issuer_id == wanted if wanted else false())
    if statuses:
        statement = statement.where(_status_column().in_(statuses))
    if credential_type:
        statement = statement.where(db.Credential.type == credential_type)
    if only_due:
        statement = statement.where(_due())
    if q:
        named = db.Credential.holder.has(contains(db.Participant.legal_name, q))
        statement = statement.where(or_(named, contains(db.Credential.holder_did, q), contains(cast(db.Credential.id, String), q)))
    order = (db.Credential.valid_until, db.Credential.id) if only_due else (db.Credential.issued_at.desc(), db.Credential.id)
    rows, total = await fetch_page(session, statement.order_by(*order), page)
    return Page[Credential](items=[to_api(c) for c in rows], total=total)


async def get_credential(session: AsyncSession, caller: Session, credential_id: str) -> Credential:
    pid = parse_id(credential_id)
    found = pid and (await session.scalars(_visible_to(caller).where(db.Credential.id == pid))).unique().first()
    if not found:
        raise not_found("Credential not found.")
    return to_api(found)


# ── Status ────────────────────────────────────────────────────────


async def _load(session: AsyncSession, credential_id: str, *, for_update: bool = False) -> db.Credential:
    pid = parse_id(credential_id)
    statement = select(db.Credential).where(db.Credential.id == pid).execution_options(populate_existing=True)
    if for_update:
        statement = statement.with_for_update(of=db.Credential)
    found = pid and (await session.scalars(statement)).unique().first()
    if not found:
        raise not_found("Credential not found.")
    return found


async def _issued_by(session: AsyncSession, caller: Session, credential_id: str, *, for_update: bool = False) -> db.Credential:
    credential = await _load(session, credential_id, for_update=for_update)
    if not credential.issuer_id and "admission" in caller.functions:
        return credential
    if not credential.issuer_id or str(credential.issuer_id) != caller.issuer_id:
        raise forbidden("An issuer manages only the credentials it issued, and the admission function those of the governing authority (1.2).")
    return credential


async def _set_status(session: AsyncSession, caller: Session, credential: db.Credential, status: str, reason: Optional[str]) -> Credential:
    """The status list changes in the same transaction, so that the record and the list cannot disagree."""
    lifecycle.mark(credential, status, reason)
    await lifecycle.publish(session, [credential, *await lifecycle.what_rested_on(session, credential)])
    credential_id = str(credential.id)
    audit.record(session, caller, f"credential.{status}", credential_id, reason)
    await session.commit()
    return to_api(await _load(session, credential_id))


async def revoke(session: AsyncSession, caller: Session, credential_id: str, reason: str) -> Credential:
    credential = await _issued_by(session, caller, credential_id, for_update=True)
    if not reason.strip():
        raise invalid("State the reason for the revocation.", code="reasonRequired")
    if effective_status(credential) in ("revoked", "expired"):
        raise conflict("status", "The credential is no longer valid.")
    return await _set_status(session, caller, credential, "revoked", reason)


async def suspend(session: AsyncSession, caller: Session, credential_id: str, reason: str, emergency: bool) -> Credential:
    credential = await _issued_by(session, caller, credential_id, for_update=True)
    if not reason.strip():
        raise invalid("State the reason for the suspension.", code="reasonRequired")
    if effective_status(credential) != "valid":
        raise conflict("status", "Only a valid credential can be suspended.")
    return await _set_status(session, caller, credential, "suspended", f"Emergency suspension: {reason}" if emergency else reason)


async def reinstate(session: AsyncSession, caller: Session, credential_id: str, reason: Optional[str]) -> Credential:
    credential = await _issued_by(session, caller, credential_id, for_update=True)
    if effective_status(credential) != "suspended":
        raise conflict("status", "Only a suspended credential can be reinstated.")
    if await lifecycle.is_suspended(session, credential.holder_id):
        raise conflict("participantSuspended", "The participant is suspended; the admission function lifts the suspension (3.7).")
    return await _set_status(session, caller, credential, "valid", reason)


# ── Renewal ───────────────────────────────────────────────────────


def _assert_renewable(credential: db.Credential) -> None:
    if not renewal_due(credential):
        raise conflict("notDue", "Only a valid credential that expires within 30 days and has not been replaced is renewed (10.4).")
    if credential.holder.status != "active":
        raise conflict("status", "Only the credentials of an active participant are renewed (10.4).")


async def _assert_registered(session: AsyncSession, caller: Session, holder: db.Participant, registry: RegistryProvider, consulted: bool) -> None:
    identifier = LegalIdentifier(type=holder.identifier_type, value=holder.identifier_value, register_name=holder.identifier_register)
    if not registry.automated:
        if not consulted:
            raise invalid("Confirm that the register still lists the organisation with the same data (10.4).", code="registerNotConsulted")
        applications.record_consultation(session, caller, identifier, holder.country, holder.legal_name)
        await session.commit()
        return
    name = holder.legal_name
    found = await applications.lookup_registry(session, caller, RegistryLookupInput(identifier=identifier, country=holder.country), registry)
    if not found.found or found.status == "dissolved":
        raise conflict("notFound", "The organisation was no longer found in the register, so the credential is not renewed (10.4).")
    if found.registered_name and found.registered_name.casefold().split() != name.casefold().split():
        raise conflict("dataChanged", f"The register now names the organisation {found.registered_name}, so the credential is not renewed (10.4).")


async def renew(
    session: AsyncSession,
    caller: Session,
    credential_id: str,
    register_consulted: bool,
    registry: RegistryProvider,
    tester: ConformanceTester,
    wallets: Wallets,
) -> Credential:
    old = await _issued_by(session, caller, credential_id)
    _assert_renewable(old)
    await _assert_registered(session, caller, old.holder, registry, register_consulted)
    old = await _load(session, credential_id)
    subject = subject_of(old.holder)
    test = await tested(session, tester, subject)

    old = await _load(session, credential_id, for_update=True)
    _assert_renewable(old)
    old.holder.last_conformance = test.model_dump(mode="json", by_alias=True)
    if not test.passed:
        await session.commit()
        failed = " ".join(c.detail for c in test.checks if not c.passed)
        raise conflict("conformance", f"The conformance test failed, so the credential is not renewed: {failed} (4.2).")
    with issuing.refused_out_of_scope(old.type):
        if old.type == issuing.MEMBERSHIP:
            new = await issuing.issue_membership(session, old.holder, application_id=old.application_id, replaces=old)
        else:
            new = await issuing.issue(session, old.type, old.holder, old.claims, application_id=old.application_id, replaces=old)
    new_id = new.id
    audit.record(session, caller, "credential.renewed", new_id, f"Replaces {credential_id}")
    await session.commit()
    await delivery.deliver(session, new_id, wallets)
    return to_api(await _load(session, str(new_id)))
