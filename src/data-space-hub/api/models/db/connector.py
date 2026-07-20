from uuid import uuid4

from api.core.database import Base
from sqlalchemy import TIMESTAMP, Boolean, Column, ForeignKey, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship


class Connector(Base):
    __tablename__ = "connector"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    participant_id = Column(UUID(as_uuid=True), ForeignKey("participant.id"), nullable=False, index=True)
    participant = relationship("Participant", back_populates="connectors")
    name = Column(String(255), nullable=False)
    did = Column(String, nullable=False)
    participant_context_id = Column(String, nullable=False)
    # Only required for Federated Catalog registration (visible_in_catalog).
    dsp_url = Column(String, nullable=True)
    identity_hub_url = Column(String, nullable=True)
    visible_in_catalog = Column(Boolean, nullable=False, default=False)

    created_at = Column(TIMESTAMP(timezone=True), default=text("now()"))
    updated_at = Column(TIMESTAMP(timezone=True), default=text("now()"), onupdate=text("now()"))

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "participant_id": str(self.participant_id),
            "name": self.name,
            "did": self.did,
            "participant_context_id": self.participant_context_id,
            "dsp_url": self.dsp_url,
            "identity_hub_url": self.identity_hub_url,
            "visible_in_catalog": bool(self.visible_in_catalog),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
