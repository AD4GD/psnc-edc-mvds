"""The access request service (access authorization module, P28): requests, decisions, authorizations and passing on.

The hub does not know yet which offerings are available on request, so it cannot refuse a request for
another one. Such an authorization has no effect, as the provider's connector checks it only for
offerings whose contract policy asks for it.
"""
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from api.v2 import db
from api.v2.clock import now
from api.v2.errors import conflict, forbidden, invalid, not_found
from api.v2.ids import parse_id
from api.v2.paging import Paging, contains, fetch_page
from api.v2.profile import profile
from api.v2.schemas import (
    AccessAuthorization,
    AccessDecision,
    AccessRejection,
    AccessRequest,
    AllOfferings,
    NamedOfferings,
    NewAccessGrant,
    NewAccessRequest,
    OfferingScope,
    Page,
    Participant,
    ParticipantReference,
    Session,
)
from api.v2.services import delivery, issuing, lifecycle, notices, participants
from api.v2.services.providers import Mailer
from api.v2.wallets import Wallets
from pydantic import TypeAdapter
from sqlalchemy import and_, case, false, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

CREDENTIAL = "AccessAuthorizationCredential"

_scope = TypeAdapter(OfferingScope).validate_python


def assert_enabled() -> None:
    if not profile().access_authorization.enabled:
        raise conflict("notEnabled", "The profile does not enable access authorization (P28).")


def mechanism_of(provider: db.Participant) -> Optional[str]:
    permitted = profile().access_authorization.mechanisms
    if provider.access_mechanism in permitted:
        return provider.access_mechanism
    return permitted[0] if len(permitted) == 1 else None


# ── Who sees and who decides ──────────────────────────────────────


def _own_id(caller: Session):
    return parse_id(caller.participant_id or "") if caller.has_role("participant") else None


def _community_id(caller: Session):
    return parse_id(caller.community_id or "") if caller.has_role("community") else None


def _on_provider_side(caller: Session, provider: db.Participant) -> bool:
    community = _community_id(caller)
    return provider.id == _own_id(caller) or (community is not None and provider.member_of_id == community)


def _provider_side(caller: Session, table):
    """The same rule as a condition on a query."""
    own, community = _own_id(caller), _community_id(caller)
    sides = [table.provider_id == own] if own else []
    if community:
        sides.append(table.provider.has(db.Participant.member_of_id == community))
    return or_(*sides) if sides else false()


def _assert_decider(caller: Session, provider: db.Participant) -> None:
    """The provider decides or, for a member registered through a community, the community's platform on its instruction (3.4)."""
    if provider.member_of_id:
        if _community_id(caller) != provider.member_of_id:
            raise forbidden("The member decides in its community's platform (3.4).")
    elif _own_id(caller) != provider.id:
        raise forbidden("Only the provider decides on access to its offerings (access authorization module).")


def _narrowed(
    statement,
    table,
    *,
    participant_id: Optional[str] = None,
    side: Optional[str] = None,
    provider_id: Optional[str] = None,
    community_id: Optional[str] = None,
    q: Optional[str] = None,
):
    if participant_id:
        sides = {"provider": table.provider_id, "consumer": table.consumer_id}
        if table is db.AccessAuthorization:
            sides["passer"] = table.passed_on_by_id
        columns = [sides[side]] if side in sides else [] if side else sides.values()
        statement = statement.where(or_(false(), *(column == parse_id(participant_id) for column in columns)))
    if provider_id:
        statement = statement.where(table.provider_id == parse_id(provider_id))
    if community_id:
        statement = statement.where(table.provider.has(db.Participant.member_of_id == parse_id(community_id)))
    if q:
        named = or_(contains(db.Participant.legal_name, q), contains(db.Participant.did, q))
        statement = statement.where(or_(table.consumer.has(named), table.provider.has(named)))
    return statement


# ── Requests ──────────────────────────────────────────────────────


def _in_preparation(authorization: Optional[db.AccessAuthorization]) -> bool:
    return authorization is not None and _status(authorization) == "pendingEffect"


