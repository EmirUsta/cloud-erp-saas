from __future__ import annotations

import shutil
import subprocess
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

import app.core.email as email_mod
from app.core import ratelimit
from app.core.config import Settings, get_settings
from app.core.email import DisabledEmailSender, EkDosya, SmtpEmailSender
from app.core.kuyruk import bir_tur_calistir
from app.modules.fatura_belge.pdf import PDF_MIME
from app.modules.fatura_belge.sayi_yazi import para_yazi, tam_sayi_yazi
from app.modules.fatura_belge.schemas import GonderIn

PROFIL = {
    "unvan": "Çağrı Ölçü Ticaret A.Ş.",
    "vkn": "1234567890",
    "vergi_dairesi": "Kadıköy",
    "adres": "Bağdat Caddesi No: 12",
    "il": "İstanbul",
    "ilce": "Kadıköy",
    "posta_kodu": "34700",
    "email": "muhasebe@cagri-olcu.example.com",
}
SATIRLAR = [
    {"miktar": "3", "birim_fiyat": "100", "kdv_orani": 20, "birim": "adet", "aciklama": "Danışmanlık"},
    {
        "miktar": "1",
        "birim_fiyat": "200",
        "kdv_orani": 20,
        "birim": "adet",
        "aciklama": "Yapım işi",
        "tevkifat_pay": 5,
        "tevkifat_payda": 10,
        "tevkifat_kodu": "604",
    },
]
ALICI_UNVAN = "Gül & Şirin İnşaat Ltd. Şti."
ALICI_EMAIL = "fatura@gulsirin.example.com"


class FakeSender:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[str, str, str, list[EkDosya]]] = []

    async def send(self, to: str, subject: str, body_text: str, ekler=()) -> None:
        if not ekler:
            return
        if self.fail:
            raise RuntimeError("smtp down")
        self.calls.append((to, subject, body_text, list(ekler)))


async def _isleri_bosalt() -> None:
    while await bir_tur_calistir(limit=100):
        pass


@pytest_asyncio.fixture
async def sender(monkeypatch) -> FakeSender:
    fake = FakeSender()
    monkeypatch.setattr(email_mod, "_sender", fake)
    ratelimit.reset_memory()
    await _isleri_bosalt()
    fake.calls.clear()
    return fake


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _pdftotext(pdf: bytes, tmp_path: Path) -> str:
    yol = tmp_path / f"{uuid.uuid4().hex}.pdf"
    yol.write_bytes(pdf)
    sonuc = subprocess.run(
        ["pdftotext", "-layout", str(yol), "-"], capture_output=True, text=True, check=True
    )
    return sonuc.stdout


needs_pdftotext = pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext yok")


async def _profil(client: AsyncClient, t: dict) -> None:
    r = await client.put("/api/efatura/firma-profili", json=PROFIL, headers=t["headers"])
    assert r.status_code == 200, r.text


