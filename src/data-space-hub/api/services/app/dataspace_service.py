"""The data space description: what the admin set, the profile's default until then."""
from api.core.database import AsyncSessionLocal
from api.core.dataspace_credentials import HUB_CREDENTIALS, DataspaceDescription, default_description
from api.core.logging_config import setup_logging
from api.core.settings import VerifiableCredentialsSettings
from api.models.db import DataspaceDescriptionRow
from sqlalchemy import delete

logger = setup_logging()
ROW_ID = 1


def _still_issued(credential: dict) -> bool:
    return credential["issuer"] != VerifiableCredentialsSettings.vc_issuer_did or credential["type"] in HUB_CREDENTIALS


class DataspaceService:

    def __init__(self):
        self.session_factory = AsyncSessionLocal

    async def _stored(self) -> dict | None:
        async with self.session_factory() as session:
            row = await session.get(DataspaceDescriptionRow, ROW_ID)
            return row.description if row else None

    async def description(self) -> DataspaceDescription:
        stored = await self._stored()
        # a stored description can name a credential the hub has stopped issuing, which would fail its validation
        credentials = [c for c in stored["credentials"] if _still_issued(c)] if stored else []
        return DataspaceDescription.model_validate({**stored, "credentials": credentials}) if credentials else default_description()

    async def is_default(self) -> bool:
        return await self._stored() is None

    async def save(self, description: DataspaceDescription) -> None:
        stored = description.model_dump(by_alias=True)
        async with self.session_factory() as session:
            await session.merge(DataspaceDescriptionRow(id=ROW_ID, description=stored))
            await session.commit()
        logger.info(f"Data space description changed: {stored}")

    async def reset(self) -> None:
        async with self.session_factory() as session:
            await session.execute(delete(DataspaceDescriptionRow))
            await session.commit()
        logger.info("Data space description reset to the profile's default")


dataspace_service = DataspaceService()
