from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import dispose_engine, get_sessionmaker, set_tenant
from app.modules.abonelik import service as abonelik_service
from app.modules.abonelik.models import OdemeBildirimi
from app.modules.abonelik.service import OdemeBildirimHatasi
from app.modules.destek import service
from app.modules.destek.schemas import MesajAc, TalepDurum
from app.modules.identity.models import Tenant

KARAR_NOTU_UZUNLUK = 255


def _talep_json(talep: Any) -> dict[str, Any]:
    return {
        "id": str(talep.id),
        "tenant_id": str(talep.tenant_id),
        "konu": talep.konu,
        "kategori": talep.kategori,
        "oncelik": talep.oncelik,
        "durum": talep.durum,
        "sayfa_yolu": talep.sayfa_yolu,
        "tarayici": talep.tarayici,
        "guncelleme_zamani": talep.guncelleme_zamani.isoformat(),
        "mesajlar": [
            {"gonderen_tur": m.gonderen_tur, "zaman": m.zaman.isoformat(), "metin": m.metin}
            for m in talep.mesajlar
        ],
    }


async def _calistir(tenant_id: uuid.UUID, islem: Any) -> Any:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, tenant_id)
            return await islem(session)


def _bildirim_json(kayit: OdemeBildirimi) -> dict[str, Any]:
    return {
        "id": str(kayit.id),
        "tenant_id": str(kayit.tenant_id),
        "plan_kodu": kayit.plan_kodu,
        "donem": kayit.donem,
        "tutar": str(kayit.tutar),
        "odeme_tarihi": kayit.odeme_tarihi.isoformat(),
        "gonderen_ad": kayit.gonderen_ad,
        "dekont_no": kayit.dekont_no,
        "aciklama": kayit.aciklama,
        "durum": kayit.durum,
        "karar_notu": kayit.karar_notu,
        "karar_zamani": kayit.karar_zamani.isoformat() if kayit.karar_zamani else None,
        "olusturma": kayit.olusturma.isoformat(),
    }


async def _tum_tenantlar(session: AsyncSession) -> list[uuid.UUID]:
    return list(await session.scalars(select(Tenant.id).order_by(Tenant.created_at)))


async def _bekleyen_odeme_bildirimleri() -> list[OdemeBildirimi]:
    kayitlar: list[OdemeBildirimi] = []
    async with get_sessionmaker()() as session:
        async with session.begin():
            for tenant_id in await _tum_tenantlar(session):
                await set_tenant(session, tenant_id)
                kayitlar.extend(await abonelik_service.bekleyen_odeme_bildirimleri(session))
    return kayitlar


async def _bildirim_islemi(bildirim_id: uuid.UUID, tenant_arg: str | None, islem: Any) -> Any:
    async with get_sessionmaker()() as session:
        async with session.begin():
            adaylar = [uuid.UUID(tenant_arg)] if tenant_arg else await _tum_tenantlar(session)
            for tenant_id in adaylar:
                await set_tenant(session, tenant_id)
                kayit = await abonelik_service.odeme_bildirimi_getir(session, bildirim_id)
                if kayit is not None:
                    return await islem(session, kayit)
    raise ValueError("Ödeme bildirimi bulunamadı")


