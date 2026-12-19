"""stopaj: alis faturasi satirina stopaj turu/orani/tutari; baslikta stopaj toplamlari

Revision ID: 0026_stopaj
Revises: 0024_merge
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0026_stopaj"
down_revision = "0024_merge"
branch_labels = None
depends_on = None

STOPAJ_TURU_CHECK = (
    "stopaj_turu IS NULL OR stopaj_turu IN ('serbest_meslek','kira','ciftci_alim_2','ciftci_alim_4')"
)


def upgrade() -> None:
    op.add_column(
        "faturalar",
        sa.Column("stopaj_toplam", sa.Numeric(19, 4), nullable=False, server_default="0"),
    )
    op.add_column("faturalar", sa.Column("stopaj_toplam_tl", sa.Numeric(19, 4), nullable=True))

    op.add_column("fatura_satirlari", sa.Column("stopaj_turu", sa.String(32), nullable=True))
    op.add_column("fatura_satirlari", sa.Column("stopaj_orani", sa.Numeric(5, 2), nullable=True))
    op.add_column(
        "fatura_satirlari",
        sa.Column("stopaj_tutar", sa.Numeric(19, 4), nullable=False, server_default="0"),
    )
    op.add_column("fatura_satirlari", sa.Column("stopaj_tl", sa.Numeric(19, 4), nullable=True))
    op.create_check_constraint("ck_fatura_satirlari_stopaj_turu", "fatura_satirlari", STOPAJ_TURU_CHECK)


def downgrade() -> None:
    op.drop_constraint("ck_fatura_satirlari_stopaj_turu", "fatura_satirlari", type_="check")
    op.drop_column("fatura_satirlari", "stopaj_tl")
    op.drop_column("fatura_satirlari", "stopaj_tutar")
    op.drop_column("fatura_satirlari", "stopaj_orani")
    op.drop_column("fatura_satirlari", "stopaj_turu")
    op.drop_column("faturalar", "stopaj_toplam_tl")
    op.drop_column("faturalar", "stopaj_toplam")
