"""merge stok kasa

Revision ID: 0004_merge
Revises: 0002_stok, 0003_kasa
Create Date: 2026-10-07 19:40:55.342486
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = '0004_merge'
down_revision = ('0002_stok', '0003_kasa')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
