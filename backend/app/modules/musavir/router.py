from __future__ import annotations

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session, get_sessionmaker
from app.core.email import safe_send
from app.core import ratelimit
from app.core.oturum import (
    MUSAVIR,
    OturumHatasi,
    OturumYarisi,
    cerez_sil,
    cerez_yaz,
    csrf_cerezi_yaz,
    csrf_dogrula,
    oturum_ac,
    oturum_kapat,
    oturum_yenile,
    tumunu_kapat,
    yenileme_yarisi_yaniti,
)
from app.core.ratelimit import GovdeSinirliRota, enforce
from app.core.authz import yalniz_roller
from app.core.deps import Principal, bearer, get_principal, get_tenant_session
from app.core.roller import MUHASEBE, YONETICI
from app.modules.denetim import kimlik as denetim_kimlik
from app.modules.denetim import service as denetim_service
from app.modules.denetim.schemas import MusavirDenetimListe, MusavirDenetimSatir
from app.modules.identity import baglam, email_tokens, mfa_service
from app.modules.identity.mfa_schemas import (
    GirisYaniti,
    MfaEtkinlestirOut,
    MfaGirisDogrula,
    MfaKapat,
    MfaKod,
    MfaKurulumOut,
    MfaParola,
)
from app.modules.musavir import service
from app.modules.musavir.schemas import (
    DavetCreate,
    DavetKabul,
    DavetOlusturOut,
    FirmaMusavirOut,
    FirmaOut,
    MusavirChangePassword,
    MusavirLogin,
    MusavirOut,
    MusavirPasswordResetConfirm,
    MusavirPasswordResetRequest,
    MusavirRegister,
    MusavirVerifyEmailConfirm,
    OzetFirma,
    TenantToken,
)
from app.modules.identity.mfa_schemas import GirisYaniti

MUSAVIR_REFRESH_CEREZ = "erp_m_refresh"
MUSAVIR_CEREZ_YOL = "/api/musavir/auth"
MUSAVIR_CSRF_CEREZ = "erp_m_csrf"
KAYIT_ALINDI_MESAJI = "Kayıt alındı. E-posta adresinize gönderilen bağlantıyla hesabınızı doğrulayın."
DOGRULAMA_YENIDEN_MESAJI = "Hesap varsa ve doğrulanmamışsa doğrulama bağlantısı gönderildi."
DOGRULAMA_IP_DAKIKA_LIMITI = 5
MUSAVIR_LOGIN_HESAP_BUCKET = "musavir_login_hesap"
MUSAVIR_MFA_BUCKET = "mfa_basarisiz"


class MusavirDogrulamaYenidenGonder(BaseModel):
    email: EmailStr


class MusavirErisimYaniti(BaseModel):
    access_token: str
    token_type: str = "bearer"

firma_router = APIRouter(
    prefix="/api/musavir-davet",
    tags=["musavir"],
    dependencies=[yalniz_roller(YONETICI, MUHASEBE)],
)
router = APIRouter(prefix="/api/musavir", tags=["musavir"], route_class=GovdeSinirliRota)


def _http(exc: service.MusavirError) -> HTTPException:
    return HTTPException(exc.status_code, exc.detail)


def _mfa_http(exc: mfa_service.MfaError) -> HTTPException:
    return HTTPException(exc.status_code, exc.detail)


def _hata_yaniti(exc: service.MusavirError) -> JSONResponse:
    icerik: dict[str, str] = {"detail": exc.detail}
    if exc.kod is not None:
        icerik["kod"] = exc.kod
    return JSONResponse(status_code=exc.status_code, content=icerik)


def _erisim_yaniti(erisim: str, refresh: str) -> JSONResponse:
    yanit = JSONResponse(content=MusavirErisimYaniti(access_token=erisim).model_dump())
    cerez_yaz(yanit, refresh, ad=MUSAVIR_REFRESH_CEREZ, yol=MUSAVIR_CEREZ_YOL)
    return yanit


def _ip(request: Request) -> str:
    return ratelimit.client_ip(request)


