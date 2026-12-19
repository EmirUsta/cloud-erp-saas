from __future__ import annotations

from alembic import op

revision = "0051_performans_rls"
down_revision = "0050_cari_ad_soyad"
branch_labels = None
depends_on = None

INDEKSLER = (
    ("ix_cari_hareketler_tenant_cari_tarih", "cari_hareketler", ["tenant_id", "cari_id", "tarih", "created_at", "id"]),
    ("ix_faturalar_tenant_durum_tarih", "faturalar", ["tenant_id", "durum", "tarih"]),
    ("ix_faturalar_tenant_created_id", "faturalar", ["tenant_id", "created_at", "id"]),
    ("ix_cek_senetler_tenant_durum_vade", "cek_senetler", ["tenant_id", "durum", "vade"]),
    ("ix_yevmiye_fisleri_tenant_tarih", "yevmiye_fisleri", ["tenant_id", "tarih"]),
    ("ix_kasa_hareketler_hesap_tarih", "kasa_hareketler", ["hesap_id", "tarih"]),
    ("ix_banka_ekstre_satirlar_hesap_durum_tarih", "banka_ekstre_satirlar", ["hesap_id", "durum", "tarih"]),
)

FORCE_RLS_TABLOLARI = ("musavir_denetim_kayitlari",)


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for ad, tablo, kolonlar in INDEKSLER:
            op.create_index(ad, tablo, kolonlar, postgresql_concurrently=True)
    for tablo in FORCE_RLS_TABLOLARI:
        op.execute(f"ALTER TABLE {tablo} FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    for tablo in FORCE_RLS_TABLOLARI:
        op.execute(f"ALTER TABLE {tablo} NO FORCE ROW LEVEL SECURITY")
    with op.get_context().autocommit_block():
        for ad, tablo, _ in reversed(INDEKSLER):
            op.drop_index(ad, table_name=tablo, postgresql_concurrently=True)
