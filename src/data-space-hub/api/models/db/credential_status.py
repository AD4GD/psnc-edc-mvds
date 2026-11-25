from api.core.database import Base
from sqlalchemy import TIMESTAMP, Column, Identity, Integer, String, text
from sqlalchemy.dialects.postgresql import UUID


class CredentialStatusEntry(Base):
    """One bit of the hub's revocation status list per issued credential (`status_index` is the bit)."""
    __tablename__ = "credential_status_entry"

    status_index = Column(Integer, Identity(start=0, minvalue=0), primary_key=True)
    credential_id = Column(UUID(as_uuid=True), nullable=False, unique=True)
    credential_type = Column(String, nullable=False)
    holder_did = Column(String, nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=text("now()"), nullable=False)
    revoked_at = Column(TIMESTAMP(timezone=True), nullable=True)
