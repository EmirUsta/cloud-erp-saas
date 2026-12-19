from __future__ import annotations

from app.modules.destek.models import DestekTalebi


def talep_bildirimi(talep: DestekTalebi, ilk_metin: str) -> tuple[str, str]:
    konu = f"[Destek] Yeni talep ({talep.kategori}, {talep.oncelik})"
    govde = "\n".join(
        [
            f"Talep no: {talep.id}",
            f"Firma no: {talep.tenant_id}",
            f"Konu: {talep.konu}",
            f"Kategori: {talep.kategori}",
            f"Öncelik: {talep.oncelik}",
            f"Sayfa: {talep.sayfa_yolu or '-'}",
            f"Tarayıcı: {talep.tarayici or '-'}",
            "",
            "Mesaj (düz metin):",
            ilk_metin,
        ]
    )
    return konu, govde
