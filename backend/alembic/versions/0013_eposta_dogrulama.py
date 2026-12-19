"""eposta dogrulama ve parola sifirlama tokenlari

Revision ID: 0013_eposta_dogrulama
Revises: 0011_guvenlik
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0013_eposta_dogrulama"
down_revision = "0011_guvenlik"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("users", "musavirler"):
        op.add_column(table, sa.Column("email_verified_at", sa.DateTime(timezone=True)))
    op.create_table(
        "email_tokenlari",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("subject_kind", sa.String(8), nullable=False),
        sa.Column("subject_id", UUID, nullable=False),
        sa.Column("purpose", sa.String(16), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("token_hash", name="uq_email_tokenlari_token_hash"),
        sa.CheckConstraint("subject_kind IN ('user','musavir')", name="ck_email_tokenlari_kind"),
        sa.CheckConstraint("purpose IN ('verify_email','reset_password')", name="ck_email_tokenlari_purpose"),
    )
    op.create_index(
        "ix_email_tokenlari_subject", "email_tokenlari", ["subject_kind", "subject_id", "purpose"]
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON email_tokenlari TO app_rw")


def downgrade() -> None:
    op.drop_table("email_tokenlari")
    op.drop_column("musavirler", "email_verified_at")
    op.drop_column("users", "email_verified_at")
