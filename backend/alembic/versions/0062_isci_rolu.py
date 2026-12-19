"""isci rolu isci_rw: is_al/is_bitir yetkisi app_rw'den alindi; isler WITH CHECK sistem isi dali kaldirildi

Revision ID: 0062_isci_rolu
Revises: 0061_merge
Create Date: 2026-10-13
"""
from __future__ import annotations

from alembic import op

from app.core.config import get_settings
from app.core.rls import TENANT_EXPR

revision = "0062_isci_rolu"
down_revision = "0063_oturum_yaris"
branch_labels = None
depends_on = None

POLICY = "tenant_isolation"
SISTEM_CHECK = "tenant_id = {tenant} OR (tenant_id IS NULL AND current_setting('app.sistem_is', true) = 'evet')"
ISCI_TABLOLAR_OKU_YAZ = ("efatura_gonderimleri",)
ISCI_TABLOLAR_OKU = ("efatura_entegrator_ayarlari",)


def upgrade() -> None:
    password = get_settings().isci_db_password.replace("'", "''")
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'isci_rw') THEN
                CREATE ROLE isci_rw LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
            END IF;
        END
        $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO isci_rw")

    op.execute("REVOKE EXECUTE ON FUNCTION is_al(integer) FROM app_rw")
    op.execute("REVOKE EXECUTE ON FUNCTION is_bitir(uuid, text, text) FROM app_rw")
    op.execute("GRANT EXECUTE ON FUNCTION is_al(integer) TO isci_rw")
    op.execute("GRANT EXECUTE ON FUNCTION is_bitir(uuid, text, text) TO isci_rw")

    for tablo in ISCI_TABLOLAR_OKU_YAZ:
        op.execute(f"GRANT SELECT, UPDATE ON {tablo} TO isci_rw")
    for tablo in ISCI_TABLOLAR_OKU:
        op.execute(f"GRANT SELECT ON {tablo} TO isci_rw")

    op.execute(f"DROP POLICY IF EXISTS {POLICY} ON isler")
    op.execute(
        f"CREATE POLICY {POLICY} ON isler "
        f"USING (tenant_id = {TENANT_EXPR}) "
        f"WITH CHECK (tenant_id = {TENANT_EXPR})"
    )


def downgrade() -> None:
    op.execute(f"DROP POLICY IF EXISTS {POLICY} ON isler")
    op.execute(
        f"CREATE POLICY {POLICY} ON isler "
        f"USING (tenant_id = {TENANT_EXPR}) "
        f"WITH CHECK ({SISTEM_CHECK.format(tenant=TENANT_EXPR)})"
    )

    op.execute("REVOKE EXECUTE ON FUNCTION is_al(integer) FROM isci_rw")
    op.execute("REVOKE EXECUTE ON FUNCTION is_bitir(uuid, text, text) FROM isci_rw")
    op.execute("GRANT EXECUTE ON FUNCTION is_al(integer) TO app_rw")
    op.execute("GRANT EXECUTE ON FUNCTION is_bitir(uuid, text, text) TO app_rw")

    op.execute("DROP OWNED BY isci_rw")
    op.execute("DROP ROLE IF EXISTS isci_rw")
