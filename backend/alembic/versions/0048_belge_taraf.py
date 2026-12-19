from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0048_belge_taraf"
down_revision = "0047_merge"
branch_labels = None
depends_on = None

JSONB = postgresql.JSONB
BELGE_TABLOLARI = ("faturalar", "irsaliyeler")

CARI_DOKUM = (
    "(SELECT jsonb_build_object("
    "'unvan', c.unvan, 'vergi_no', c.vergi_no, 'vergi_dairesi', c.vergi_dairesi, "
    "'adres', c.adres, 'il', c.il, 'ilce', c.ilce, 'posta_kodu', c.posta_kodu, "
    "'ulke', COALESCE(c.ulke, 'Türkiye'), 'email', c.email, 'telefon', c.telefon, "
    "'ad', NULL::text, 'soyad', NULL::text) "
    "FROM cariler c WHERE c.id = {tablo}.cari_id)"
)
FIRMA_DOKUM = (
    "(SELECT jsonb_build_object("
    "'unvan', p.unvan, 'vergi_no', p.vkn, 'vergi_dairesi', p.vergi_dairesi, "
    "'adres', p.adres, 'il', p.il, 'ilce', p.ilce, 'posta_kodu', p.posta_kodu, "
    "'ulke', p.ulke, 'email', p.email, 'telefon', p.telefon, "
    "'ad', p.ad, 'soyad', p.soyad) "
    "FROM firma_profili p WHERE p.tenant_id = {tablo}.tenant_id LIMIT 1)"
)


def _tenant_doldur(bind: sa.engine.Connection, tenant_id: object) -> None:
    bind.execute(sa.text("SELECT set_config('app.tenant_id', :t, false)"), {"t": str(tenant_id)})
    for tablo in BELGE_TABLOLARI:
        cari = CARI_DOKUM.format(tablo=tablo)
        firma = FIRMA_DOKUM.format(tablo=tablo)
        bind.execute(
            sa.text(
                f"UPDATE {tablo} SET "
                f"alici_bilgi = CASE WHEN tip = 'satis' THEN {cari} ELSE {firma} END, "
                f"satici_bilgi = CASE WHEN tip = 'satis' THEN {firma} ELSE {cari} END "
                "WHERE tenant_id = :t AND durum <> 'taslak' AND alici_bilgi IS NULL"
            ),
            {"t": str(tenant_id)},
        )


def upgrade() -> None:
    for tablo in BELGE_TABLOLARI:
        op.add_column(tablo, sa.Column("alici_bilgi", JSONB, nullable=True))
        op.add_column(tablo, sa.Column("satici_bilgi", JSONB, nullable=True))

    bind = op.get_bind()
    rls_muaf = bind.execute(
        sa.text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
    ).scalar()
    if rls_muaf:
        for tablo in BELGE_TABLOLARI:
            cari = CARI_DOKUM.format(tablo=tablo)
            firma = FIRMA_DOKUM.format(tablo=tablo)
            bind.execute(
                sa.text(
                    f"UPDATE {tablo} SET "
                    f"alici_bilgi = CASE WHEN tip = 'satis' THEN {cari} ELSE {firma} END, "
                    f"satici_bilgi = CASE WHEN tip = 'satis' THEN {firma} ELSE {cari} END "
                    "WHERE durum <> 'taslak' AND alici_bilgi IS NULL"
                )
            )
        return
    tenant_ids = bind.execute(
        sa.text(
            "SELECT DISTINCT tenant_id FROM faturalar WHERE durum <> 'taslak' "
            "UNION SELECT DISTINCT tenant_id FROM irsaliyeler WHERE durum <> 'taslak'"
        )
    ).scalars().all()
    for tenant_id in tenant_ids:
        _tenant_doldur(bind, tenant_id)
    bind.execute(sa.text("SELECT set_config('app.tenant_id', '', false)"))


def downgrade() -> None:
    for tablo in BELGE_TABLOLARI:
        op.drop_column(tablo, "satici_bilgi")
        op.drop_column(tablo, "alici_bilgi")
