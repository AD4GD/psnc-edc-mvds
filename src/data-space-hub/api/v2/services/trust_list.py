"""The trusted issuer list (core 9.3) as the steering function drafts, signs and publishes it."""
import asyncio
from datetime import datetime

from api.v2 import db
from api.v2 import did as dids
from api.v2.clock import now
from api.v2.credentials import vc_jwt
from api.v2.credentials.dates import iso
from api.v2.credentials.validation import CORE_CONTEXTS
from api.v2.errors import conflict, invalid, not_found
from api.v2.identities import governing_authority, governing_authority_name, public_url
from api.v2.ids import parse_id
from api.v2.profile import profile
from api.v2.schemas import BlockedDid, NewBlockedDid, NewExternalIssuer, Session, TrustedIssuerDraft, TrustedIssuerEntry, TrustedIssuerList
from api.v2.services import audit, roles
from api.v2.services.directory import published_trusted_issuer_list
from api.v2.services.issuing import FRAMEWORK_CREDENTIALS, MEMBERSHIP, add_months
from api.v2.services.lifecycle import LEFT
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

LIST_TYPE = "TrustedIssuerListCredential"
AUTHORITY_ENTRY = "til-governing-authority"
AUTHORITY_TYPES = [MEMBERSHIP, "FederatedCatalogCredential"]
AUTHORITY_POPULATION = "Holders of appointed roles and the catalogue service"
AUTHORITY_MONTHS = 60


# ── Draft ─────────────────────────────────────────────────────────


async def _latest(session: AsyncSession) -> db.TrustedIssuerListVersion | None:
    return (await session.scalars(select(db.TrustedIssuerListVersion).order_by(db.TrustedIssuerListVersion.version.desc()).limit(1))).first()


