"""kullanici_roller: firma ici roller, kullanici davetleri (RLS, davet kodu kaçışı)

Revision ID: 0020_kullanici_roller
Revises: 0019_doviz_fatura
Create Date: 2026-10-09
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import TENANT_EXPR

revision = "0020_kullanici_roller"
down_revision = "0019_doviz_fatura"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
ROL_ADLARI = ("yonetici", "muhasebe", "satis", "salt_okunur")
DAVET_KOD_GUC = "app.davet_kod_hash"


def upgrade() -> None:
    op.execute("UPDATE roles SET name = 'yonetici' WHERE name = 'admin'")
    op.execute(
        """
        INSERT INTO roles (id, tenant_id, name, created_at)
        SELECT gen_random_uuid(), t.id, r.name, now()
        FROM tenants t
        CROSS JOIN (VALUES ('yonetici'), ('muhasebe'), ('satis'), ('salt_okunur')) AS r(name)
        ON CONFLICT (tenant_id, name) DO NOTHING
        """
    )
    op.execute(
        """
        DELETE FROM user_roles ur
        USING roles r
        WHERE ur.role_id = r.id AND r.name <> 'yonetici'
        """
    )
    op.execute(
        """
        INSERT INTO user_roles (user_id, role_id)
        SELECT u.id, r.id
        FROM users u
        JOIN roles r ON r.tenant_id = u.tenant_id AND r.name = 'yonetici'
        ON CONFLICT DO NOTHING
        """
    )

    op.create_table(
        "kullanici_davetleri",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("rol", sa.String(32), nullable=False),
        sa.Column("kod_hash", sa.String(64), nullable=False),
        sa.Column("son_kullanma", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kullanildi_at", sa.DateTime(timezone=True)),
        sa.Column("davet_eden_user_id", UUID),
        sa.CheckConstraint(
            "rol IN ('yonetici','muhasebe','satis','salt_okunur')", name="ck_kullanici_davetleri_rol"
        ),
    )
    op.create_index("ix_kullanici_davetleri_tenant_id", "kullanici_davetleri", ["tenant_id"])
    op.create_index(
        "ix_kullanici_davetleri_kod_hash", "kullanici_davetleri", ["kod_hash"], unique=True
    )
    op.execute("ALTER TABLE kullanici_davetleri ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE kullanici_davetleri FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON kullanici_davetleri")
    op.execute(
        f"CREATE POLICY tenant_isolation ON kullanici_davetleri "
        f"USING (tenant_id = {TENANT_EXPR} "
        f"OR kod_hash = NULLIF(current_setting('{DAVET_KOD_GUC}', true), '')) "
        f"WITH CHECK (tenant_id = {TENANT_EXPR})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON kullanici_davetleri TO app_rw")


def downgrade() -> None:
    op.drop_table("kullanici_davetleri")
    op.execute("DELETE FROM roles WHERE name IN ('muhasebe', 'satis', 'salt_okunur')")
    op.execute("UPDATE roles SET name = 'admin' WHERE name = 'yonetici'")
