from api.core.database import Base
from sqlalchemy import TIMESTAMP, CheckConstraint, Column, Integer, text
from sqlalchemy.dialects.postgresql import JSONB


class DataspaceDescriptionRow(Base):
    """The one data space description the admin set; no row means the profile's default."""
    __tablename__ = "dataspace_description"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id = Column(Integer, primary_key=True, autoincrement=False)
    description = Column(JSONB, nullable=False)
    updated_at = Column(TIMESTAMP(timezone=True), server_default=text("now()"), onupdate=text("now()"), nullable=False)
