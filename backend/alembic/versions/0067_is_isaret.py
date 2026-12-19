"""is_isaretle: eposta cift gonderim korumasi; is_bitir kalici_hata sonucu

Revision ID: 0067_is_isaret
Revises: 0064_kasa_idempotens
Create Date: 2026-10-13
"""
from __future__ import annotations

from alembic import op

revision = "0067_is_isaret"
down_revision = "0064_kasa_idempotens"
branch_labels = None
depends_on = None

IS_ISARETLE_FN = """
CREATE OR REPLACE FUNCTION is_isaretle(p_id uuid)
RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
    v_isaretlendi boolean;
BEGIN
    UPDATE isler i
    SET veri = i.veri || '{"gonderim_baslatildi": true}'::jsonb
    WHERE i.id = p_id AND NOT (i.veri ? 'gonderim_baslatildi')
    RETURNING true INTO v_isaretlendi;
    RETURN COALESCE(v_isaretlendi, false);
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
    IF p_sonuc NOT IN ('tamam', 'basarisiz', 'kalici_hata') THEN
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
    v_yeni := CASE WHEN p_sonuc = 'kalici_hata' OR v_deneme + 1 >= v_en_cok THEN 'hata' ELSE 'bekliyor' END;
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

IS_BITIR_ESKI_FN = """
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
    op.execute(IS_ISARETLE_FN)
    op.execute("REVOKE ALL ON FUNCTION is_isaretle(uuid) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION is_isaretle(uuid) TO isci_rw")
    op.execute(IS_BITIR_FN)


def downgrade() -> None:
    op.execute(IS_BITIR_ESKI_FN)
    op.execute("DROP FUNCTION IF EXISTS is_isaretle(uuid)")
