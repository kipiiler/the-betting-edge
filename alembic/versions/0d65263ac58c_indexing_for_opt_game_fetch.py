"""indexing_for_opt_game_fetch

Revision ID: 0d65263ac58c
Revises: 918f3afca73b
Create Date: 2025-09-03 04:46:21.857384

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0d65263ac58c'
down_revision: Union[str, None] = '918f3afca73b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    op.execute("""
    CREATE INDEX IF NOT EXISTS idx_game_logs_job_public_created
    ON game_logs (job_id, is_public, created_at DESC);
    """)
    op.execute("""
    CREATE INDEX IF NOT EXISTS idx_game_logs_job_private
    ON game_logs (job_id) WHERE is_public = FALSE;
    """)
    op.execute("""
    CREATE INDEX IF NOT EXISTS idx_game_logs_job_created_desc
    ON game_logs (job_id, created_at DESC);
    """)
    op.execute("""
    CREATE INDEX IF NOT EXISTS idx_job_id_tag
    ON job (id, tag);
    """)
    op.execute("""
    CREATE INDEX IF NOT EXISTS idx_batch_llm_queue_job
    ON batch_llm_queue (job_id);
    """)


def downgrade():
    op.execute("DROP INDEX IF EXISTS idx_batch_llm_queue_job;")
    op.execute("DROP INDEX IF EXISTS idx_job_id_tag;")
    op.execute("DROP INDEX IF EXISTS idx_game_logs_job_created_desc;")
    op.execute("DROP INDEX IF EXISTS idx_game_logs_job_private;")
    op.execute("DROP INDEX IF EXISTS idx_game_logs_job_public_created;")

