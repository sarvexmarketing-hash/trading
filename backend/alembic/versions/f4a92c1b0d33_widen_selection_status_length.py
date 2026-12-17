"""widen_selection_status_length

Revision ID: f4a92c1b0d33
Revises: e31a47c01fa8
Create Date: 2026-12-15 03:08:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f4a92c1b0d33'
down_revision: Union[str, None] = 'e31a47c01fa8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        'strategy_research_runs',
        'selection_status',
        existing_type=sa.String(length=32),
        type_=sa.String(length=64),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        'strategy_research_runs',
        'selection_status',
        existing_type=sa.String(length=64),
        type_=sa.String(length=32),
        existing_nullable=False,
    )
