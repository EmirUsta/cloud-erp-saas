from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0049_onay_zamani"
down_revision = "0048_belge_taraf"
branch_labels = None
depends_on = None

INDEX = "ix_faturalar_tenant_onay_zamani"


def upgrade() -> None:
    op.add_column("faturalar", sa.Column("onay_zamani", sa.DateTime(timezone=True), nullable=True))
    bind = op.get_bind()
    rls_muaf = bind.execute(
        sa.text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
    ).scalar()
    if not rls_muaf:
        raise RuntimeError("0049_onay_zamani backfill için RLS muaf bir migrasyon rolü gerekir")
    op.execute(
        "UPDATE faturalar "
        "SET onay_zamani = (tarih::timestamp AT TIME ZONE 'Europe/Istanbul') "
        "WHERE onay_zamani IS NULL AND durum IN ('onayli', 'iptal')"
    )
    op.create_index(INDEX, "faturalar", ["tenant_id", "onay_zamani"])


def downgrade() -> None:
    op.drop_index(INDEX, table_name="faturalar")
    op.drop_column("faturalar", "onay_zamani")