async def get_musavir_id(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> uuid.UUID:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        return await service.canli_musavir_id(creds.credentials)
    except service.MusavirError as exc:
        raise _http(exc)


@firma_router.post("", response_model=DavetOlusturOut, status_code=201)
async def davet_gonder(
    request: Request,
    body: DavetCreate,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> DavetOlusturOut:
    await enforce(request, "davet", get_settings().rate_limit_davet_per_min)
    try:
        link, kod = await service.davet_et(
            session, principal.tenant_id, principal.user_id, body.email
        )
    except service.MusavirError as exc:
        raise _http(exc)
    base = FirmaMusavirOut.model_validate(link, from_attributes=True)
    return DavetOlusturOut(**base.model_dump(), kod=kod, kod_son_kullanma=link.kod_son_kullanma)


@firma_router.get("", response_model=list[FirmaMusavirOut])
async def firma_musavirleri(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> list[FirmaMusavirOut]:
    links = await service.firma_musavirleri(session, principal.tenant_id)
    adlar = await service.firma_musavir_adlari(session, principal.tenant_id)
    out = []
    for x in links:
        item = FirmaMusavirOut.model_validate(x, from_attributes=True)
        item.musavir_ad = adlar.get(x.musavir_id) if x.musavir_id is not None else None
        out.append(item)
    return out


@firma_router.delete("/{link_id}", status_code=204)
async def erisim_iptal(
    link_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session, scope="function"),
) -> None:
    try:
        await service.erisim_iptal(session, principal.tenant_id, link_id)
    except service.MusavirError as exc:
        raise _http(exc)


@router.post("/auth/register", status_code=201)
async def register(
    request: Request,
    body: MusavirRegister,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> dict[str, str]:
    await enforce(request, "musavir_register", get_settings().rate_limit_register_per_min)
    try:
        mesaj = await service.register(session, body.email, body.password, body.ad)
    except service.MusavirError as exc:
        raise _http(exc)
    if await ratelimit.hedef_adres_izni(body.email):
        background.add_task(safe_send, *mesaj)
    return {"mesaj": KAYIT_ALINDI_MESAJI}


@router.post("/auth/login", response_model=GirisYaniti, response_model_exclude_unset=True)
async def login(
    request: Request,
    response: Response,
    body: MusavirLogin,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> GirisYaniti | JSONResponse:
    await enforce(request, "musavir_login", get_settings().rate_limit_login_per_min, body.email)
    await ratelimit.hesap_gecikme_kontrol(MUSAVIR_LOGIN_HESAP_BUCKET, body.email)
    musavir_id = await denetim_kimlik.musavir_id_bul(body.email)
    try:
        musavir, mfa_token = await service.login(session, body.email, body.password)
    except service.MusavirError as exc:
        if exc.status_code == 401:
            await ratelimit.hesap_basarisiz_kaydet(MUSAVIR_LOGIN_HESAP_BUCKET, body.email)
        await denetim_kimlik.musavir_olayi_yaz(request, musavir_id, "giris_basarisiz", exc.status_code)
        return _hata_yaniti(exc)
    await ratelimit.hesap_basarisiz_sifirla(MUSAVIR_LOGIN_HESAP_BUCKET, body.email)
    if mfa_token is not None:
        await denetim_kimlik.musavir_olayi_yaz(request, musavir.id, "giris_2fa_istendi")
        return GirisYaniti(mfa_required=True, mfa_token=mfa_token)
    refresh = await oturum_ac(
        session,
        sahip_tur=MUSAVIR,
        sahip_id=musavir.id,
        tenant_id=None,
        ip=_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    cerez_yaz(response, refresh, ad=MUSAVIR_REFRESH_CEREZ, yol=MUSAVIR_CEREZ_YOL)
    csrf_cerezi_yaz(response, ad=MUSAVIR_CSRF_CEREZ)
    await denetim_kimlik.musavir_olayi_yaz(request, musavir.id, "giris_basarili")
    return GirisYaniti(access_token=service.issue_access_token(musavir.id, musavir.token_version), token_type="bearer")


@router.post("/auth/login/2fa", response_model=MusavirErisimYaniti)
async def login_2fa(
    request: Request,
    response: Response,
    body: MfaGirisDogrula,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> MusavirErisimYaniti:
    limit = get_settings().rate_limit_login_per_min
    await enforce(request, "mfa_login_ip", limit)
    istek: mfa_service.MfaIstek | None = None
    try:
        istek = mfa_service.mfa_token_coz(body.mfa_token)
        if istek.tur != mfa_service.TUR_MUSAVIR:
            raise mfa_service.MfaError(401, "Invalid MFA token")
        hesap = f"{istek.tur}|{istek.sub}"
        await enforce(request, "mfa_login", limit, hesap)
        await enforce(request, "mfa_login_hesap", ratelimit.HESAP_LOGIN_PER_MIN, hesap, ip_bagimsiz=True)
        await ratelimit.deneme_al(
            MUSAVIR_MFA_BUCKET, hesap, ratelimit.MFA_BASARISIZ_LIMITI, window_seconds=ratelimit.MFA_BASARISIZ_PENCERE_SANIYE
        )
        _, row = await mfa_service.giris_dogrula(session, body.mfa_token, body.kod)
        await ratelimit.sifirla(
            MUSAVIR_MFA_BUCKET, hesap, window_seconds=ratelimit.MFA_BASARISIZ_PENCERE_SANIYE
        )
    except mfa_service.MfaError as exc:
        if istek is not None and istek.tur == mfa_service.TUR_MUSAVIR:
            await denetim_kimlik.musavir_olayi_yaz(request, istek.sub, "giris_2fa_basarisiz", exc.status_code)
        raise _mfa_http(exc)
    olay = "kurtarma_kodu_giris" if denetim_kimlik.kurtarma_kodu_mu(body.kod) else "giris_2fa_basarili"
    await denetim_kimlik.musavir_olayi_yaz(request, row.id, olay)
    await baglam.musavir_baglami(session, row.id)
    refresh = await oturum_ac(
        session,
        sahip_tur=MUSAVIR,
        sahip_id=row.id,
        tenant_id=None,
        ip=_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    cerez_yaz(response, refresh, ad=MUSAVIR_REFRESH_CEREZ, yol=MUSAVIR_CEREZ_YOL)
    csrf_cerezi_yaz(response, ad=MUSAVIR_CSRF_CEREZ)
    return MusavirErisimYaniti(access_token=service.issue_access_token(row.id, row.token_version))


@router.post("/auth/2fa/kurulum", response_model=MfaKurulumOut)
async def mfa_kurulum(
    request: Request,
    body: MfaParola,
    musavir_id: uuid.UUID = Depends(get_musavir_id),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> MfaKurulumOut:
    await enforce(request, "mfa_yonetim", get_settings().rate_limit_login_per_min, str(musavir_id))
    try:
        row = await mfa_service.ozne_getir(session, mfa_service.TUR_MUSAVIR, musavir_id)
        secret, uri = await mfa_service.kurulum(session, mfa_service.TUR_MUSAVIR, row, body.parola)
    except mfa_service.MfaError as exc:
        await denetim_kimlik.musavir_olayi_yaz(request, musavir_id, "2fa_kurulum", exc.status_code)
        raise _mfa_http(exc)
    await denetim_kimlik.musavir_olayi_yaz(request, musavir_id, "2fa_kurulum")
    return MfaKurulumOut(secret=secret, otpauth_uri=uri)


@router.post("/auth/2fa/etkinlestir", response_model=MfaEtkinlestirOut)
async def mfa_etkinlestir(
    request: Request,
    body: MfaKod,
    musavir_id: uuid.UUID = Depends(get_musavir_id),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> MfaEtkinlestirOut:
    await enforce(request, "mfa_yonetim", get_settings().rate_limit_login_per_min, str(musavir_id))
    try:
        row = await mfa_service.ozne_getir(session, mfa_service.TUR_MUSAVIR, musavir_id)
        kodlar = await mfa_service.etkinlestir(session, mfa_service.TUR_MUSAVIR, row, body.kod)
    except mfa_service.MfaError as exc:
        await denetim_kimlik.musavir_olayi_yaz(request, musavir_id, "2fa_etkinlestir", exc.status_code)
        raise _mfa_http(exc)
    await denetim_kimlik.musavir_olayi_yaz(request, musavir_id, "2fa_etkinlestir")
    return MfaEtkinlestirOut(kurtarma_kodlari=kodlar)


@router.post("/auth/2fa/kapat", status_code=204)
async def mfa_kapat(
    request: Request,
    body: MfaKapat,
    musavir_id: uuid.UUID = Depends(get_musavir_id),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> Response:
    await enforce(request, "mfa_yonetim", get_settings().rate_limit_login_per_min, str(musavir_id))
    try:
        row = await mfa_service.ozne_getir(session, mfa_service.TUR_MUSAVIR, musavir_id)
        await mfa_service.kapat(session, mfa_service.TUR_MUSAVIR, row, body.parola, body.kod)
    except mfa_service.MfaError as exc:
        await denetim_kimlik.musavir_olayi_yaz(request, musavir_id, "2fa_kapat", exc.status_code)
        raise _mfa_http(exc)
    await denetim_kimlik.musavir_olayi_yaz(request, musavir_id, "2fa_kapat")
    return Response(status_code=204)


@router.post("/auth/refresh")
async def refresh(request: Request) -> JSONResponse:
    await enforce(request, "musavir_refresh", get_settings().rate_limit_login_per_min)
    csrf_dogrula(request, ad=MUSAVIR_CSRF_CEREZ)
    eski = request.cookies.get(MUSAVIR_REFRESH_CEREZ)
    if eski is None:
        yanit = _hata_yaniti(service.MusavirError(401, "Invalid refresh token"))
        cerez_sil(yanit, ad=MUSAVIR_REFRESH_CEREZ, yol=MUSAVIR_CEREZ_YOL)
        return yanit
    async with get_sessionmaker()() as session:
        async with session.begin():
            try:
                yeni, oturum = await oturum_yenile(session, eski)
            except OturumYarisi:
                return yenileme_yarisi_yaniti()
            except OturumHatasi:
                yanit = _hata_yaniti(service.MusavirError(401, "Invalid refresh token"))
                cerez_sil(yanit, ad=MUSAVIR_REFRESH_CEREZ, yol=MUSAVIR_CEREZ_YOL)
                return yanit
            try:
                erisim = await service.erisim_yenile(session, oturum.sahip_id)
            except service.MusavirError as exc:
                yanit = _hata_yaniti(exc)
                cerez_sil(yanit, ad=MUSAVIR_REFRESH_CEREZ, yol=MUSAVIR_CEREZ_YOL)
                return yanit
            return _erisim_yaniti(erisim, yeni)


@router.post("/auth/logout", status_code=204)
async def logout(
    request: Request, session: AsyncSession = Depends(get_session, scope="function")
) -> Response:
    csrf_dogrula(request, ad=MUSAVIR_CSRF_CEREZ)
    eski = request.cookies.get(MUSAVIR_REFRESH_CEREZ)
    if eski is not None:
        await oturum_kapat(session, eski)
    yanit = Response(status_code=204)
    cerez_sil(yanit, ad=MUSAVIR_REFRESH_CEREZ, yol=MUSAVIR_CEREZ_YOL)
    return yanit


@router.get("/me", response_model=MusavirOut)
async def me(
    musavir_id: uuid.UUID = Depends(get_musavir_id), session: AsyncSession = Depends(get_session, scope="function")
) -> MusavirOut:
    try:
        m = await service.get_musavir(session, musavir_id)
    except service.MusavirError as exc:
        raise _http(exc)
    return MusavirOut(
        id=m.id,
        email=m.email,
        ad=m.ad,
        email_verified=m.email_verified_at is not None,
        iki_asamali_aktif=m.totp_aktif,
    )


@router.post("/davetler/kabul", status_code=204)
async def davet_kabul(
    request: Request,
    body: DavetKabul,
    musavir_id: uuid.UUID = Depends(get_musavir_id),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> Response:
    await enforce(request, "davet_kabul", get_settings().rate_limit_davet_per_min, str(musavir_id))
    tenant_id = await denetim_kimlik.davet_firma_bul(session, service.hash_kod(body.kod))
    try:
        await service.davet_kabul(session, musavir_id, body.kod)
    except service.MusavirError as exc:
        raise _http(exc)
    if tenant_id is not None:
        await denetim_kimlik.firma_olayi_yaz(
            request, tenant_id, "musavir_davet_kabul", musavir_id=musavir_id, durum_kodu=204
        )
    return Response(status_code=204)


@router.post("/auth/logout-all", status_code=204)
async def logout_all(
    request: Request,
    musavir_id: uuid.UUID = Depends(get_musavir_id), session: AsyncSession = Depends(get_session, scope="function")
) -> Response:
    await service.logout_all(session, musavir_id)
    await tumunu_kapat(session, MUSAVIR, musavir_id)
    await denetim_kimlik.musavir_olayi_yaz(request, musavir_id, "oturum_kapatma", 204)
    yanit = Response(status_code=204)
    cerez_sil(yanit, ad=MUSAVIR_REFRESH_CEREZ, yol=MUSAVIR_CEREZ_YOL)
    return yanit


@router.post("/auth/password-reset/request", status_code=202)
async def password_reset_request(
    request: Request,
    body: MusavirPasswordResetRequest,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> dict:
    await enforce(request, "musavir_pwreset", get_settings().rate_limit_email_per_min, body.email)
    if await ratelimit.hedef_adres_izni(body.email):
        issued = await service.request_password_reset(session, body.email)
        if issued is not None:
            background.add_task(safe_send, *email_tokens.reset_message(*issued, prefix="/musavir"))
            musavir_id = await denetim_kimlik.musavir_id_bul(body.email)
            await denetim_kimlik.musavir_olayi_yaz(request, musavir_id, "parola_sifirlama_talebi", 202)
    return {"detail": "If the account exists, a reset email has been sent"}


@router.post("/auth/password-reset/confirm", status_code=204)
async def password_reset_confirm(
    request: Request,
    body: MusavirPasswordResetConfirm,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> Response:
    await enforce(request, "musavir_pwreset_confirm", get_settings().rate_limit_login_per_min)
    try:
        await service.confirm_password_reset(session, body.token, body.new_password)
    except service.MusavirError as exc:
        raise _http(exc)
    sifirlanan = await denetim_kimlik.musavir_baglam_id(session)
    if sifirlanan is not None:
        await tumunu_kapat(session, MUSAVIR, sifirlanan)
    await denetim_kimlik.musavir_olayi_yaz(
        request, sifirlanan, "parola_sifirlama_onay", 204
    )
    return Response(status_code=204)


@router.post("/auth/verify-email/request", status_code=202)
async def verify_email_request(
    request: Request,
    background: BackgroundTasks,
    musavir_id: uuid.UUID = Depends(get_musavir_id),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> dict:
    await enforce(request, "musavir_verify_req", get_settings().rate_limit_email_per_min, str(musavir_id))
    try:
        issued = await service.request_verification(session, musavir_id)
    except service.MusavirError as exc:
        raise _http(exc)
    if issued is not None:
        background.add_task(safe_send, *email_tokens.verify_message(*issued, prefix="/musavir"))
    return {"detail": "Verification email sent if the address is not yet verified"}


@router.post("/auth/dogrulama-yeniden-gonder", status_code=202)
async def dogrulama_yeniden_gonder(
    request: Request,
    body: MusavirDogrulamaYenidenGonder,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> dict:
    await enforce(request, "musavir_dogrulama_yeniden_ip", DOGRULAMA_IP_DAKIKA_LIMITI)
    if await ratelimit.hedef_adres_izni(body.email):
        issued = await service.yeniden_dogrulama_talebi(session, body.email)
        if issued is not None:
            background.add_task(safe_send, *email_tokens.verify_message(*issued, prefix="/musavir"))
    return {"mesaj": DOGRULAMA_YENIDEN_MESAJI}


@router.post("/auth/verify-email/confirm", status_code=204)
async def verify_email_confirm(
    request: Request,
    body: MusavirVerifyEmailConfirm,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> Response:
    await enforce(request, "musavir_verify_confirm", get_settings().rate_limit_login_per_min)
    try:
        await service.confirm_verification(session, body.token)
    except service.MusavirError as exc:
        raise _http(exc)
    await denetim_kimlik.musavir_olayi_yaz(
        request, await denetim_kimlik.musavir_baglam_id(session), "eposta_dogrulama_onay", 204
    )
    return Response(status_code=204)


@router.post("/auth/change-password", response_model=MusavirErisimYaniti)
async def change_password(
    request: Request,
    response: Response,
    body: MusavirChangePassword,
    musavir_id: uuid.UUID = Depends(get_musavir_id),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> MusavirErisimYaniti:
    await enforce(request, "musavir_chpw", get_settings().rate_limit_login_per_min, str(musavir_id))
    try:
        erisim = await service.change_password(session, musavir_id, body.old_password, body.new_password)
    except service.MusavirError as exc:
        await denetim_kimlik.musavir_olayi_yaz(request, musavir_id, "parola_degisimi", exc.status_code)
        raise _http(exc)
    await tumunu_kapat(session, MUSAVIR, musavir_id)
    refresh = await oturum_ac(
        session,
        sahip_tur=MUSAVIR,
        sahip_id=musavir_id,
        tenant_id=None,
        ip=_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    cerez_yaz(response, refresh, ad=MUSAVIR_REFRESH_CEREZ, yol=MUSAVIR_CEREZ_YOL)
    await denetim_kimlik.musavir_olayi_yaz(request, musavir_id, "parola_degisimi")
    return MusavirErisimYaniti(access_token=erisim)


@router.get("/firmalar", response_model=list[FirmaOut])
async def firmalar(
    musavir_id: uuid.UUID = Depends(get_musavir_id),
    session: AsyncSession = Depends(get_session, scope="function"),
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[FirmaOut]:
    tenants = await service.aktif_firmalar(session, musavir_id, limit=limit, offset=offset)
    return [FirmaOut(tenant_id=t.id, ad=t.name, slug=t.slug) for t in tenants]


@router.post("/firmalar/{tenant_id}/token", response_model=TenantToken)
async def firma_token(
    tenant_id: uuid.UUID,
    musavir_id: uuid.UUID = Depends(get_musavir_id),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> TenantToken:
    try:
        return await service.tenant_token(session, musavir_id, tenant_id)
    except service.MusavirError as exc:
        raise _http(exc)


@router.get("/ozet", response_model=list[OzetFirma])
async def ozet(
    musavir_id: uuid.UUID = Depends(get_musavir_id),
    session: AsyncSession = Depends(get_session, scope="function"),
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[OzetFirma]:
    return await service.ozet(session, musavir_id, limit=limit, offset=offset)


@router.get("/denetim", response_model=MusavirDenetimListe)
async def denetim_kayitlari(
    sayfa: int = Query(default=1, ge=1, le=100_000),
    boyut: int = Query(
        default=denetim_service.SAYFA_BOYUTU_VARSAYILAN, ge=1, le=denetim_service.SAYFA_BOYUTU_MAX
    ),
    musavir_id: uuid.UUID = Depends(get_musavir_id),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> MusavirDenetimListe:
    satirlar, toplam = await denetim_service.musavir_listele(session, musavir_id, sayfa, boyut)
    items = []
    for kayit in satirlar:
        satir = MusavirDenetimSatir.model_validate(kayit, from_attributes=True)
        items.append(
            satir.model_copy(
                update={"zaman_metin": satir.zaman.astimezone(denetim_service.TR_SAATI).strftime("%d.%m.%Y %H:%M:%S")}
            )
        )
    return MusavirDenetimListe(items=items, toplam=toplam, sayfa=sayfa, boyut=boyut)
