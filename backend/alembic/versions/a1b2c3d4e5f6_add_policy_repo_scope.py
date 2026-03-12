"""add repo_id and scope to policies

Revision ID: a1b2c3d4e5f6
Revises: 09f8001c21ca
Create Date: 2026-03-09 20:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '09f8001c21ca'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('policies', sa.Column('repo_id', sa.UUID(), nullable=True))
    op.add_column('policies', sa.Column('scope', sa.String(length=20), server_default='organization', nullable=False))
    op.create_foreign_key('fk_policies_repo_id', 'policies', 'repositories', ['repo_id'], ['id'])


def downgrade() -> None:
    op.drop_constraint('fk_policies_repo_id', 'policies', type_='foreignkey')
    op.drop_column('policies', 'scope')
    op.drop_column('policies', 'repo_id')