def _request_to_api(caller: Session, r: db.AccessRequest) -> AccessRequest:
    """The consumer learns of an approval only once it has taken effect, and sees a pending request until then."""
    undisclosed = _in_preparation(r.authorization) and not _on_provider_side(caller, r.provider)
    return AccessRequest(
        id=str(r.id),
        consumer_id=str(r.consumer_id),
        consumer_name=r.consumer.legal_name,
        consumer_did=r.consumer.did or "",
        provider_id=str(r.provider_id),
        provider_name=r.provider.legal_name,
        provider_did=r.provider.did or "",
        data=r.data,
        purpose=r.purpose,
        valid_until=r.valid_until,
        requested_at=r.requested_at,
        decided_in=r.decided_in,
        status="pending" if undisclosed else r.status,
        decided_at=None if undisclosed else r.decided_at,
        reason=r.reason,
        authorization_id=str(r.authorization.id) if r.authorization and not undisclosed else None,
    )


def _undisclosed():
    return db.AccessRequest.authorization.has(and_(db.AccessAuthorization.status == "pendingEffect", db.AccessAuthorization.valid_until > now()))


async def list_requests(session: AsyncSession, caller: Session, page: Paging, status: Optional[str], **query) -> Page[AccessRequest]:
    if not profile().access_authorization.enabled:
        return Page[AccessRequest](items=[], total=0)
    provider_side, own = _provider_side(caller, db.AccessRequest), _own_id(caller)
    statement = select(db.AccessRequest).where(or_(provider_side, db.AccessRequest.consumer_id == own if own else false()))
    statement = _narrowed(statement, db.AccessRequest, **query)
    shown = case((and_(_undisclosed(), ~provider_side), "pending"), else_=db.AccessRequest.status)
    if status:
        statement = statement.where(shown == status)
    order = case((shown == "pending", 0), else_=1), db.AccessRequest.requested_at.desc(), db.AccessRequest.id
    rows, total = await fetch_page(session, statement.order_by(*order), page)
    return Page[AccessRequest](items=[_request_to_api(caller, r) for r in rows], total=total)


async def _load_request(session: AsyncSession, request_id: str, *, for_update: bool = False) -> db.AccessRequest:
    pid = parse_id(request_id)
    statement = select(db.AccessRequest).where(db.AccessRequest.id == pid).execution_options(populate_existing=True)
    found = pid and (await session.scalars(statement.with_for_update() if for_update else statement)).first()
    if not found:
        raise not_found("Access request not found.")
    return found


async def request(session: AsyncSession, caller: Session, body: NewAccessRequest, mailer: Mailer) -> AccessRequest:
    assert_enabled()
    # The lock keeps two requests at once from both finding no pending one.
    consumer = await lifecycle.load_participant(session, caller.participant_id or "", for_update=True)
    if consumer.status != "active":
        raise conflict("status", "Only an active participant can request access.")
    provider = await lifecycle.active_participant_by_did(session, body.provider_did)
    if not provider:
        raise invalid("The provider must be an active participant (access authorization module).", code="provider")
    if provider.id == consumer.id:
        raise invalid("A provider needs no authorization for its own offerings.", code="provider")
    if isinstance(body.data, NamedOfferings) and not body.data.offerings:
        raise invalid("Name the offerings, or request all offerings available on request.", code="scope")
    if not body.purpose.strip():
        raise invalid("State the intended purpose (access authorization module).", code="purpose")
    months = profile().timing.authorization_validity.value
    if body.valid_until <= now() or body.valid_until > issuing.add_months(now(), months):
        raise invalid(f"An access authorization lasts at most {months} months (access authorization module).", code="validity")
    undecided = select(db.AccessRequest.id).where(
        db.AccessRequest.consumer_id == consumer.id,
        db.AccessRequest.provider_id == provider.id,
        or_(db.AccessRequest.status == "pending", _undisclosed()),
    )
    if await session.scalar(undecided.limit(1)):
        raise conflict("pending", "A request to this provider is already waiting for its decision.")
    created = db.AccessRequest(
        id=uuid4(),
        consumer_id=consumer.id,
        provider_id=provider.id,
        data=body.data.model_dump(mode="json", by_alias=True),
        purpose=body.purpose.strip(),
        valid_until=body.valid_until,
        requested_at=now(),
        requested_by_user_id=caller.user.id,
        decided_in="communityPlatform" if provider.member_of_id else "portal",
        status="pending",
    )
    session.add(created)
    await session.commit()
    received = await _load_request(session, str(created.id))
    await notices.access_requested(mailer, received)
    return _request_to_api(caller, received)


