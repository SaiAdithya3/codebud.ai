"""Organization and OrgMember SQLAlchemy models."""

import uuid

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin, UUIDMixin


class Organization(Base, UUIDMixin, TimestampMixin):
    """Represents a Gitea organization."""

    __tablename__ = "organizations"

    gitea_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    settings: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)
    indexed_at: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    members: Mapped[list["OrgMember"]] = relationship(
        "OrgMember", back_populates="organization", lazy="selectin"
    )
    repositories: Mapped[list["Repository"]] = relationship(  # noqa: F821
        "Repository", back_populates="organization", lazy="selectin"
    )
    policies: Mapped[list["Policy"]] = relationship(  # noqa: F821
        "Policy", back_populates="organization", lazy="selectin"
    )
    git_providers: Mapped[list["GitProvider"]] = relationship(  # noqa: F821
        "GitProvider", back_populates="organization", lazy="selectin"
    )


class OrgMember(Base, UUIDMixin, TimestampMixin):
    """Represents membership of a user in an organization."""

    __tablename__ = "org_members"

    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(50), default="member", nullable=False)

    # Relationships
    organization: Mapped["Organization"] = relationship(
        "Organization", back_populates="members"
    )
    user: Mapped["User"] = relationship("User", back_populates="org_memberships")  # noqa: F821