async def _cari(client: AsyncClient, t: dict, unvan: str = ALICI_UNVAN, email: str | None = ALICI_EMAIL) -> str:
    govde = {"unvan": unvan, "vergi_no": "9876543217", "tip": "musteri", "vergi_dairesi": "Beşiktaş"}
    if email is not None:
        govde["email"] = email
    r = await client.post("/api/cari", json=govde, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _fatura(
    client: AsyncClient,
    t: dict,
    cari_id: str,
    *,
    tip: str = "satis",
    satirlar: list[dict] | None = None,
    onayla: bool = True,
    **ek,
) -> str:
    r = await client.post(
        "/api/fatura",
        json={"tip": tip, "cari_id": cari_id, "satirlar": satirlar or SATIRLAR, **ek},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    if onayla:
        r = await client.post(f"/api/fatura/{fid}/onayla", headers=t["headers"])
        assert r.status_code == 200, r.text
    return fid


async def _kullanici(client: AsyncClient, t: dict, rol: str) -> dict:
    email = f"{rol}-{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post("/api/kullanicilar/davet", json={"email": email, "rol": rol}, headers=t["headers"])
    assert r.status_code == 201, r.text
    kod = r.json()["kod"]
    r = await client.post("/api/auth/davet-kabul", json={"kod": kod, "ad": "Davetli", "parola": "supersecret1"})
    assert r.status_code == 201, r.text
    dogrula = await client.post("/api/dev/eposta-dogrula", json={"email": email})
    assert dogrula.status_code == 204, dogrula.text
    login = await client.post(
        "/api/auth/login", json={"tenant_slug": t["slug"], "email": email, "password": "supersecret1"}
    )
    assert login.status_code == 200, login.text
    return {"headers": _h(login.json()["access_token"])}


@pytest.mark.parametrize(
    ("tutar", "beklenen"),
    [
        ("1234.56", "Bin İki Yüz Otuz Dört Türk Lirası Elli Altı Kuruş"),
        ("1000", "Bin Türk Lirası"),
        ("2000", "İki Bin Türk Lirası"),
        ("1000000", "Bir Milyon Türk Lirası"),
        ("1001000.01", "Bir Milyon Bin Türk Lirası Bir Kuruş"),
        ("2000000", "İki Milyon Türk Lirası"),
        ("1000000000", "Bir Milyar Türk Lirası"),
        ("0", "Sıfır Türk Lirası"),
        ("0.5", "Sıfır Türk Lirası Elli Kuruş"),
        ("21000.10", "Yirmi Bir Bin Türk Lirası On Kuruş"),
        ("100.99", "Yüz Türk Lirası Doksan Dokuz Kuruş"),
        ("999999.99", "Dokuz Yüz Doksan Dokuz Bin Dokuz Yüz Doksan Dokuz Türk Lirası Doksan Dokuz Kuruş"),
        ("-12.30", "Eksi On İki Türk Lirası Otuz Kuruş"),
        ("1.005", "Bir Türk Lirası Bir Kuruş"),
    ],
)
def test_sayi_yazi_turkce(tutar: str, beklenen: str) -> None:
    assert para_yazi(Decimal(tutar)) == beklenen


def test_tam_sayi_yazi_birler_ve_binler() -> None:
    assert tam_sayi_yazi(1) == "Bir"
    assert tam_sayi_yazi(1000) == "Bin"
    assert tam_sayi_yazi(1100) == "Bin Yüz"
    assert tam_sayi_yazi(1_000_001) == "Bir Milyon Bir"
    assert tam_sayi_yazi(10_000) == "On Bin"


async def test_pdf_imzasi_ve_icerik_disposition(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("fb-pdf")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t))

    r = await client.get(f"/api/fatura/{fid}/pdf", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == PDF_MIME
    assert r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"].startswith("attachment; filename=\"fatura-")
    assert len(r.content) > 2000


@needs_pdftotext
async def test_pdf_metni_turkce_karakter_ve_tutar_yazisi(client: AsyncClient, make_tenant, tmp_path) -> None:
    t = await make_tenant("fb-metin")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t))

    r = await client.get(f"/api/fatura/{fid}/pdf", headers=t["headers"])
    metin = _pdftotext(r.content, tmp_path)
    assert "Çağrı Ölçü Ticaret A.Ş." in metin
    assert "Gül & Şirin İnşaat Ltd. Şti." in metin
    assert "Kadıköy" in metin
    assert "Danışmanlık" in metin
    assert "Yalnız: Beş Yüz Seksen Türk Lirası" in metin
    assert "Bu belge bilgi amaçlıdır" in metin
    assert "resmî e-Fatura/e-Arşiv görüntüsü entegratör tarafından üretilir" in metin
    assert "KDV Tevkifatı" in metin
    assert "5/10 (604)" in metin


@needs_pdftotext
async def test_dovizli_fatura_kur_ve_tl_karsiligi(client: AsyncClient, make_tenant, tmp_path) -> None:
    t = await make_tenant("fb-doviz")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t), para_birimi="USD", kur="32.5")

    r = await client.get(f"/api/fatura/{fid}/pdf", headers=t["headers"])
    assert r.status_code == 200, r.text
    metin = _pdftotext(r.content, tmp_path)
    assert "Kur: 1 USD = 32,500000 TL" in metin
    assert "Matrah (TL)" in metin
    assert "Genel Toplam (TL)" in metin
    assert "Yalnız: On Sekiz Bin Sekiz Yüz Elli Türk Lirası" in metin