def _within(inner: OfferingScope, outer: OfferingScope) -> bool:
    """`inner` names at least one offering and none that `outer` does not cover."""
    if isinstance(inner, AllOfferings):
        return isinstance(outer, AllOfferings)
    return bool(inner.offerings) and (isinstance(outer, AllOfferings) or set(inner.offerings) <= set(outer.offerings))


def _ends_too_late(until: datetime, latest: datetime) -> bool:
    """Periods end on a calendar day in UTC: the portal's date input sends noon, whatever the time of the latest end."""
    return until <= now() or until.astimezone(timezone.utc).date() > latest.astimezone(timezone.utc).date()


async def decide(
    session: AsyncSession, caller: Session, request_id: str, body: AccessDecision, wallets: Wallets, mailer: Mailer
) -> AccessRequest:
    assert_enabled()
    asked = await _load_request(session, request_id, for_update=True)
    _assert_decider(caller, asked.provider)
    if asked.status != "pending":
        raise conflict("decided", "This request has already been decided.")
    asked.decided_at = now()
    asked.decided_by_user_id = caller.user.id
    if isinstance(body, AccessRejection):
        asked.status = "rejected"
        asked.reason = (body.reason or "").strip() or None
        await session.commit()
        rejected = await _load_request(session, request_id)
        await notices.access_refused(mailer, rejected)
        return _request_to_api(caller, rejected)
    if not _within(body.data, _scope(asked.data)):
        raise invalid("An approval covers the requested offerings or fewer (access authorization module).", code="scope")
    if _ends_too_late(body.valid_until, asked.valid_until):
        raise invalid("An approval lasts at most until the end of the requested period (access authorization module).", code="validity")
    if body.may_pass_on and not profile().access_authorization.passing_on:
        raise invalid("The profile does not permit passing authorizations on (P28).", code="passingOn")
    mechanism = mechanism_of(asked.provider)
    if not mechanism:
        raise conflict("mechanism", "State first the mechanism through which the provider's decisions take effect (access authorization module).")
    asked.status = "approved"
    granted = await _grant(
        session,
        caller,
        db.AccessAuthorization(
            mechanism=mechanism,
            request_id=asked.id,
            consumer_id=asked.consumer_id,
            provider_id=asked.provider_id,
            data=body.data.model_dump(mode="json", by_alias=True),
            purpose=(body.purpose or "").strip() or None,
            may_pass_on=body.may_pass_on,
            valid_until=min(body.valid_until, asked.valid_until),
        ),
        wallets,
    )
    if granted.status == "active":
        await notices.access_granted(mailer, granted)
    return _request_to_api(caller, await _load_request(session, request_id))


# ── Authorizations ────────────────────────────────────────────────


def _status(a: db.AccessAuthorization) -> str:
    return "expired" if a.status in lifecycle.IN_EFFECT and a.valid_until <= now() else a.status


def _authorization_to_api(a: db.AccessAuthorization) -> AccessAuthorization:
    status, passer = _status(a), a.passed_on_by
    return AccessAuthorization(
        id=str(a.id),
        mechanism=a.mechanism,
        request_id=str(a.request_id) if a.request_id else None,
        consumer_id=str(a.consumer_id),
        consumer_name=a.consumer.legal_name,
        consumer_did=a.consumer_did,
        provider_id=str(a.provider_id),
        provider_name=a.provider.legal_name,
        provider_did=a.provider_did,
        data=a.data,
        purpose=a.purpose,
        may_pass_on=a.may_pass_on,
        passed_on_by=ParticipantReference(participant_id=str(passer.id), name=passer.legal_name, did=a.passed_on_by_did) if passer else None,
        passed_on_from=str(a.passed_on_from_id) if a.passed_on_from_id else None,
        granted_at=a.granted_at,
        valid_from=a.valid_from,
        valid_until=a.valid_until,
        status=status,
        ended_at=a.valid_until if status == "expired" else a.ended_at,
        reason=a.reason,
    )


