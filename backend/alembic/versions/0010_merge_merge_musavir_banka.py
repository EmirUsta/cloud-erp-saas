"""merge musavir banka

Revision ID: 0010_merge
Revises: 0008_musavir, 0009_banka
Create Date: 2026-10-07 23:29:21.825680
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = '0010_merge'
down_revision = ('0008_musavir', '0009_banka')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