def _acik_gri_piksel(pdf: bytes, tmp_path: Path) -> int:
    Image = pytest.importorskip("PIL.Image")
    yol = tmp_path / f"{uuid.uuid4().hex}.pdf"
    yol.write_bytes(pdf)
    prefix = tmp_path / uuid.uuid4().hex
    subprocess.run(
        ["pdftoppm", "-r", "40", "-gray", "-png", "-singlefile", str(yol), str(prefix)],
        check=True,
        capture_output=True,
    )
    goruntu = Image.open(f"{prefix}.png").convert("L")
    return sum(1 for deger in goruntu.tobytes() if 200 <= deger <= 216)


@pytest.mark.skipif(shutil.which("pdftoppm") is None, reason="pdftoppm yok")
async def test_taslak_pdf_filigrani(client: AsyncClient, make_tenant, tmp_path) -> None:
    t = await make_tenant("fb-taslak")
    await _profil(client, t)
    cari = await _cari(client, t)
    taslak_id = await _fatura(client, t, cari, onayla=False)
    onayli_id = await _fatura(client, t, cari)

    taslak = await client.get(f"/api/fatura/{taslak_id}/pdf", headers=t["headers"])
    onayli = await client.get(f"/api/fatura/{onayli_id}/pdf", headers=t["headers"])
    assert taslak.status_code == 200, taslak.text
    assert onayli.status_code == 200, onayli.text
    assert taslak.content.startswith(b"%PDF")
    assert _acik_gri_piksel(taslak.content, tmp_path) > _acik_gri_piksel(onayli.content, tmp_path) + 2000


async def test_profil_yoksa_pdf_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("fb-profil")
    fid = await _fatura(client, t, await _cari(client, t))
    r = await client.get(f"/api/fatura/{fid}/pdf", headers=t["headers"])
    assert r.status_code == 422, r.text


async def test_alis_faturasinda_stopaj_pdf(client: AsyncClient, make_tenant, tmp_path) -> None:
    t = await make_tenant("fb-stopaj")
    await _profil(client, t)
    satirlar = [{"miktar": "1", "birim_fiyat": "1000", "kdv_orani": 20, "stopaj_turu": "serbest_meslek"}]
    fid = await _fatura(client, t, await _cari(client, t), tip="alis", satirlar=satirlar)
    r = await client.get(f"/api/fatura/{fid}/pdf", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.content.startswith(b"%PDF")


async def test_gonder_pdf_ekli_ve_kayit(client: AsyncClient, make_tenant, sender: FakeSender) -> None:
    t = await make_tenant("fb-gonder")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t))

    r = await client.post(f"/api/fatura/{fid}/gonder", json={}, headers=t["headers"])
    assert r.status_code == 201, r.text
    kayit = r.json()
    assert kayit["durum"] == "kuyrukta"
    assert kayit["alici"] == ALICI_EMAIL
    assert kayit["hata"] is None
    assert kayit["ek_adi"].endswith(".pdf")
    assert kayit["ek_boyutu"] > 2000
    assert sender.calls == []

    await _isleri_bosalt()
    assert len(sender.calls) == 1
    to, konu, govde, ekler = sender.calls[0]
    assert to == ALICI_EMAIL
    assert "Satış Faturası" in konu
    assert len(ekler) == 1
    assert ekler[0].mime == PDF_MIME
    assert ekler[0].icerik.startswith(b"%PDF")
    assert ekler[0].ad == kayit["ek_adi"]
    assert len(ekler[0].icerik) == kayit["ek_boyutu"]

    liste = await client.get(f"/api/fatura/{fid}/gonderimler", headers=t["headers"])
    assert liste.status_code == 200, liste.text
    assert [k["id"] for k in liste.json()] == [kayit["id"]]
    assert liste.json()[0]["durum"] == "gonderildi"