def _claims(a: db.AccessAuthorization) -> dict:
    claims = {"id": a.consumer_did, "provider": a.provider_did, "data": a.data}
    if a.purpose:
        claims["purpose"] = a.purpose
    if a.may_pass_on:
        claims["mayPassOn"] = True
    if a.passed_on_from_id:
        claims |= {"passedOnBy": a.passed_on_by_did, "passedOnFrom": f"urn:uuid:{a.passed_on_from_id}"}
    return claims


async def _grant(session: AsyncSession, caller: Session, a: db.AccessAuthorization, wallets: Wallets) -> db.AccessAuthorization:
    """Under the credential mechanism the issuer issues at once; under the others the provider's side reports the effect."""
    provider, consumer = await lifecycle.lock_participants(session, a.provider_id, a.consumer_id)
    for party in (provider, consumer):
        if not await lifecycle.has_valid_membership(session, party.id):
            raise conflict("membership", "The provider and the holder must both hold a valid MembershipCredential (access authorization module).")
    a.provider_did, a.consumer_did = provider.did, consumer.did
    a.granted_at, a.granted_by_user_id = now(), caller.user.id
    a.id, a.status = uuid4(), "pendingEffect"
    issued = None
    if a.mechanism == "credential":
        with issuing.refused_out_of_scope(CREDENTIAL):
            issued = await issuing.issue(session, CREDENTIAL, consumer, _claims(a), valid_until=a.valid_until)
        a.id, a.status, a.valid_from = issued.id, "active", issued.valid_from
    session.add(a)
    await session.commit()
    if issued:
        await delivery.deliver(session, issued.id, wallets)
    saved = select(db.AccessAuthorization).where(db.AccessAuthorization.id == a.id).execution_options(populate_existing=True)
    return (await session.scalars(saved)).one()


async def list_authorizations(
    session: AsyncSession, caller: Session, page: Paging, statuses: Optional[list[str]], **query
) -> Page[AccessAuthorization]:
    if not profile().access_authorization.enabled:
        return Page[AccessAuthorization](items=[], total=0)
    table, own = db.AccessAuthorization, _own_id(caller)
    in_effect = table.status.in_(lifecycle.IN_EFFECT)
    status = case((and_(in_effect, table.valid_until <= now()), "expired"), else_=table.status)
    visible = [_provider_side(caller, table)]
    if caller.has_role("issuer"):
        visible.append(table.mechanism == "credential")
    if own:
        visible += [table.passed_on_by_id == own, and_(table.consumer_id == own, status != literal("pendingEffect"))]
    statement = _narrowed(select(table).where(or_(*visible)), table, **query)
    if statuses:
        statement = statement.where(status.in_(statuses))
    order = case({"pendingEffect": 0, "active": 1}, value=status, else_=2), table.granted_at.desc(), table.id
    rows, total = await fetch_page(session, statement.order_by(*order), page)
    return Page[AccessAuthorization](items=[_authorization_to_api(a) for a in rows], total=total)


async def _load_authorization(session: AsyncSession, authorization_id: str) -> db.AccessAuthorization:
    assert_enabled()
    pid = parse_id(authorization_id)
    found = pid and await session.get(db.AccessAuthorization, pid)
    if not found:
        raise not_found("Access authorization not found.")
    await lifecycle.lock_participants(session, found.provider_id, found.consumer_id)
    locked = select(db.AccessAuthorization).where(db.AccessAuthorization.id == pid).with_for_update().execution_options(populate_existing=True)
    return (await session.scalars(locked)).one()


async def confirm(session: AsyncSession, caller: Session, authorization_id: str, mailer: Mailer) -> AccessAuthorization:
    authorization = await _load_authorization(session, authorization_id)
    _assert_decider(caller, authorization.provider)
    if _status(authorization) != "pendingEffect":
        raise conflict("status", "Only an authorization that is about to take effect can be confirmed.")
    authorization.status = "active"
    authorization.valid_from = now()
    await session.commit()
    await notices.access_granted(mailer, authorization)
    return _authorization_to_api(authorization)