def _authority_entry(latest: db.TrustedIssuerListVersion | None) -> TrustedIssuerEntry:
    """Keeps the published validity period until half of it has passed, so that the draft changes
    only when there is something to publish."""
    authority = governing_authority()
    entry = TrustedIssuerEntry(
        id=AUTHORITY_ENTRY,
        did=authority.did,
        name=governing_authority_name(),
        credential_types=AUTHORITY_TYPES,
        population=AUTHORITY_POPULATION,
        valid_from=now(),
        valid_until=add_months(now(), AUTHORITY_MONTHS),
        basis="governingAuthority",
    )
    published = next((TrustedIssuerEntry.model_validate(e) for e in (latest.issuers if latest else []) if e["id"] == AUTHORITY_ENTRY), None)
    if published and published.did == entry.did and published.valid_until > add_months(now(), AUTHORITY_MONTHS // 2):
        entry.valid_from, entry.valid_until = published.valid_from, published.valid_until
    return entry


async def _current_issuers(session: AsyncSession, latest: db.TrustedIssuerListVersion | None) -> list[TrustedIssuerEntry]:
    appointments = (await session.scalars(roles.in_effect("issuer"))).unique()
    current = db.ExternalIssuer.valid_until > now()
    external = await session.scalars(select(db.ExternalIssuer).where(current).order_by(db.ExternalIssuer.valid_from, db.ExternalIssuer.id))
    recognised = await session.scalars(
        select(db.Recognition)
        .where(db.Recognition.status == "active", db.Recognition.valid_until > now())
        .order_by(db.Recognition.activated_at, db.Recognition.id)
    )
    return [
        _authority_entry(latest),
        *(
            TrustedIssuerEntry(
                id=f"til-{a.id}",
                did=a.participant.did or "",
                name=a.participant.legal_name,
                credential_types=a.scope.get("credentialTypes") or [],
                population=a.scope.get("population") or "",
                valid_from=a.appointed_at,
                valid_until=a.valid_until,
                basis="appointment",
                source_id=str(a.id),
            )
            for a in appointments
        ),
        *(
            TrustedIssuerEntry(
                id=str(e.id),
                did=e.did,
                name=e.name,
                credential_types=e.credential_types,
                population=e.population,
                valid_from=e.valid_from,
                valid_until=e.valid_until,
                basis="externalRecognition",
            )
            for e in external
        ),
        *(
            TrustedIssuerEntry(
                id=f"til-{r.id}-{i}",
                did=issuer["did"],
                name=f"{issuer['name']} ({r.name})",
                credential_types=[MEMBERSHIP],
                population=issuer["population"],
                valid_from=r.activated_at,
                valid_until=r.valid_until,
                basis="recognisedDataSpace",
                source_id=str(r.id),
                data_space=r.data_space_id,
            )
            for r in recognised
            for i, issuer in enumerate(r.issuers)
        ),
    ]


def _blocked_to_api(b: db.BlockedDid) -> BlockedDid:
    return BlockedDid(id=str(b.id), did=b.did, data_space=b.data_space, reason=b.reason, added_at=b.added_at)


async def _current_block_list(session: AsyncSession) -> list[BlockedDid]:
    blocked = await session.scalars(select(db.BlockedDid).order_by(db.BlockedDid.added_at, db.BlockedDid.id))
    return [_blocked_to_api(b) for b in blocked]


def _key(entry: TrustedIssuerEntry) -> tuple:
    return entry.did, tuple(sorted(entry.credential_types)), entry.population


def _changes(
    issuers: list[TrustedIssuerEntry], block_list: list[BlockedDid], published_issuers: list[TrustedIssuerEntry], published_blocked: list[BlockedDid]
) -> list[str]:
    published, current = ({_key(e): e for e in entries} for entries in (published_issuers, issuers))
    listed, blocked = ([b.did for b in entries] for entries in (published_blocked, block_list))
    return [
        *(f"Add {e.name} for {', '.join(e.credential_types)}" for k, e in current.items() if k not in published),
        *(f"Remove {e.name} for {', '.join(e.credential_types)}" for k, e in published.items() if k not in current),
        *(
            f"Change the validity of {e.name} to {iso(e.valid_until)[:10]}"
            for k, e in current.items()
            if k in published and iso(e.valid_until) != iso(published[k].valid_until)
        ),
        *(f"Block {did}" for did in blocked if did not in listed),
        *(f"Unblock {did}" for did in listed if did not in blocked),
    ]


async def draft(session: AsyncSession) -> TrustedIssuerDraft:
    latest = await _latest(session)
    issuers, block_list = await _current_issuers(session, latest), await _current_block_list(session)
    published_issuers = [TrustedIssuerEntry.model_validate(e) for e in latest.issuers] if latest else []
    published_blocked = [BlockedDid.model_validate(b) for b in latest.block_list] if latest else []
    return TrustedIssuerDraft(
        based_on_version=latest.version if latest else 0,
        issuers=issuers,
        block_list=block_list,
        changes=_changes(issuers, block_list, published_issuers, published_blocked),
    )


# ── Changes ───────────────────────────────────────────────────────


async def add_external(session: AsyncSession, caller: Session, body: NewExternalIssuer) -> TrustedIssuerDraft:
    if not dids.method(body.did) or not body.name.strip() or not body.population.strip():
        raise invalid("DID, name and population are required.")
    if not body.credential_types:
        raise invalid("Name at least one credential type.")
    if any(t in FRAMEWORK_CREDENTIALS for t in body.credential_types):
        raise invalid("External issuers are recognised for attribute credentials only (9.2, 10.1).", code="coreCredential")
    if body.valid_until <= now():
        raise invalid("The recognition must end in the future.")
    audit.record(session, caller, "externalIssuer.recognised", body.did, ", ".join(body.credential_types))
    session.add(
        db.ExternalIssuer(
            did=body.did,
            name=body.name,
            credential_types=body.credential_types,
            population=body.population,
            valid_from=now(),
            valid_until=body.valid_until,
            added_by_user_id=caller.user.id,
        )
    )
    await session.commit()
    return await draft(session)


async def remove_external(session: AsyncSession, caller: Session, entry_id: str) -> TrustedIssuerDraft:
    pid = parse_id(entry_id)
    entry = pid and await session.get(db.ExternalIssuer, pid)
    if entry:
        audit.record(session, caller, "externalIssuer.removed", entry.did, ", ".join(entry.credential_types))
        await session.delete(entry)
        await session.commit()
    return await draft(session)


async def block(session: AsyncSession, caller: Session, body: NewBlockedDid) -> BlockedDid:
    if not dids.method(body.did):
        raise invalid("Enter a DID.")
    if not body.reason.strip():
        raise invalid("State the reason.", code="reasonRequired")
    own = select(db.Participant.id).where(db.Participant.did == body.did, db.Participant.status.not_in(LEFT))
    if await session.scalar(own.limit(1)):
        raise invalid("This DID belongs to a participant of this data space: act on its MembershipCredential instead (3.7).", code="ownParticipant")
    if await session.scalar(select(db.BlockedDid.id).where(db.BlockedDid.did == body.did)):
        raise conflict("duplicate", "The DID is already on the block list.")
    entry = db.BlockedDid(did=body.did, data_space=body.data_space, reason=body.reason, added_at=now(), added_by_user_id=caller.user.id)
    session.add(entry)
    audit.record(session, caller, "did.blocked", body.did, body.reason)
    await session.commit()
    return _blocked_to_api(entry)


async def unblock(session: AsyncSession, caller: Session, entry_id: str) -> None:
    pid = parse_id(entry_id)
    entry = pid and await session.get(db.BlockedDid, pid)
    if entry:
        audit.record(session, caller, "did.unblocked", entry.did)
        await session.delete(entry)
        await session.commit()


# ── Publication ───────────────────────────────────────────────────


def list_credential(entries: TrustedIssuerDraft, version: int, published_at: datetime) -> dict:
    url = public_url("/trusted-issuers/credential")
    p = profile()
    return {
        "@context": CORE_CONTEXTS,
        "id": f"{url}?version={version}",
        "type": ["VerifiableCredential", LIST_TYPE],
        "issuer": governing_authority().did,
        "validFrom": iso(published_at),
        "credentialSubject": {
            "id": url,
            "type": "TrustedIssuerList",
            "dataSpace": p.data_space.id,
            "profileVersion": p.profile_version,
            "version": version,
            "issuers": [
                {
                    "did": e.did,
                    "name": e.name,
                    "credentialTypes": e.credential_types,
                    "population": e.population,
                    "validFrom": iso(e.valid_from),
                    "validUntil": iso(e.valid_until),
                    **({"dataSpace": e.data_space} if e.data_space else {}),
                }
                for e in entries.issuers
            ],
            # Without the reasons, which concern the blocked organisations and which no verifier needs.
            "blockList": [b.did for b in entries.block_list],
        },
    }


async def publish(session: AsyncSession, caller: Session) -> TrustedIssuerList:
    # Two publications at once would otherwise both take the next version number.
    await session.execute(text("LOCK TABLE ptf_trusted_issuer_list IN SHARE ROW EXCLUSIVE MODE"))
    current = await draft(session)
    if not current.changes:
        raise conflict("noChanges", "The draft does not differ from the published list.")
    version, published_at = current.based_on_version + 1, now()
    signed = await asyncio.to_thread(vc_jwt.sign, list_credential(current, version, published_at), governing_authority().signer, published_at)
    session.add(
        db.TrustedIssuerListVersion(
            version=version,
            published_at=published_at,
            signed_by=governing_authority_name(),
            issuers=[e.model_dump(mode="json", by_alias=True) for e in current.issuers],
            block_list=[b.model_dump(mode="json", by_alias=True) for b in current.block_list],
            published_by_user_id=caller.user.id,
            jwt=signed.jwt,
        )
    )
    await session.commit()
    return await published_trusted_issuer_list(session)


async def published_credential(session: AsyncSession) -> str:
    latest = await _latest(session)
    if not latest or not latest.jwt:
        raise not_found("The governing authority has not published the trusted issuer list yet (9.3).", code="notPublished")
    return latest.jwt
