"""merge destek, fatura_gonderim, kvkk

Revision ID: 0047_merge
Revises: 0041_destek, 0045_fatura_gonderim, 0046_kvkk
Create Date: 2026-10-09
"""
from __future__ import annotations

revision = "0047_merge"
down_revision = ("0041_destek", "0045_fatura_gonderim", "0046_kvkk")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