async def withdraw(session: AsyncSession, caller: Session, authorization_id: str, reason: Optional[str]) -> AccessAuthorization:
    authorization = await _load_authorization(session, authorization_id)
    own = _own_id(caller)
    passer = own is not None and authorization.passed_on_by_id == own
    if not passer:
        _assert_decider(caller, authorization.provider)
    if _status(authorization) not in lifecycle.IN_EFFECT:
        raise conflict("status", "The authorization is no longer in effect.")
    stated = (reason or "").strip() or ("Withdrawn by the participant that passed it on." if passer else "Withdrawn by the provider.")
    await lifecycle.publish(session, await lifecycle.end_authorization(session, authorization, "withdrawn", stated))
    await session.commit()
    return _authorization_to_api(authorization)


async def pass_on(
    session: AsyncSession, caller: Session, authorization_id: str, body: NewAccessGrant, wallets: Wallets, mailer: Mailer
) -> AccessAuthorization:
    original = await _load_authorization(session, authorization_id)
    if original.consumer_id != _own_id(caller):
        raise forbidden("Only the holder can pass an authorization on (access authorization module).")
    if _status(original) != "active":
        raise conflict("status", "Only an authorization in force can be passed on (access authorization module).")
    if not profile().access_authorization.passing_on or not original.may_pass_on:
        raise conflict("passingOn", "This authorization cannot be passed on (access authorization module).")
    recipient = await lifecycle.active_participant_by_did(session, body.recipient_did)
    if not recipient:
        raise invalid("The admitted participant must be an active participant (access authorization module).", code="recipient")
    if recipient.id in (original.provider_id, original.consumer_id):
        raise invalid("The provider and the holder need no grant.", code="recipient")
    if not _within(body.data, _scope(original.data)):
        raise invalid("A grant covers the offerings of the original or fewer (access authorization module).", code="scope")
    if _ends_too_late(body.valid_until, original.valid_until):
        raise invalid("A grant ends no later than the original authorization (access authorization module).", code="validity")
    purpose = (body.purpose or "").strip() or None
    if original.purpose and purpose and purpose != original.purpose:
        raise invalid("The purpose of the original authorization applies (access authorization module).", code="purpose")
    granted = select(db.AccessAuthorization.id).where(
        db.AccessAuthorization.passed_on_from_id == original.id,
        db.AccessAuthorization.consumer_id == recipient.id,
        db.AccessAuthorization.status.in_(lifecycle.IN_EFFECT),
        db.AccessAuthorization.valid_until > now(),
    )
    if await session.scalar(granted.limit(1)):
        raise conflict("granted", "You have already passed this authorization on to this participant.")
    grant = await _grant(
        session,
        caller,
        db.AccessAuthorization(
            mechanism=original.mechanism,
            consumer_id=recipient.id,
            provider_id=original.provider_id,
            data=body.data.model_dump(mode="json", by_alias=True),
            purpose=original.purpose or purpose,
            may_pass_on=False,
            passed_on_by_id=original.consumer_id,
            passed_on_by_did=original.consumer_did,
            passed_on_from_id=original.id,
            valid_until=min(body.valid_until, original.valid_until),
        ),
        wallets,
    )
    await notices.access_passed_on(mailer, grant)
    return _authorization_to_api(grant)


async def set_mechanism(session: AsyncSession, caller: Session, participant_id: str, mechanism: str) -> Participant:
    assert_enabled()
    provider = await lifecycle.load_participant(session, participant_id, for_update=True)
    _assert_decider(caller, provider)
    if mechanism not in profile().access_authorization.mechanisms:
        raise invalid("The profile does not permit this mechanism (P28).", code="mechanism")
    in_effect = select(db.AccessAuthorization.id).where(
        db.AccessAuthorization.provider_id == provider.id,
        db.AccessAuthorization.status.in_(lifecycle.IN_EFFECT),
        db.AccessAuthorization.valid_until > now(),
    )
    if mechanism != mechanism_of(provider) and await session.scalar(in_effect.limit(1)):
        raise conflict("inUse", "The mechanism cannot change while authorizations are in force or about to take effect.")
    provider.access_mechanism = mechanism
    return await participants.saved(session, provider)
