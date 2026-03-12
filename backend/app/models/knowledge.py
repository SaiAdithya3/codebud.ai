"""KnowledgeNode SQLAlchemy model for the hierarchical code knowledge graph."""

import uuid

from sqlalchemy import Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin, UUIDMixin


class KnowledgeNode(Base, UUIDMixin, TimestampMixin):
    """Represents a node in the hierarchical code knowledge graph.

    Nodes form a tree: file -> folder -> repo -> org.
    Each node holds an LLM-generated summary of everything beneath it,
    extracted entities, dependency info, and a content hash for
    incremental re-indexing.
    """

    __tablename__ = "knowledge_nodes"
    __table_args__ = (
        Index("ix_knowledge_nodes_repo_path", "repo_id", "path"),
        Index("ix_knowledge_nodes_org", "org_id", "node_type"),
        Index("ix_knowledge_nodes_parent", "parent_id"),
        Index("ix_knowledge_nodes_type", "node_type"),
        Index("ix_knowledge_nodes_content_hash", "content_hash"),
    )

    # Hierarchy identifiers
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    repo_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id"), nullable=True
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_nodes.id"), nullable=True
    )

    # Node identity
    node_type: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # file, folder, repo, org
    path: Mapped[str] = mapped_column(
        Text, nullable=False
    )  # e.g. "src/api/auth/login.py" or "src/api/" or repo name
    name: Mapped[str] = mapped_column(String(500), nullable=False)

    # LLM-generated content
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    entities: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, default=dict
    )  # {functions: [], classes: [], exports: [], imports: []}
    dependencies: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, default=dict
    )  # {imports: ["path"], dependents: ["path"]}

    # Cross-repo relationships (only for repo/org level)
    cross_repo_deps: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, default=dict
    )  # {consumes: [{repo, path, type}], provides: [{repo, path, type}]}

    # Metadata for incremental updates
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_stale: Mapped[bool] = mapped_column(
        default=False, nullable=False
    )
    depth: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    child_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    language: Mapped[str | None] = mapped_column(String(100), nullable=True)
    line_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extra_metadata: Mapped[dict | None] = mapped_column(
        "metadata", JSONB, nullable=True
    )

    # Relationships
    organization: Mapped["Organization"] = relationship(  # noqa: F821
        "Organization", foreign_keys=[org_id]
    )
    repository: Mapped["Repository"] = relationship(  # noqa: F821
        "Repository", foreign_keys=[repo_id]
    )
    parent: Mapped["KnowledgeNode | None"] = relationship(
        "KnowledgeNode",
        remote_side="KnowledgeNode.id",
        foreign_keys=[parent_id],
        back_populates="children",
    )
    children: Mapped[list["KnowledgeNode"]] = relationship(
        "KnowledgeNode",
        back_populates="parent",
        foreign_keys=[parent_id],
        lazy="selectin",
    )
