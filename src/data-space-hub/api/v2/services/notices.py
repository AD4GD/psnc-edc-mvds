"""What the hub tells the organisations a decision concerns, by email to their contacts.

A notice follows the committed decision. A failure is logged and does not undo it: the portal shows the same.
"""
import asyncio

from api.core.logging_config import setup_logging
from api.v2 import db
from api.v2.profile import profile
from api.v2.services import emails
from api.v2.services.providers import Mailer

logger = setup_logging()


def _day(moment) -> str:
    return f"{moment:%d %B %Y}".lstrip("0")


async def _send(mailer: Mailer, contacts: list[dict], subject: str, *paragraphs: str) -> bool:
    """Whether every contact was reached."""
    reached = True
    for contact in {c["email"]: c for c in contacts}.values():
        try:
            await asyncio.to_thread(mailer.send, contact["email"], *emails.notice(contact["name"], subject, *paragraphs))
        except Exception as e:
            logger.error(f"Notice \"{subject}\" not sent: {e}")
            reached = False
    return reached


def _reason(reason: str | None) -> tuple[str, ...]:
    return (f"Stated reason: {reason}",) if (reason or "").strip() else ()


# ── Admission and registered data ─────────────────────────────────


async def admission_decided(mailer: Mailer, app: db.Application) -> None:
    decision = app.decision
    if decision.outcome == "rejected":
        outcome = f"The governing authority has rejected application {app.reference} of {app.legal_name}."
        following = ()
    else:
        outcome = f"The governing authority has approved application {app.reference} of {app.legal_name}."
        following = ("The next step is the set-up of the decentralised identifier and the connector in the portal.",) if app.source == "portal" else ()
    await _send(mailer, [app.contact], f"Decision on application {app.reference}", outcome, *_reason(decision.reason), *following)


async def change_decided(mailer: Mailer, change: db.ChangeRequest) -> None:
    participant = change.participant
    outcome = (
        "The issuer has verified the change of the registered data. A new MembershipCredential replaces the previous one."
        if change.status == "approved"
        else "The issuer has not accepted the change of the registered data. The registered data and the MembershipCredential stay as they were."
    )
    await _send(mailer, [participant.contact], f"Registered data of {participant.legal_name}", outcome, *_reason(change.reason))


# ── Measures (3.7) ────────────────────────────────────────────────


def _affected(participant: db.Participant) -> list[dict]:
    """A community acts for the members it registered, so it is told as well (3.4)."""
    community = participant.member_of
    return [participant.contact, *([community.contact] if community else [])]


async def measure_taken(mailer: Mailer, m: db.Measure) -> bool:
    name, timing = m.participant.legal_name, profile().timing
    if m.type == "warning":
        subject, paragraphs = f"Warning to {name}", (
            f"The governing authority has issued a warning to {name}.",
            f"Breach: {m.breach}",
            f"The breach has to be remedied by {_day(m.remedy_until)}. A statement can be submitted in the portal.",
        )
    elif m.type == "suspension":
        subject, paragraphs = f"Suspension of {name}", (
            f"The governing authority has suspended the participation of {name} with immediate effect.",
            f"Breach: {m.breach}",
            "The credentials of the participant are suspended, and the delegations and access authorizations granted by or to it have ended.",
            f"An appeal can be filed in the portal until {_day(m.appeal_due_by)}.",
        )
    else:
        subject, paragraphs = f"Proposed exclusion of {name}", (
            f"The governing authority proposes to exclude {name} from the data space.",
            f"Breach: {m.breach}",
            f"The participant is heard before the decision. Its statement can be submitted in the portal within {timing.remedy_period.value} days "
            "of this notice.",
        )
    return await _send(mailer, _affected(m.participant), subject, *paragraphs)


CLOSED = {
    "remedied": "The warning to {name} is closed, as the breach was remedied.",
    "escalated": "The warning to {name} is closed, as the breach was not remedied within the remedy period.",
    "lifted": "The suspension of {name} has been lifted. Its credentials are valid again. Delegations and access authorizations have to be granted anew.",
    "notExcluded": "The governing authority has decided not to exclude {name}.",
    "excluded": "The governing authority has excluded {name} from the data space. Its credentials are revoked.",
}


async def measure_closed(mailer: Mailer, m: db.Measure) -> None:
    name = m.participant.legal_name
    appeal = (f"An appeal can be filed in the portal until {_day(m.appeal_due_by)}.",) if m.state == "excluded" else ()
    await _send(mailer, _affected(m.participant), f"Decision concerning {name}", CLOSED[m.state].format(name=name), *_reason(m.outcome), *appeal)


async def appeal_decided(mailer: Mailer, m: db.Measure) -> None:
    name = m.participant.legal_name
    if m.appeal_outcome != "upheld":
        outcome = f"The appeal of {name} against the {m.type} has been dismissed."
    elif m.type == "exclusion":
        outcome = f"The appeal of {name} against the exclusion has been upheld. {name} is a participant again and receives a new MembershipCredential."
    else:
        outcome = f"The appeal of {name} against the suspension has been upheld."
    await _send(mailer, _affected(m.participant), f"Decision on the appeal of {name}", outcome, *_reason(m.appeal_reason))


# ── Access requests (access authorization module) ─────────────────


def _deciding(provider: db.Participant) -> list[dict]:
    """A member registered through a community decides in the community's platform (3.4)."""
    return [(provider.member_of or provider).contact]


async def access_requested(mailer: Mailer, r: db.AccessRequest) -> None:
    consumer, provider = r.consumer.legal_name, r.provider.legal_name
    await _send(
        mailer,
        _deciding(r.provider),
        f"Access request to {provider}",
        f"{consumer} requests access to offerings of {provider} until {_day(r.valid_until)}.",
        f"Intended purpose: {r.purpose}",
        "The request awaits a decision.",
    )


async def access_refused(mailer: Mailer, r: db.AccessRequest) -> None:
    provider = r.provider.legal_name
    await _send(mailer, [r.consumer.contact], f"Access request to {provider}", f"{provider} has rejected the access request.", *_reason(r.reason))


async def access_granted(mailer: Mailer, a: db.AccessAuthorization) -> None:
    """Sent once the authorization is in force, so that the holder can negotiate as soon as it learns of it."""
    provider, passer = a.provider.legal_name, a.passed_on_by
    granted = (
        f"{passer.legal_name} has passed on an access authorization for offerings of {provider} to {a.consumer.legal_name}."
        if passer
        else f"{provider} has approved the access request of {a.consumer.legal_name}."
    )
    subject = f"Access to offerings of {provider}"
    await _send(mailer, [a.consumer.contact], subject, granted, f"The authorization is in force until {_day(a.valid_until)}.")


async def access_passed_on(mailer: Mailer, a: db.AccessAuthorization) -> None:
    provider, holder, admitted = a.provider.legal_name, a.passed_on_by, a.consumer.legal_name
    subject = f"Access to offerings of {provider}"
    grant = f"{holder.legal_name} has passed on its access authorization for offerings of {provider} to {admitted}, until {_day(a.valid_until)}."
    waiting = a.status == "pendingEffect"
    await _send(mailer, _deciding(a.provider), subject, grant, *(("It takes effect once the provider has put it in place.",) if waiting else ()))
    await _send(mailer, [holder.contact], subject, grant, *(("It takes effect once the provider has put it in place.",) if waiting else ()))
    if not waiting:
        await access_granted(mailer, a)
