"""Dependency and PackageDependency SQLAlchemy models."""

import uuid

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin, UUIDMixin


class Dependency(Base, UUIDMixin, TimestampMixin):
    """Represents a dependency edge between two code entities."""

    __tablename__ = "dependencies"
    __table_args__ = (
        Index("ix_dependencies_source", "source_entity_id"),
        Index("ix_dependencies_target", "target_entity_id"),
        Index("ix_dependencies_cross_repo", "is_cross_repo"),
    )

    source_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("code_entities.id"), nullable=False
    )
    target_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("code_entities.id"), nullable=False
    )
    dependency_type: Mapped[str] = mapped_column(String(50), nullable=False)
    is_cross_repo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    extra_metadata: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)

    # Relationships
    source_entity: Mapped["CodeEntity"] = relationship(  # noqa: F821
        "CodeEntity",
        foreign_keys=[source_entity_id],
        back_populates="outgoing_dependencies",
    )
    target_entity: Mapped["CodeEntity"] = relationship(  # noqa: F821
        "CodeEntity",
        foreign_keys=[target_entity_id],
        back_populates="incoming_dependencies",
    )


class PackageDependency(Base, UUIDMixin, TimestampMixin):
    """Represents an external package dependency for a repository."""

    __tablename__ = "package_dependencies"

    repo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id"), nullable=False
    )
    package_name: Mapped[str] = mapped_column(String(500), nullable=False)
    version_spec: Mapped[str | None] = mapped_column(String(255), nullable=True)
    current_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    latest_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    ecosystem: Mapped[str] = mapped_column(String(50), nullable=False)
    is_dev: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
