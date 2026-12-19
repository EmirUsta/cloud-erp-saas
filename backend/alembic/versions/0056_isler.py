"""postgres is kuyrugu (isler), SECURITY DEFINER isci fonksiyonlari; fatura gonderim is baglantisi

Revision ID: 0056_isler
Revises: 0051_performans_rls
Create Date: 2026-10-13
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.rls import TENANT_EXPR

revision = "0056_isler"
down_revision = "0051_performans_rls"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TABLO = "isler"
POLICY = "tenant_isolation"
SISTEM_CHECK = "tenant_id = {tenant} OR (tenant_id IS NULL AND current_setting('app.sistem_is', true) = 'evet')"

IS_AL_FN = """
CREATE OR REPLACE FUNCTION is_al(p_limit integer)
RETURNS TABLE (id uuid, tenant_id uuid, tip text, veri jsonb, durum text, deneme integer, en_cok_deneme integer)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
#variable_conflict use_column
BEGIN
    RETURN QUERY
    WITH bayat AS (
        SELECT i.id FROM isler i
        WHERE i.durum = 'calisiyor' AND i.guncelleme < now() - interval '15 minutes'
        FOR UPDATE SKIP LOCKED
    ), kapanan AS (
        UPDATE isler i
        SET durum = CASE WHEN i.deneme + 1 >= i.en_cok_deneme THEN 'hata' ELSE 'bekliyor' END,
            deneme = i.deneme + 1,
            calisma_zamani = now(),
            son_hata = 'işçi yanıt vermedi',
            guncelleme = now()
        FROM bayat
        WHERE i.id = bayat.id
        RETURNING i.id, i.tenant_id, i.tip, i.veri, i.durum, i.deneme, i.en_cok_deneme
    ), secilen AS (
        SELECT i.id FROM isler i
        WHERE i.durum = 'bekliyor' AND i.calisma_zamani <= now()
        ORDER BY i.calisma_zamani, i.id
        LIMIT p_limit
        FOR UPDATE SKIP LOCKED
    ), alinan AS (
        UPDATE isler i
        SET durum = 'calisiyor', guncelleme = now()
        FROM secilen
        WHERE i.id = secilen.id
        RETURNING i.id, i.tenant_id, i.tip, i.veri, i.durum, i.deneme, i.en_cok_deneme
    )
    SELECT k.* FROM kapanan k WHERE k.durum = 'hata'
    UNION ALL
    SELECT a.* FROM alinan a;
END
$$
"""

IS_BITIR_FN = """
CREATE OR REPLACE FUNCTION is_bitir(p_id uuid, p_sonuc text, p_hata text)
RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    v_deneme integer;
    v_en_cok integer;
    v_yeni text;
BEGIN
    IF p_sonuc NOT IN ('tamam', 'basarisiz') THEN
        RAISE EXCEPTION 'gecersiz is sonucu: %', p_sonuc;
    END IF;
    SELECT i.deneme, i.en_cok_deneme INTO v_deneme, v_en_cok
    FROM isler i
    WHERE i.id = p_id AND i.durum = 'calisiyor'
    FOR UPDATE;
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;
    IF p_sonuc = 'tamam' THEN
        UPDATE isler i SET durum = 'tamam', son_hata = NULL, guncelleme = now() WHERE i.id = p_id;
        RETURN 'tamam';
    END IF;
    v_yeni := CASE WHEN v_deneme + 1 >= v_en_cok THEN 'hata' ELSE 'bekliyor' END;
    UPDATE isler i
    SET durum = v_yeni,
        deneme = v_deneme + 1,
        son_hata = left(p_hata, 2000),
        calisma_zamani = CASE
            WHEN v_yeni = 'bekliyor' THEN now() + make_interval(secs => 30 * power(2, v_deneme))
            ELSE i.calisma_zamani
        END,
        guncelleme = now()
    WHERE i.id = p_id;
    RETURN v_yeni;
END
$$
"""


def upgrade() -> None:
    op.create_table(
        TABLO,
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True),
        sa.Column("tip", sa.Text, nullable=False),
        sa.Column("veri", postgresql.JSONB, nullable=False),
        sa.Column("durum", sa.Text, nullable=False),
        sa.Column("deneme", sa.Integer, nullable=False, server_default="0"),
        sa.Column("en_cok_deneme", sa.Integer, nullable=False, server_default="5"),
        sa.Column("calisma_zamani", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("son_hata", sa.Text, nullable=True),
        sa.Column("olusturma", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("guncelleme", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("durum IN ('bekliyor','calisiyor','tamam','hata')", name="ck_isler_durum"),
        sa.CheckConstraint("deneme >= 0 AND en_cok_deneme >= 1", name="ck_isler_deneme"),
    )
    op.create_index("ix_isler_durum_calisma_zamani", TABLO, ["durum", "calisma_zamani"])
    op.create_index("ix_isler_tenant_id", TABLO, ["tenant_id"])

    op.execute(f"ALTER TABLE {TABLO} ENABLE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS {POLICY} ON {TABLO}")
    op.execute(
        f"CREATE POLICY {POLICY} ON {TABLO} "
        f"USING (tenant_id = {TENANT_EXPR}) "
        f"WITH CHECK ({SISTEM_CHECK.format(tenant=TENANT_EXPR)})"
    )
    op.execute(f"REVOKE ALL ON {TABLO} FROM app_rw")
    op.execute(f"GRANT SELECT, INSERT ON {TABLO} TO app_rw")

    op.execute(IS_AL_FN)
    op.execute(IS_BITIR_FN)
    op.execute("REVOKE ALL ON FUNCTION is_al(integer) FROM PUBLIC")
    op.execute("REVOKE ALL ON FUNCTION is_bitir(uuid, text, text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION is_al(integer) TO app_rw")
    op.execute("GRANT EXECUTE ON FUNCTION is_bitir(uuid, text, text) TO app_rw")

    op.execute("ALTER TABLE fatura_gonderimleri DROP CONSTRAINT ck_fatura_gonderimleri_durum")
    op.execute(
        "ALTER TABLE fatura_gonderimleri ADD CONSTRAINT ck_fatura_gonderimleri_durum "
        "CHECK (durum IN ('kuyrukta','gonderildi','hata'))"
    )
    op.add_column(
        "fatura_gonderimleri",
        sa.Column("is_id", UUID, sa.ForeignKey("isler.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_fatura_gonderimleri_is_id", "fatura_gonderimleri", ["is_id"])


def downgrade() -> None:
    op.drop_index("ix_fatura_gonderimleri_is_id", table_name="fatura_gonderimleri")
    op.drop_column("fatura_gonderimleri", "is_id")
    op.execute("UPDATE fatura_gonderimleri SET durum = 'hata' WHERE durum = 'kuyrukta'")
    op.execute("ALTER TABLE fatura_gonderimleri DROP CONSTRAINT ck_fatura_gonderimleri_durum")
    op.execute(
        "ALTER TABLE fatura_gonderimleri ADD CONSTRAINT ck_fatura_gonderimleri_durum "
        "CHECK (durum IN ('gonderildi','hata'))"
    )
    op.execute("DROP FUNCTION IF EXISTS is_bitir(uuid, text, text)")
    op.execute("DROP FUNCTION IF EXISTS is_al(integer)")
    op.execute(f"DROP POLICY IF EXISTS {POLICY} ON {TABLO}")
    op.execute(f"ALTER TABLE {TABLO} DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_isler_tenant_id", table_name=TABLO)
    op.drop_index("ix_isler_durum_calisma_zamani", table_name=TABLO)
    op.drop_table(TABLO)
