"""musavir: musavirler ve musavir_firmalar

Revision ID: 0008_musavir
Revises: 0007_gib_uyum
Create Date: 2026-10-07
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008_musavir"
down_revision = "0007_gib_uyum"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "musavirler",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("ad", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_musavirler_email", "musavirler", ["email"], unique=True)
    op.create_table(
        "musavir_firmalar",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("musavir_id", UUID, sa.ForeignKey("musavirler.id", ondelete="CASCADE")),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("durum", sa.String(8), nullable=False),
        sa.Column("davet_eden_user_id", UUID),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("kabul_tarihi", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("musavir_id", "tenant_id", name="uq_musavir_firmalar_musavir_tenant"),
        sa.UniqueConstraint("tenant_id", "email", name="uq_musavir_firmalar_tenant_email"),
        sa.CheckConstraint("durum IN ('davet','aktif','iptal')", name="ck_musavir_firmalar_durum"),
    )
    op.create_index("ix_musavir_firmalar_musavir_id", "musavir_firmalar", ["musavir_id"])
    op.create_index("ix_musavir_firmalar_email", "musavir_firmalar", ["email"])
    op.create_index("ix_musavir_firmalar_tenant_id", "musavir_firmalar", ["tenant_id"])
    for table in ("musavirler", "musavir_firmalar"):
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_rw")


def downgrade() -> None:
    op.drop_table("musavir_firmalar")
    op.drop_table("musavirler")
