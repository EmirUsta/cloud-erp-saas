"""disa_aktar: firma abonelik iptali alanlari (tenants)

Revision ID: 0022_disa_aktar
Revises: 0020_kullanici_roller
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0022_disa_aktar"
down_revision = "0020_kullanici_roller"
branch_labels = None
depends_on = None

IPTAL_TUTARLILIK = "(iptal_tarihi IS NULL) = (silinme_planlanan IS NULL)"


def upgrade() -> None:
    op.add_column("tenants", sa.Column("iptal_tarihi", sa.DateTime(timezone=True), nullable=True))
    op.add_column("tenants", sa.Column("silinme_planlanan", sa.DateTime(timezone=True), nullable=True))
    op.add_column("tenants", sa.Column("iptal_gerekce", sa.String(500), nullable=True))
    op.create_check_constraint("ck_tenants_iptal_tutarlilik", "tenants", IPTAL_TUTARLILIK)


def downgrade() -> None:
    op.drop_constraint("ck_tenants_iptal_tutarlilik", "tenants", type_="check")
    op.drop_column("tenants", "iptal_gerekce")
    op.drop_column("tenants", "silinme_planlanan")
    op.drop_column("tenants", "iptal_tarihi")
