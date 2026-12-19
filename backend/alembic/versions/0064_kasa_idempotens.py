"""kasa hareketleri istemci_id idempotens anahtari

Revision ID: 0064_kasa_idempotens
Revises: 0062_isci_rolu
Create Date: 2026-10-13
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0064_kasa_idempotens"
down_revision = "0062_isci_rolu"
branch_labels = None
depends_on = None

INDEKS = "uq_kasa_hareketler_tenant_istemci"


def upgrade() -> None:
    op.add_column("kasa_hareketler", sa.Column("istemci_id", sa.UUID(as_uuid=True), nullable=True))
    with op.get_context().autocommit_block():
        op.create_index(
            INDEKS,
            "kasa_hareketler",
            ["tenant_id", "istemci_id"],
            unique=True,
            postgresql_where=sa.text("istemci_id IS NOT NULL"),
            postgresql_concurrently=True,
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.drop_index(INDEKS, table_name="kasa_hareketler", postgresql_concurrently=True)
    op.drop_column("kasa_hareketler", "istemci_id")
