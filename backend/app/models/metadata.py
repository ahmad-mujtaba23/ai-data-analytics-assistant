import uuid

from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class DatasetMetadata(Base):
    __tablename__ = "metadata"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("datasets.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    schema: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    statistics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    profiling_report: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    cleaning_report: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    column_name_mapping: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    column_embeddings: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    dataset: Mapped["Dataset"] = relationship(back_populates="metadata_record")