async def test_gonder_alici_ve_konu_girilebilir(client: AsyncClient, make_tenant, sender: FakeSender) -> None:
    t = await make_tenant("fb-alici")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t))
    r = await client.post(
        f"/api/fatura/{fid}/gonder",
        json={"alici_email": "baska@example.com", "konu": "Faturanız", "mesaj": "İyi günler"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    await _isleri_bosalt()
    assert sender.calls[0][0] == "baska@example.com"
    assert sender.calls[0][1] == "Faturanız"
    assert sender.calls[0][2] == "İyi günler"


async def test_cari_emaili_yoksa_alici_zorunlu(client: AsyncClient, make_tenant, sender: FakeSender) -> None:
    t = await make_tenant("fb-yokmail")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t, email=None))
    r = await client.post(f"/api/fatura/{fid}/gonder", json={}, headers=t["headers"])
    assert r.status_code == 422, r.text
    assert sender.calls == []


@pytest.mark.parametrize(
    "govde",
    [
        {"konu": "Merhaba\r\nBcc: saldirgan@example.com"},
        {"konu": "Merhaba\nBcc: saldirgan@example.com"},
        {"alici_email": "a@example.com\r\nBcc: saldirgan@example.com"},
        {"alici_email": "gecersiz-adres"},
    ],
)
async def test_baslik_enjeksiyonu_reddedilir(
    client: AsyncClient, make_tenant, sender: FakeSender, govde: dict
) -> None:
    t = await make_tenant("fb-enj")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t))
    r = await client.post(f"/api/fatura/{fid}/gonder", json=govde, headers=t["headers"])
    assert r.status_code == 422, r.text
    assert sender.calls == []


def test_gonder_in_satir_sonu_schema_seviyesinde_reddedilir() -> None:
    with pytest.raises(ValueError):
        GonderIn(konu="a\rb")


async def test_taslak_gonderilemez(client: AsyncClient, make_tenant, sender: FakeSender) -> None:
    t = await make_tenant("fb-taslak-g")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t), onayla=False)
    r = await client.post(f"/api/fatura/{fid}/gonder", json={}, headers=t["headers"])
    assert r.status_code == 409, r.text
    assert sender.calls == []


async def test_eposta_basarisiz_is_yeniden_denenir(
    client: AsyncClient, make_tenant, monkeypatch
) -> None:
    t = await make_tenant("fb-hata")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t))
    monkeypatch.setattr(email_mod, "_sender", FakeSender(fail=True))
    r = await client.post(f"/api/fatura/{fid}/gonder", json={}, headers=t["headers"])
    assert r.status_code == 201, r.text
    assert r.json()["durum"] == "kuyrukta"
    await _isleri_bosalt()
    liste = await client.get(f"/api/fatura/{fid}/gonderimler", headers=t["headers"])
    assert liste.json()[0]["durum"] == "kuyrukta"
    assert liste.json()[0]["hata"] == "smtp down"


async def test_devre_disi_eposta_hata_olarak_kaydedilir(
    client: AsyncClient, make_tenant, monkeypatch
) -> None:
    t = await make_tenant("fb-disabled")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t))
    monkeypatch.setattr(email_mod, "_sender", DisabledEmailSender())
    r = await client.post(f"/api/fatura/{fid}/gonder", json={}, headers=t["headers"])
    assert r.status_code == 201, r.text
    assert r.json()["durum"] == "hata"
    assert r.json()["hata"] == "E-posta servisi yapılandırılmamış"


async def test_gonder_rate_limit_dakikada_10(client: AsyncClient, make_tenant, sender: FakeSender, monkeypatch) -> None:
    t = await make_tenant("fb-rl")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t))
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    ratelimit.reset_memory()
    try:
        for _ in range(10):
            r = await client.post(f"/api/fatura/{fid}/gonder", json={}, headers=t["headers"])
            assert r.status_code == 201, r.text
        r = await client.post(f"/api/fatura/{fid}/gonder", json={}, headers=t["headers"])
        assert r.status_code == 429
        assert "Retry-After" in r.headers
    finally:
        monkeypatch.setattr(get_settings(), "rate_limit_enabled", False)
        ratelimit.reset_memory()
    assert sender.calls == []
    await _isleri_bosalt()
    assert len(sender.calls) == 10


