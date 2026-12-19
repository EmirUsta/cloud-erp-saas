"""oturum yenileme yarisi: iptal nedeni ve halef token iliskisi

Revision ID: 0063_oturum_yaris
Revises: 0061_merge
Create Date: 2026-10-13
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0063_oturum_yaris"
down_revision = "0061_merge"
branch_labels = None
depends_on = None

TABLE = "oturumlar"
FK = "fk_oturumlar_halef"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column("iptal_nedeni", sa.String(24), nullable=True))
    op.add_column(TABLE, sa.Column("halef_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(FK, TABLE, TABLE, ["halef_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    op.drop_constraint(FK, TABLE, type_="foreignkey")
    op.drop_column(TABLE, "halef_id")
    op.drop_column(TABLE, "iptal_nedeni")
