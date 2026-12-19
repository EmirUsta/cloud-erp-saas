from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0053_urun_tip_barkod"
down_revision = "0051_performans_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "urunler",
        sa.Column("tip", sa.Text(), nullable=False, server_default=sa.text("'stoklu'")),
    )
    op.create_check_constraint("ck_urunler_tip", "urunler", "tip IN ('stoklu','hizmet')")
    op.add_column("urunler", sa.Column("barkod", sa.Text(), nullable=True))
    with op.get_context().autocommit_block():
        op.create_index(
            "uq_urunler_tenant_barkod",
            "urunler",
            ["tenant_id", "barkod"],
            unique=True,
            postgresql_where=sa.text("barkod IS NOT NULL"),
            postgresql_concurrently=True,
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.drop_index("uq_urunler_tenant_barkod", table_name="urunler", postgresql_concurrently=True)
    op.drop_column("urunler", "barkod")
    op.drop_constraint("ck_urunler_tip", "urunler", type_="check")
    op.drop_column("urunler", "tip")
