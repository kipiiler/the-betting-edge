"""add tag

Revision ID: edf5a8541e5f
Revises: 4e01ebd44c42
Create Date: 2025-08-19 07:32:33.243373

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'edf5a8541e5f'
down_revision: Union[str, None] = '4e01ebd44c42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'batch_llm_queue',
        sa.Column('is_llm_arena_added', sa.Boolean(), nullable=False, server_default=sa.text('false'))
    )


def downgrade() -> None:
    op.drop_column('batch_llm_queue', 'is_llm_arena_added')