async def test_salt_okunur_pdf_indirir_gonderemez(
    client: AsyncClient, make_tenant, sender: FakeSender
) -> None:
    t = await make_tenant("fb-salt")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t))
    okuyucu = await _kullanici(client, t, "salt_okunur")

    r = await client.get(f"/api/fatura/{fid}/pdf", headers=okuyucu["headers"])
    assert r.status_code == 200, r.text
    assert r.content.startswith(b"%PDF")

    r = await client.post(f"/api/fatura/{fid}/gonder", json={}, headers=okuyucu["headers"])
    assert r.status_code == 403, r.text
    assert sender.calls == []


async def test_rls_diger_firma_erisemez(client: AsyncClient, make_tenant, sender: FakeSender) -> None:
    a = await make_tenant("fb-rls-a")
    b = await make_tenant("fb-rls-b")
    await _profil(client, a)
    await _profil(client, b)
    fid = await _fatura(client, a, await _cari(client, a))
    r = await client.post(f"/api/fatura/{fid}/gonder", json={}, headers=a["headers"])
    assert r.status_code == 201, r.text
    await _isleri_bosalt()

    assert (await client.get(f"/api/fatura/{fid}/pdf", headers=b["headers"])).status_code == 404
    assert (await client.get(f"/api/fatura/{fid}/gonderimler", headers=b["headers"])).status_code == 404
    assert (await client.post(f"/api/fatura/{fid}/gonder", json={}, headers=b["headers"])).status_code == 404
    assert sender.calls[-1][0] == ALICI_EMAIL
    assert len(sender.calls) == 1


async def test_gonderim_kaydi_append_only(client: AsyncClient, make_tenant, sender: FakeSender) -> None:
    t = await make_tenant("fb-append")
    await _profil(client, t)
    fid = await _fatura(client, t, await _cari(client, t))
    r = await client.post(f"/api/fatura/{fid}/gonder", json={}, headers=t["headers"])
    assert r.status_code == 201, r.text
    kayit_id = r.json()["id"]

    engine = create_async_engine(get_settings().database_url_app, poolclass=NullPool)
    try:
        with pytest.raises(DBAPIError, match="permission denied"):
            async with engine.begin() as c:
                await c.execute(
                    text("UPDATE fatura_gonderimleri SET durum = 'hata' WHERE id = :id"), {"id": kayit_id}
                )
        with pytest.raises(DBAPIError, match="permission denied"):
            async with engine.begin() as c:
                await c.execute(text("DELETE FROM fatura_gonderimleri WHERE id = :id"), {"id": kayit_id})
    finally:
        await engine.dispose()


async def test_smtp_ek_ile_mail(monkeypatch) -> None:
    gonderilen: list = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self, context):
            pass

        def send_message(self, msg):
            gonderilen.append(msg)

    monkeypatch.setattr(email_mod.smtplib, "SMTP", FakeSMTP)
    s = Settings(
        _env_file=None,
        jwt_secret="a" * 40,
        email_backend="smtp",
        smtp_host="smtp.example.com",
        smtp_from="noreply@example.com",
        cerez_secure=True,
        database_url="postgresql+asyncpg://erp_sahip:Xq9vL2mR7tN4kP8w@db:5432/erp",
        database_url_app="postgresql+asyncpg://app_rw:Hk3pZ8sQ2wE6rT1y@db:5432/erp",
        app_db_password="Hk3pZ8sQ2wE6rT1y",
        database_url_worker="postgresql+asyncpg://isci_rw:Mz7bN4cV9xL2qW5e@db:5432/erp",
        isci_db_password="Mz7bN4cV9xL2qW5e",
        redis_url="redis://:parola@redis:6379/0",
    )
    ek = EkDosya(ad="fatura-SAT2026000000001.pdf", icerik=b"%PDF-1.4 test", mime=PDF_MIME)
    await SmtpEmailSender(s).send("x@example.com", "Konu", "govde", ekler=[ek])
    msg = gonderilen[0]
    ekler = list(msg.iter_attachments())
    assert len(ekler) == 1
    assert ekler[0].get_filename() == "fatura-SAT2026000000001.pdf"
    assert ekler[0].get_content_type() == PDF_MIME
    assert ekler[0].get_payload(decode=True) == b"%PDF-1.4 test"
