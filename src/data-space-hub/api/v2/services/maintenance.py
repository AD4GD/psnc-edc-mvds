"""What the hub does without a request: it completes withdrawals when their notice has passed (3.6), and it
repeats set-ups, issuances, deliveries, notices of measures and entries in the Federated Catalog that failed, for
example while Vault or a wallet was down."""
import asyncio
from datetime import timedelta

from api.core.logging_config import setup_logging
from api.core.settings import PtfSettings
from api.v2 import db
from api.v2.clock import now
from api.v2.services import catalogue as catalogues
from api.v2.services import delivery, measures, participants, setup
from api.v2.services.catalogue import Catalogue
from api.v2.services.delivery import SessionFactory
from api.v2.services.hosting import Hosting
from api.v2.services.providers import Mailer
from api.v2.wallets import Wallets
from sqlalchemy import or_, select

logger = setup_logging()

BATCH = 50


async def run_once(sessions: SessionFactory, wallets: Wallets, hosting: Hosting, mailer: Mailer, catalogue: Catalogue) -> None:
    async with sessions() as session:
        leaving = (
            await session.scalars(
                select(db.Participant.id).where(db.Participant.status == "withdrawing", db.Participant.withdrawal_effective_at <= now()).limit(BATCH)
            )
        ).all()
        registered = (
            await session.scalars(select(db.Application.id).where(db.Application.stage == "setup", db.Application.source == "community").limit(BATCH))
        ).all()
        waiting = (await session.scalars(select(db.Application.id).where(db.Application.stage == "issuance").limit(BATCH))).all()
        earlier = now() - timedelta(minutes=PtfSettings.retry_minutes)
        due = delivery.pending().where(or_(db.Credential.delivery_attempted_at.is_(None), db.Credential.delivery_attempted_at <= earlier))
        due = due.order_by(db.Credential.delivery_attempted_at.asc().nulls_first(), db.Credential.id).limit(BATCH)
        undelivered = [(c.id, c.holder_pid) for c in (await session.scalars(due)).unique()]
        unannounced = (
            await session.scalars(
                select(db.Measure.id).where(db.Measure.notified_at.is_(None), db.Measure.state.in_(measures.UNDER_WAY)).order_by(db.Measure.created_at).limit(BATCH)
            )
        ).all()
    for measure_id in unannounced:
        async with sessions() as session:
            await measures.notify(session, measure_id, mailer)
    for participant_id in leaving:
        async with sessions() as session:
            try:
                await participants.complete_withdrawal(session, participant_id)
            except Exception as e:
                logger.error(f"Withdrawal of participant {participant_id} not completed yet: {e}")
    for application_id in registered:
        async with sessions() as session:
            await setup.set_up_member(session, application_id, hosting, mailer, wallets)
    for application_id in waiting:
        async with sessions() as session:
            await setup.issue_and_deliver(session, application_id, wallets)
    for credential_id, holder_pid in undelivered:
        async with sessions() as session:
            if not await delivery.deliver(session, credential_id, wallets) and holder_pid:
                await delivery.forget_request(session, credential_id)
    await catalogues.synchronise(sessions, catalogue)


async def run_forever(sessions: SessionFactory, wallets: Wallets, hosting: Hosting, mailer: Mailer, catalogue: Catalogue) -> None:
    while True:
        await asyncio.sleep(PtfSettings.retry_minutes * 60)
        try:
            await run_once(sessions, wallets, hosting, mailer, catalogue)
        except Exception as e:
            logger.error(f"The hub's recurring work failed: {e}")
