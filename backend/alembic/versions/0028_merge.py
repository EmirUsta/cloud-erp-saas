"""merge kimlik_rls, stopaj, maliyet

Revision ID: 0028_merge
Revises: 0025_kimlik_rls, 0026_stopaj, 0027_maliyet
Create Date: 2026-10-09
"""
from __future__ import annotations

revision = "0028_merge"
down_revision = ("0025_kimlik_rls", "0026_stopaj", "0027_maliyet")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
