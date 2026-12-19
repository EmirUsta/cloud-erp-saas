from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0050_cari_ad_soyad"
down_revision = "0049_onay_zamani"
branch_labels = None
depends_on = None

BACKFILL_SQL = (
    "UPDATE cariler SET "
    "soyad = LEFT(regexp_replace(btrim(unvan), '^.*\\s', ''), 64), "
    "ad = NULLIF(LEFT(regexp_replace(btrim(unvan), '\\s*\\S+$', ''), 64), '') "
    "WHERE length(vergi_no) = 11 AND ad IS NULL AND soyad IS NULL"
)


def upgrade() -> None:
    op.add_column("cariler", sa.Column("ad", sa.String(length=64), nullable=True))
    op.add_column("cariler", sa.Column("soyad", sa.String(length=64), nullable=True))
    bind = op.get_bind()
    rls_muaf = bind.execute(
        sa.text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
    ).scalar()
    if not rls_muaf:
        raise RuntimeError("0050_cari_ad_soyad backfill için RLS muaf bir migrasyon rolü gerekir")
    op.execute(BACKFILL_SQL)


def downgrade() -> None:
    op.drop_column("cariler", "soyad")
    op.drop_column("cariler", "ad")
