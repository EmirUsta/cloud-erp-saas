"""musavirler icin RLS ve dar kapsamli giris/firma gorunumleri

musavirler yalniz app.musavir_id GUC'si ile eslesen satiri gorur ve guncelleyebilir.
Tablo sahibi (erp) FORCE edilmez; boylece migration, test ve SECURITY DEFINER
fonksiyonlari sahip olarak calisirken app_rw (NOBYPASSRLS, sahip degil) kisitli kalir.
Kimlik bilinmeden e-posta ile arama yapan giris akisi yalnizca id donduren
musavir_giris_ara() ile yapilir. Firma tarafi musavir ad/e-postasini yalnizca
musavir_firma_gorunumu view'i (id, ad, email; tenant filtreli) uzerinden okur.

Revision ID: 0031_musavir_sertlestirme
Revises: 0028_merge
Create Date: 2026-10-09
"""
from __future__ import annotations

from alembic import op

from app.core.rls import TENANT_EXPR

revision = "0031_musavir_sertlestirme"
down_revision = "0028_merge"
branch_labels = None
depends_on = None

MUSAVIR_ID = "NULLIF(current_setting('app.musavir_id', true), '')::uuid"

GIRIS_ARA_FN = """
CREATE OR REPLACE FUNCTION musavir_giris_ara(p_email text) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
    SELECT m.id FROM musavirler m WHERE m.email = lower(p_email)
$$
"""

FIRMA_GORUNUM = f"""
CREATE VIEW musavir_firma_gorunumu AS
SELECT f.tenant_id, f.musavir_id, m.ad, m.email
FROM musavir_firmalar f
JOIN musavirler m ON m.id = f.musavir_id
WHERE f.durum = 'aktif' AND f.tenant_id = {TENANT_EXPR}
"""


def upgrade() -> None:
    op.execute(GIRIS_ARA_FN)
    op.execute("REVOKE ALL ON FUNCTION musavir_giris_ara(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION musavir_giris_ara(text) TO app_rw")
    op.execute("ALTER TABLE musavirler ENABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS musavir_kendi ON musavirler")
    op.execute(
        f"CREATE POLICY musavir_kendi ON musavirler USING (id = {MUSAVIR_ID}) WITH CHECK (id = {MUSAVIR_ID})"
    )
    op.execute(FIRMA_GORUNUM)
    op.execute("REVOKE ALL ON musavir_firma_gorunumu FROM PUBLIC")
    op.execute("GRANT SELECT ON musavir_firma_gorunumu TO app_rw")


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS musavir_firma_gorunumu")
    op.execute("DROP POLICY IF EXISTS musavir_kendi ON musavirler")
    op.execute("ALTER TABLE musavirler NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE musavirler DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION IF EXISTS musavir_giris_ara(text)")
