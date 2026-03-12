"""Add knowledge_nodes table.

Revision ID: a1b2c3d4e5f6
Revises: 09f8001c21ca
Create Date: 2026-03-09 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "09f8001c21ca"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "knowledge_nodes",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            UUID(as_uuid=True),
            sa.ForeignKey("organizations.id"),
            nullable=False,
        ),
        sa.Column(
            "repo_id",
            UUID(as_uuid=True),
            sa.ForeignKey("repositories.id"),
            nullable=True,
        ),
        sa.Column(
            "parent_id",
            UUID(as_uuid=True),
            sa.ForeignKey("knowledge_nodes.id"),
            nullable=True,
        ),
        sa.Column("node_type", sa.String(20), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("entities", JSONB(), nullable=True),
        sa.Column("dependencies", JSONB(), nullable=True),
        sa.Column("cross_repo_deps", JSONB(), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=True),
        sa.Column("is_stale", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("depth", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("child_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("language", sa.String(100), nullable=True),
        sa.Column("line_count", sa.Integer(), nullable=True),
        sa.Column("metadata", JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    # Indexes
    op.create_index(
        "ix_knowledge_nodes_repo_path", "knowledge_nodes", ["repo_id", "path"]
    )
    op.create_index(
        "ix_knowledge_nodes_org", "knowledge_nodes", ["org_id", "node_type"]
    )
    op.create_index(
        "ix_knowledge_nodes_parent", "knowledge_nodes", ["parent_id"]
    )
    op.create_index(
        "ix_knowledge_nodes_type", "knowledge_nodes", ["node_type"]
    )
    op.create_index(
        "ix_knowledge_nodes_content_hash", "knowledge_nodes", ["content_hash"]
    )


def downgrade() -> None:
    op.drop_index("ix_knowledge_nodes_content_hash", table_name="knowledge_nodes")
    op.drop_index("ix_knowledge_nodes_type", table_name="knowledge_nodes")
    op.drop_index("ix_knowledge_nodes_parent", table_name="knowledge_nodes")
    op.drop_index("ix_knowledge_nodes_org", table_name="knowledge_nodes")
    op.drop_index("ix_knowledge_nodes_repo_path", table_name="knowledge_nodes")
    op.drop_table("knowledge_nodes")
