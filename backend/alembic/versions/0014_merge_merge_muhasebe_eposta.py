"""merge muhasebe eposta

Revision ID: 0014_merge
Revises: 0012_muhasebe, 0013_eposta_dogrulama
Create Date: 2026-10-09 14:08:51.980624
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = '0014_merge'
down_revision = ('0012_muhasebe', '0013_eposta_dogrulama')
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
