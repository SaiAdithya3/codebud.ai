"""CodeEntity SQLAlchemy model for parsed code elements."""

import uuid

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin, UUIDMixin


class CodeEntity(Base, UUIDMixin, TimestampMixin):
    """Represents a parsed code element (file, class, function, etc.)."""

    __tablename__ = "code_entities"
    __table_args__ = (
        Index("ix_code_entities_repo_file", "repo_id", "file_path"),
        Index("ix_code_entities_repo_type", "repo_id", "entity_type"),
        Index("ix_code_entities_qualified_name", "qualified_name"),
    )

    repo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id"), nullable=False
    )
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    qualified_name: Mapped[str] = mapped_column(String(1000), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    start_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    language: Mapped[str | None] = mapped_column(String(100), nullable=True)
    signature: Mapped[str | None] = mapped_column(Text, nullable=True)
    docstring: Mapped[str | None] = mapped_column(Text, nullable=True)
    complexity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extra_metadata: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)

    # Relationships
    repository: Mapped["Repository"] = relationship(  # noqa: F821
        "Repository", back_populates="code_entities"
    )
    outgoing_dependencies: Mapped[list["Dependency"]] = relationship(  # noqa: F821
        "Dependency",
        foreign_keys="Dependency.source_entity_id",
        back_populates="source_entity",
        lazy="selectin",
    )
    incoming_dependencies: Mapped[list["Dependency"]] = relationship(  # noqa: F821
        "Dependency",
        foreign_keys="Dependency.target_entity_id",
        back_populates="target_entity",
        lazy="selectin",
    )
