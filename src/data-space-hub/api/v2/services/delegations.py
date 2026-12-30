"""Delegation (delegation module, P23): the delegator's signed request, the issuer's decision and the revocation."""
from typing import Optional

from api.v2 import db
from api.v2 import did as dids
from api.v2.clock import now
from api.v2.errors import conflict, forbidden, invalid, not_found
from api.v2.ids import parse_id
from api.v2.paging import Paging, fetch_page
from api.v2.profile import profile
from api.v2.schemas import Delegation, DelegationTerms, NamedOfferings, NewDelegation, Page, RequestDecision, Session
from api.v2.services import delivery, issuing, lifecycle
from api.v2.wallets import Wallets
from pydantic import ValidationError
from sqlalchemy import and_, case, false, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

CREDENTIAL = "DelegationCredential"


def assert_enabled() -> None:
    if not profile().delegation.enabled:
        raise conflict("notEnabled", "The profile does not enable delegation (P23).")


def _status(d: db.Delegation) -> str:
    return "expired" if d.status == "active" and d.valid_until <= now() else d.status


def to_api(d: db.Delegation) -> Delegation:
    return Delegation(
        id=str(d.id),
        delegator_id=str(d.delegator_id),
        delegator_name=d.delegator.legal_name,
        delegator_did=d.delegator_did,
        delegate_id=str(d.delegate_id),
        delegate_name=d.delegate.legal_name,
        delegate_did=d.delegate_did,
        on_behalf_of=d.on_behalf_of,
        scope=d.scope,
        valid_until=d.valid_until,
        requested_at=d.requested_at,
        status=_status(d),
        credential_id=str(d.credential_id) if d.credential_id else None,
        reason=d.reason,
    )


async def list_delegations(
    session: AsyncSession, caller: Session, page: Paging, participant_id: Optional[str], side: Optional[str], status: Optional[str]
) -> Page[Delegation]:
    if not profile().delegation.enabled:
        return Page[Delegation](items=[], total=0)
    sides = {"delegator": db.Delegation.delegator_id, "delegate": db.Delegation.delegate_id}
    statement = select(db.Delegation)
    if not caller.has_role("issuer", "governingAuthority"):
        own = parse_id(caller.participant_id or "") if caller.has_role("participant") else None
        statement = statement.where(or_(*(column == own for column in sides.values())) if own else false())
    if participant_id:
        columns = [sides[side]] if side else sides.values()
        statement = statement.where(or_(*(column == parse_id(participant_id) for column in columns)))
    if status:
        expired = and_(db.Delegation.status == "active", db.Delegation.valid_until <= now())
        statement = statement.where(case((expired, "expired"), else_=db.Delegation.status) == status)
    rows, total = await fetch_page(session, statement.order_by(db.Delegation.requested_at.desc(), db.Delegation.id), page)
    return Page[Delegation](items=[to_api(d) for d in rows], total=total)


async def _load(session: AsyncSession, delegation_id: str) -> db.Delegation:
    pid = parse_id(delegation_id)
    found = pid and await session.get(db.Delegation, pid)
    if not found:
        raise not_found("Delegation not found.")
    await lifecycle.lock_participants(session, found.delegator_id, found.delegate_id)
    return (await session.scalars(select(db.Delegation).where(db.Delegation.id == pid).with_for_update().execution_options(populate_existing=True))).one()


async def _verify_signature(delegator_did: str, body: NewDelegation, resolver: dids.DidResolver) -> None:
    try:
        jws = dids.Jws.parse(body.signature)
        if jws.payload.get("iss") != delegator_did:
            raise dids.InvalidJws(f"The signed request must name {delegator_did} in iss.")
        if DelegationTerms.model_validate(jws.payload).model_dump() != body.model_dump(exclude={"signature"}):
            raise dids.InvalidJws("The signed request differs from the submitted one.")
        dids.verify_signed_by(jws, delegator_did, await resolver.resolve(delegator_did))
    except ValidationError:
        raise invalid("The signed request does not state the delegate, the scope and the end date.", code="signature")
    except (dids.InvalidJws, dids.DidError) as e:
        raise invalid(str(e), code="signature")


