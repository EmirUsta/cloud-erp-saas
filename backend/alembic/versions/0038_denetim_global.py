"""musavir denetim kayitlari: global, musavir GUC'si ile RLS

Revision ID: 0038_denetim_global
Revises: 0035_merge
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0038_denetim_global"
down_revision = "0035_merge"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TABLO = "musavir_denetim_kayitlari"
MUSAVIR_ID = "NULLIF(current_setting('app.musavir_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        TABLO,
        sa.Column("id", UUID, primary_key=True),
        sa.Column("musavir_id", UUID, sa.ForeignKey("musavirler.id", ondelete="CASCADE"), nullable=False),
        sa.Column("zaman", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("olay", sa.String(32), nullable=False),
        sa.Column("ip", sa.String(45), nullable=False),
        sa.Column("user_agent", sa.String(255), nullable=False, server_default=""),
        sa.Column("yontem", sa.String(8), nullable=False),
        sa.Column("yol", sa.String(512), nullable=False),
        sa.Column("durum_kodu", sa.Integer, nullable=False),
        sa.Column("istek_id", UUID, nullable=False),
    )
    op.create_index("ix_musavir_denetim_kayitlari_musavir_id", TABLO, ["musavir_id"])
    op.create_index("ix_musavir_denetim_kayitlari_musavir_zaman", TABLO, ["musavir_id", "zaman"])
    op.execute(f"ALTER TABLE {TABLO} ENABLE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS musavir_kendi ON {TABLO}")
    op.execute(
        f"CREATE POLICY musavir_kendi ON {TABLO} USING (musavir_id = {MUSAVIR_ID}) "
        f"WITH CHECK (musavir_id = {MUSAVIR_ID})"
    )
    op.execute(f"REVOKE ALL ON {TABLO} FROM PUBLIC")
    op.execute(f"REVOKE ALL ON {TABLO} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT ON {TABLO} TO app_rw")


def downgrade() -> None:
    op.execute(f"DROP POLICY IF EXISTS musavir_kendi ON {TABLO}")
    op.execute(f"ALTER TABLE {TABLO} DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_musavir_denetim_kayitlari_musavir_zaman", table_name=TABLO)
    op.drop_index("ix_musavir_denetim_kayitlari_musavir_id", table_name=TABLO)
    op.drop_table(TABLO)