async def _ana(args: argparse.Namespace) -> int:
    try:
        if args.komut == "odeme-listele":
            kayitlar = await _bekleyen_odeme_bildirimleri()
            print(json.dumps([_bildirim_json(k) for k in kayitlar], ensure_ascii=False, indent=2))
            return 0
        if args.komut == "odeme-onayla":
            sonuc = await _bildirim_islemi(
                uuid.UUID(args.id),
                args.tenant_id,
                lambda s, k: abonelik_service.odeme_bildirimi_onayla(
                    s, k, args.karar_notu, zorla=args.zorla
                ),
            )
            print(json.dumps(_bildirim_json(sonuc), ensure_ascii=False, indent=2))
            return 0
        if args.komut == "odeme-reddet":
            if len(args.karar_notu) > KARAR_NOTU_UZUNLUK:
                raise ValueError(f"Karar notu en fazla {KARAR_NOTU_UZUNLUK} karakter olabilir")
            sonuc = await _bildirim_islemi(
                uuid.UUID(args.id),
                args.tenant_id,
                lambda s, k: abonelik_service.odeme_bildirimi_reddet(s, k, args.karar_notu),
            )
            print(json.dumps(_bildirim_json(sonuc), ensure_ascii=False, indent=2))
            return 0
        tenant_id = uuid.UUID(args.tenant_id)
        talep_id = uuid.UUID(args.talep_id) if getattr(args, "talep_id", None) else None
        if args.komut == "listele":
            durum = TalepDurum(args.durum) if args.durum else None
            sonuc = await _calistir(
                tenant_id,
                lambda s: service.talepleri_listele(s, durum, args.limit, 0),
            )
            print(json.dumps([{"id": str(t.id), "konu": t.konu, "durum": t.durum, "guncelleme_zamani": t.guncelleme_zamani.isoformat()} for t in sonuc], ensure_ascii=False, indent=2))
        elif args.komut == "goster":
            assert talep_id is not None
            talep = await _calistir(tenant_id, lambda s: service.talep_getir(s, talep_id))
            print(json.dumps(_talep_json(talep), ensure_ascii=False, indent=2))
        elif args.komut == "yanitla":
            assert talep_id is not None
            body = MesajAc(metin=args.metin)
            talep = await _calistir(tenant_id, lambda s: service.destek_yaniti_ekle(s, talep_id, body))
            print(json.dumps(_talep_json(talep), ensure_ascii=False, indent=2))
        elif args.komut == "kapat":
            assert talep_id is not None
            talep = await _calistir(tenant_id, lambda s: service.talep_kapat(s, talep_id))
            print(json.dumps(_talep_json(talep), ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OdemeBildirimHatasi, service.NotFoundError, service.StateError) as hata:
        print(f"Hata: {hata}", file=sys.stderr)
        return 1
    finally:
        await dispose_engine()


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m app.modules.destek.yonetim",
        description="Destek talepleri için ekip tarafı yönetim komutları (firma kapsamlı).",
    )
    alt = p.add_subparsers(dest="komut", required=True)

    liste = alt.add_parser("listele", help="Firmanın destek taleplerini listele")
    liste.add_argument("--tenant-id", required=True)
    liste.add_argument("--durum", choices=[d.value for d in TalepDurum])
    liste.add_argument("--limit", type=int, default=50)

    goster = alt.add_parser("goster", help="Bir talebi mesajlarıyla göster")
    goster.add_argument("--tenant-id", required=True)
    goster.add_argument("--talep-id", required=True)

    yanit = alt.add_parser("yanitla", help="Talebe destek yanıtı ekle (durum: yanitlandi)")
    yanit.add_argument("--tenant-id", required=True)
    yanit.add_argument("--talep-id", required=True)
    yanit.add_argument("--metin", required=True)

    kapat = alt.add_parser("kapat", help="Talebi kapat")
    kapat.add_argument("--tenant-id", required=True)
    kapat.add_argument("--talep-id", required=True)

    alt.add_parser("odeme-listele", help="Tüm firmaların bekleyen havale/EFT bildirimlerini listele")

    onayla = alt.add_parser("odeme-onayla", help="Ödeme bildirimini onayla; firmanın paketini aktif et")
    onayla.add_argument("id", help="Ödeme bildirimi id")
    onayla.add_argument("--tenant-id", help="Firma id (verilmezse tüm firmalarda aranır)")
    onayla.add_argument("--not", dest="karar_notu", default=None)
    onayla.add_argument(
        "--zorla",
        action="store_true",
        help="Bildirilen tutar paket fiyatından düşükse de onayla (denetim kaydına yazılır)",
    )

    reddet = alt.add_parser("odeme-reddet", help="Ödeme bildirimini reddet; paket değişmez")
    reddet.add_argument("id", help="Ödeme bildirimi id")
    reddet.add_argument("--tenant-id", help="Firma id (verilmezse tüm firmalarda aranır)")
    reddet.add_argument("--not", dest="karar_notu", required=True)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    return asyncio.run(_ana(args))


if __name__ == "__main__":
    raise SystemExit(main())
