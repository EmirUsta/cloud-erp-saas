"""iki_asamali: TOTP sirri (sifreli), aktiflik, replay adimi; mfa kurtarma kodlari (hash)

Revision ID: 0023_iki_asamali
Revises: 0020_kullanici_roller
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0023_iki_asamali"
down_revision = "0020_kullanici_roller"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    for tablo in ("users", "musavirler"):
        op.add_column(tablo, sa.Column("totp_secret_enc", sa.String(512), nullable=True))
        op.add_column(
            tablo,
            sa.Column("totp_aktif", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        )
        op.add_column(tablo, sa.Column("totp_son_adim", sa.BigInteger(), nullable=True))

    op.create_table(
        "mfa_kurtarma_kodlari",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("subject_kind", sa.String(8), nullable=False),
        sa.Column("subject_id", UUID, nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("subject_kind IN ('user','musavir')", name="ck_mfa_kurtarma_subject_kind"),
    )
    op.create_index("ix_mfa_kurtarma_subject", "mfa_kurtarma_kodlari", ["subject_kind", "subject_id"])


def downgrade() -> None:
    op.drop_index("ix_mfa_kurtarma_subject", table_name="mfa_kurtarma_kodlari")
    op.drop_table("mfa_kurtarma_kodlari")
    for tablo in ("musavirler", "users"):
        op.drop_column(tablo, "totp_son_adim")
        op.drop_column(tablo, "totp_aktif")
        op.drop_column(tablo, "totp_secret_enc")