async def request(session: AsyncSession, caller: Session, body: NewDelegation, resolver: dids.DidResolver) -> Delegation:
    assert_enabled()
    delegator = await lifecycle.load_participant(session, caller.participant_id or "")
    if delegator.status != "active":
        raise conflict("status", "Only an active participant can delegate.")
    delegate = await lifecycle.active_participant_by_did(session, body.delegate_did)
    if not delegate:
        raise invalid("The delegate must be an active participant (delegation module).", code="delegate")
    if delegate.id == delegator.id:
        raise invalid("A participant cannot delegate to itself.", code="delegate")
    if "read" not in body.scope.actions:
        raise invalid("A delegation always includes read.", code="scope")
    if isinstance(body.scope.data, NamedOfferings) and not body.scope.data.offerings:
        raise invalid("Name the offerings, or delegate all offerings of the providers.", code="scope")
    if body.scope.providers != "any" and (not body.scope.providers or not all(dids.method(p) for p in body.scope.providers)):
        raise invalid("Name the providers by their DIDs, or delegate for any provider.", code="scope")
    months = profile().timing.delegation_validity.value
    if body.valid_until <= now() or body.valid_until > issuing.add_months(now(), months):
        raise invalid(f"A delegation lasts at most {months} months.", code="validity")
    await _verify_signature(delegator.did, body, resolver)
    delegation = db.Delegation(
        delegator_id=delegator.id,
        delegate_id=delegate.id,
        delegator_did=delegator.did,
        delegate_did=delegate.did,
        on_behalf_of=body.on_behalf_of,
        scope=body.scope.model_dump(mode="json", by_alias=True),
        valid_until=body.valid_until,
        requested_at=now(),
        signature=body.signature,
        status="requested",
        delegator=delegator,
        delegate=delegate,
    )
    session.add(delegation)
    await session.commit()
    return to_api(delegation)


async def revoke(session: AsyncSession, caller: Session, delegation_id: str) -> Delegation:
    assert_enabled()
    delegation = await _load(session, delegation_id)
    if str(delegation.delegator_id) != caller.participant_id:
        raise forbidden("Only the delegator can revoke a delegation.")
    if _status(delegation) not in ("requested", "active"):
        raise conflict("status", "The delegation is no longer in effect.")
    await lifecycle.publish(session, await lifecycle.end_delegation(session, delegation, "Revoked by the delegator."))
    await session.commit()
    return to_api(delegation)


def _claims(d: db.Delegation) -> dict:
    behalf = {"onBehalfOf": d.on_behalf_of} if d.on_behalf_of else {}
    return {"id": d.delegate_did, "delegator": d.delegator_did, **behalf, **{key: d.scope[key] for key in ("providers", "data", "actions")}}


async def decide(session: AsyncSession, caller: Session, delegation_id: str, body: RequestDecision, wallets: Wallets) -> Delegation:
    assert_enabled()
    delegation = await _load(session, delegation_id)
    if delegation.status != "requested":
        raise conflict("status", "This request has already been decided.")
    await issuing.assert_covered(session, caller, delegation.delegate.member_of_id)
    delegation.decided_by_user_id = caller.user.id
    if body.outcome == "rejected":
        if not (body.reason or "").strip():
            raise invalid("State why the delegation was not issued.", code="reasonRequired")
        delegation.status = "rejected"
        delegation.reason = body.reason
        await session.commit()
        return to_api(delegation)
    if delegation.valid_until <= now():
        raise conflict("validity", "The requested period has already ended.")
    for participant_id in (delegation.delegator_id, delegation.delegate_id):
        if not await lifecycle.has_valid_membership(session, participant_id):
            raise conflict("membership", "Both the delegator and the delegate must hold a valid MembershipCredential.")
    with issuing.refused_out_of_scope(CREDENTIAL):
        credential = await issuing.issue(session, CREDENTIAL, delegation.delegate, _claims(delegation), valid_until=delegation.valid_until)
    delegation.status = "active"
    delegation.credential_id = credential.id
    await session.commit()
    await delivery.deliver(session, credential.id, wallets)
    return to_api(delegation)
