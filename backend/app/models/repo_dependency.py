"""RepoDependency SQLAlchemy model for inter-repository dependency edges."""

import uuid

from sqlalchemy import Float, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin, UUIDMixin


class RepoDependency(Base, UUIDMixin, TimestampMixin):
    """Represents a dependency relationship between two repositories."""

    __tablename__ = "repo_dependencies"

    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    source_repo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id"), nullable=False
    )
    target_repo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id"), nullable=False
    )
    dependency_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # api_consumer, package, env_config, docker, shared_schema
    evidence: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)

    # Relationships
    source_repo = relationship("Repository", foreign_keys=[source_repo_id])
    target_repo = relationship("Repository", foreign_keys=[target_repo_id])
