"""Which connectors the Federated Catalog crawls (11.1, 12.1): those of the listed participants that hold a valid
MembershipCredential. The table ptf_catalogue_entry records what the catalogue was told."""
from typing import Protocol
from uuid import UUID

import httpx
from api.core.database import AsyncSessionLocal
from api.core.logging_config import setup_logging
from api.services.clients.federated_catalog_service import federated_catalog_service, pushes_targets
from api.v2 import db
from api.v2.clock import now
from api.v2.services.conformance import versioned
from api.v2.services.delivery import SessionFactory
from api.v2.services.issuing import MEMBERSHIP
from api.v2.services.lifecycle import LEFT
from fastapi import BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import and_, case, null, or_, select
from sqlalchemy.dialects.postgresql import insert

logger = setup_logging()


class CatalogueError(Exception):
    """The catalogue refused an entry."""


class CatalogueUnreachable(CatalogueError):
    pass


class Catalogue(Protocol):
    def follows_the_hub(self) -> bool:
        """False where the catalogue finds the participants itself, as with iSHARE."""

    async def register(self, did: str, dsp_endpoint: str) -> None:
        """Adds the entry of the DID or replaces it. Raises CatalogueError."""

    async def remove(self, did: str) -> None:
        """Also succeeds without an entry. Raises CatalogueError."""


class FederatedCatalogue:
    def follows_the_hub(self) -> bool:
        return pushes_targets()

    async def register(self, did: str, dsp_endpoint: str) -> None:
        await self._told(federated_catalog_service.put_target_node(did, versioned(dsp_endpoint)))

    async def remove(self, did: str) -> None:
        await self._told(federated_catalog_service.delete_target_node(did))

    async def _told(self, request) -> None:
        try:
            await request
        except httpx.RequestError as e:
            raise CatalogueUnreachable(repr(e)) from e
        except HTTPException as e:
            raise CatalogueError(str(e.detail)) from e


def _differing():
    """(participant id, the DID and the endpoint to register, or neither) where the catalogue has to be told; removals first."""
    membership = select(db.Credential.id).where(
        db.Credential.holder_id == db.Participant.id,
        db.Credential.type == MEMBERSHIP,
        db.Credential.status == "valid",
        db.Credential.valid_until > now(),
    )
    belongs = and_(
        db.Participant.listed_since.is_not(None),
        db.Participant.status.not_in(LEFT),
        db.Participant.did.is_not(None),
        db.Participant.dsp_endpoint.is_not(None),
        membership.exists(),
    )
    did = case((belongs, db.Participant.did), else_=null())
    dsp_endpoint = case((belongs, db.Participant.dsp_endpoint), else_=null())
    return (
        select(db.Participant.id, did, dsp_endpoint)
        .outerjoin(db.CatalogueEntry, db.CatalogueEntry.participant_id == db.Participant.id)
        .where(or_(db.CatalogueEntry.did.is_distinct_from(did), db.CatalogueEntry.dsp_endpoint.is_distinct_from(dsp_endpoint)))
        .order_by(did.is_not(None), db.Participant.id)
    )


async def synchronise(sessions: SessionFactory, catalogue: Catalogue) -> None:
    """Tells the catalogue what changed. What fails is logged and tried again the next time."""
    if not catalogue.follows_the_hub():
        return
    async with sessions() as session:
        differing = [row[0] for row in await session.execute(_differing())]
    for participant_id in differing:
        try:
            await _update(sessions, catalogue, participant_id)
        except CatalogueUnreachable as e:
            logger.error(f"The Federated Catalog cannot be reached: {e}")
            return
        except CatalogueError as e:
            logger.error(f"The Federated Catalog refused the entry of participant {participant_id}: {e}")


async def _update(sessions: SessionFactory, catalogue: Catalogue, participant_id: UUID) -> None:
    async with sessions() as session:
        await session.execute(insert(db.CatalogueEntry).values(participant_id=participant_id).on_conflict_do_nothing())
        await session.commit()
        # Held while the catalogue is told, so that of two simultaneous updates the later one decides.
        locked = select(db.CatalogueEntry).where(db.CatalogueEntry.participant_id == participant_id).with_for_update()
        entry = (await session.scalars(locked)).one()
        wanted = (await session.execute(_differing().where(db.Participant.id == participant_id))).first()
        if not wanted:
            return
        _, did, dsp_endpoint = wanted
        if entry.did and entry.did != did and not await _registered_by_another(session, entry):
            await catalogue.remove(entry.did)
        if did:
            await catalogue.register(did, dsp_endpoint)
        entry.did, entry.dsp_endpoint = did, dsp_endpoint
        await session.commit()


async def _registered_by_another(session, entry: db.CatalogueEntry) -> bool:
    """An organisation that left may have been admitted again with its DID."""
    others = select(db.CatalogueEntry.participant_id).where(db.CatalogueEntry.did == entry.did, db.CatalogueEntry.participant_id != entry.participant_id)
    return await session.scalar(others.limit(1)) is not None


federated_catalogue: Catalogue = FederatedCatalogue()


def get_catalogue() -> Catalogue:
    return federated_catalogue


def get_sessions() -> SessionFactory:
    return AsyncSessionLocal


async def catalogue_follows(
    request: Request,
    background: BackgroundTasks,
    sessions: SessionFactory = Depends(get_sessions),
    catalogue: Catalogue = Depends(get_catalogue),
) -> None:
    """For the routers whose requests change a participation: the catalogue is told after the response."""
    if request.method != "GET":
        background.add_task(synchronise, sessions, catalogue)
