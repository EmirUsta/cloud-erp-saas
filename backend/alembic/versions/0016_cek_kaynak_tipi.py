"""yevmiye kaynak_tip: cek

Revision ID: 0016_cek_kaynak
Revises: 0015_cek
Create Date: 2026-10-09
"""
from __future__ import annotations

from alembic import op

revision = "0016_cek_kaynak"
down_revision = "0015_cek"
branch_labels = None
depends_on = None

ESKI = "kaynak_tip IN ('fatura','tahsilat','odeme','manuel','acilis','iptal')"
YENI = "kaynak_tip IN ('fatura','tahsilat','odeme','manuel','acilis','iptal','cek')"


def upgrade() -> None:
    op.drop_constraint("ck_yevmiye_fisleri_kaynak_tip", "yevmiye_fisleri", type_="check")
    op.create_check_constraint("ck_yevmiye_fisleri_kaynak_tip", "yevmiye_fisleri", YENI)


def downgrade() -> None:
    op.execute("UPDATE yevmiye_fisleri SET kaynak_tip = 'manuel' WHERE kaynak_tip = 'cek'")
    op.drop_constraint("ck_yevmiye_fisleri_kaynak_tip", "yevmiye_fisleri", type_="check")
    op.create_check_constraint("ck_yevmiye_fisleri_kaynak_tip", "yevmiye_fisleri", ESKI)
