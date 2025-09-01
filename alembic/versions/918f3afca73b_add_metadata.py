"""add metadata

Revision ID: 918f3afca73b
Revises: edf5a8541e5f
Create Date: 2025-09-01 04:22:48.187929

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '918f3afca73b'
down_revision: Union[str, None] = 'edf5a8541e5f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Create the metadata table first
    op.create_table(
        'batch_llm_metadata',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('batch_id', sa.String(), nullable=False),
        sa.Column('batch_metadata', sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_unique_constraint('uq_batch_llm_metadata_batch_id', 'batch_llm_metadata', ['batch_id'])
    op.create_index(op.f('ix_batch_llm_metadata_batch_id'), 'batch_llm_metadata', ['batch_id'], unique=False)
    
    # Add metadata_id column to batch_llm_queue table
    op.add_column('batch_llm_queue', sa.Column('metadata_id', sa.String(), nullable=True))
    op.create_foreign_key('fk_batch_llm_queue_metadata_id', 'batch_llm_queue', 'batch_llm_metadata', ['metadata_id'], ['id'])
    op.create_index(op.f('ix_batch_llm_queue_metadata_id'), 'batch_llm_queue', ['metadata_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    # Drop the metadata_id column from batch_llm_queue table
    op.drop_index(op.f('ix_batch_llm_queue_metadata_id'), table_name='batch_llm_queue')
    op.drop_constraint('fk_batch_llm_queue_metadata_id', 'batch_llm_queue', type_='foreignkey')
    op.drop_column('batch_llm_queue', 'metadata_id')
    
    # Drop the metadata table
    op.drop_index(op.f('ix_batch_llm_metadata_batch_id'), table_name='batch_llm_metadata')
    op.drop_constraint('uq_batch_llm_metadata_batch_id', 'batch_llm_metadata', type_='unique')
    op.drop_table('batch_llm_metadata')
