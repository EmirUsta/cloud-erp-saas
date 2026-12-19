from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Request, Response, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import oturum
from app.core.db import get_session
from app.core.config import get_settings
from app.core.email import safe_send
from app.core.deps import Principal, get_principal, get_tenant_session
from app.core import ratelimit
from app.core.ratelimit import GovdeSinirliRota, client_ip, enforce
from app.modules.denetim import kimlik as denetim_kimlik
from app.modules.identity import email_tokens, kullanici_service, mfa_service, service
from app.modules.identity.kullanici_schemas import DavetKabul, DavetKabulOut
from app.modules.identity.models import User
from app.modules.identity.mfa_schemas import (
    MfaEtkinlestirOut,
    MfaGirisDogrula,
    MfaKapat,
    MfaKod,
    MfaKurulumOut,
    MfaParola,
)
from app.modules.identity.schemas import (
    AccessTokenOut,
    ChangePassword,
    DevEpostaDogrula,
    KayitCevabi,
    LoginRequest,
    MfaGerekliYanit,
    PasswordResetConfirm,
    PasswordResetRequest,
    VerifyEmailConfirm,
    RegisterRequest,
    UserOut,
)

KAYIT_MESAJI = "Kayıt alındı. E-posta adresinize gönderilen bağlantıyla hesabınızı doğrulayın."
DOGRULAMA_YENIDEN_MESAJI = "Hesap varsa ve doğrulanmamışsa doğrulama bağlantısı gönderildi."
DOGRULAMA_IP_DAKIKA_LIMITI = 5
HESAP_LOGIN_BUCKET = "login_hesap"
MFA_BUCKET = "mfa_basarisiz"


class DogrulamaYenidenGonder(BaseModel):
    tenant_slug: str = Field(min_length=1, max_length=100)
    email: EmailStr
GIRIS_YANITI = AccessTokenOut | MfaGerekliYanit

router = APIRouter(prefix="/api/auth", tags=["auth"], route_class=GovdeSinirliRota)
dev_router = APIRouter(prefix="/api/dev", tags=["dev"])


def _http(exc: service.IdentityError) -> HTTPException:
    return HTTPException(exc.status_code, exc.detail)


def _hata_yaniti(exc: service.IdentityError) -> JSONResponse:
    icerik: dict[str, str] = {"detail": exc.detail}
    if exc.kod is not None:
        icerik["kod"] = exc.kod
    return JSONResponse(status_code=exc.status_code, content=icerik)


def _cerezleri_sil(yanit: Response) -> None:
    oturum.cerez_sil(yanit, ad=oturum.CEREZ_AD, yol=oturum.CEREZ_YOL)
    oturum.cerez_sil(yanit, ad=oturum.CSRF_AD, yol=oturum.CSRF_YOL)


def _giris_yaniti(response: Response, sonuc: service.GirisSonucu) -> GIRIS_YANITI:
    if sonuc.mfa_token is not None:
        return MfaGerekliYanit(mfa_token=sonuc.mfa_token)
    oturum.cerez_yaz(response, sonuc.refresh_token or "", ad=oturum.CEREZ_AD, yol=oturum.CEREZ_YOL)
    oturum.csrf_cerezi_yaz(response)
    return AccessTokenOut(access_token=sonuc.access_token or "")



def _mfa_http(exc: mfa_service.MfaError) -> HTTPException:
    return HTTPException(exc.status_code, exc.detail)


async def _kullanici_row(session: AsyncSession, principal: Principal) -> User:
    if principal.kind != "user":
        raise HTTPException(403, "Bu işlem için yetkiniz yok")
    row = await mfa_service.ozne_getir(
        session, mfa_service.TUR_KULLANICI, principal.user_id, principal.tenant_id
    )
    if not isinstance(row, User):
        raise HTTPException(403, "Bu işlem için yetkiniz yok")
    return row


@router.post("/register", response_model=KayitCevabi, status_code=201)
async def register(
    request: Request,
    body: RegisterRequest,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> KayitCevabi:
    await enforce(request, "register", get_settings().rate_limit_register_per_min)
    try:
        user = await service.register_user(session, body)
    except service.IdentityError as exc:
        raise _http(exc)
    izin = await ratelimit.hedef_adres_izni(body.email)
    if user is None:
        if izin:
            background.add_task(safe_send, *service.kayit_bilgilendirme_mesaji(body.email.lower()))
    else:
        raw = await email_tokens.issue(
            session, email_tokens.KIND_USER, user.id, email_tokens.VERIFY_EMAIL
        )
        if izin:
            background.add_task(safe_send, *email_tokens.verify_message(user.email, raw))
    return KayitCevabi(mesaj=KAYIT_MESAJI)


@router.post("/davet-kabul", response_model=DavetKabulOut, status_code=201)
async def davet_kabul(
    request: Request,
    body: DavetKabul,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> DavetKabulOut:
    await enforce(request, "kullanici_davet_kabul", get_settings().rate_limit_davet_per_min)
    try:
        slug, email, raw = await kullanici_service.davet_kabul(session, body.kod, body.ad, body.parola)
    except service.IdentityError as exc:
        raise _http(exc)
    background.add_task(safe_send, *email_tokens.verify_message(email, raw))
    await denetim_kimlik.kullanici_davet_kabul_yaz(request, session, slug, email)
    return DavetKabulOut(tenant_slug=slug, email=email)


@router.post("/login", response_model=GIRIS_YANITI)
async def login(
    request: Request,
    body: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> Any:
    hesap = f"{body.tenant_slug}|{body.email}"
    await enforce(request, "login", get_settings().rate_limit_login_per_min, hesap)
    await ratelimit.hesap_gecikme_kontrol(HESAP_LOGIN_BUCKET, hesap)
    try:
        sonuc = await service.login(
            session,
            body.tenant_slug,
            body.email,
            body.password,
            ip=client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
    except service.IdentityError as exc:
        if exc.status_code == 401:
            await ratelimit.hesap_basarisiz_kaydet(HESAP_LOGIN_BUCKET, hesap)
        return _hata_yaniti(exc)
    await ratelimit.hesap_basarisiz_sifirla(HESAP_LOGIN_BUCKET, hesap)
    return _giris_yaniti(response, sonuc)


@router.post("/login/2fa", response_model=GIRIS_YANITI)
async def login_2fa(
    request: Request,
    body: MfaGirisDogrula,
    response: Response,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> Any:
    limit = get_settings().rate_limit_login_per_min
    await enforce(request, "mfa_login_ip", limit)
    try:
        istek = mfa_service.mfa_token_coz(body.mfa_token)
        if istek.tur != mfa_service.TUR_KULLANICI:
            raise mfa_service.MfaError(401, "Invalid MFA token")
        hesap = f"{istek.tur}|{istek.sub}"
        await enforce(request, "mfa_login", limit, hesap)
        await enforce(request, "mfa_login_hesap", ratelimit.HESAP_LOGIN_PER_MIN, hesap, ip_bagimsiz=True)
        await ratelimit.deneme_al(
            MFA_BUCKET, hesap, ratelimit.MFA_BASARISIZ_LIMITI, window_seconds=ratelimit.MFA_BASARISIZ_PENCERE_SANIYE
        )
        _, row = await mfa_service.giris_dogrula(session, body.mfa_token, body.kod)
        await ratelimit.sifirla(MFA_BUCKET, hesap, window_seconds=ratelimit.MFA_BASARISIZ_PENCERE_SANIYE)
    except mfa_service.MfaError as exc:
        raise _mfa_http(exc)
    if not isinstance(row, User):
        raise HTTPException(401, "Invalid MFA token")
    try:
        sonuc = await service.mfa_giris_tamamla(
            session, row, ip=client_ip(request), user_agent=request.headers.get("user-agent")
        )
    except service.IdentityError as exc:
        return _hata_yaniti(exc)
    if denetim_kimlik.kurtarma_kodu_mu(body.kod):
        denetim_kimlik.olay_adi_ayarla(request, "kurtarma_kodu_giris")
    return _giris_yaniti(response, sonuc)


@router.post("/2fa/kurulum", response_model=MfaKurulumOut)
async def mfa_kurulum(
    request: Request,
    body: MfaParola,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session),
) -> MfaKurulumOut:
    await enforce(request, "mfa_yonetim", get_settings().rate_limit_login_per_min, str(principal.user_id))
    try:
        row = await _kullanici_row(session, principal)
        secret, uri = await mfa_service.kurulum(session, mfa_service.TUR_KULLANICI, row, body.parola)
    except mfa_service.MfaError as exc:
        raise _mfa_http(exc)
    return MfaKurulumOut(secret=secret, otpauth_uri=uri)


@router.post("/2fa/etkinlestir", response_model=MfaEtkinlestirOut)
async def mfa_etkinlestir(
    request: Request,
    body: MfaKod,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session),
) -> MfaEtkinlestirOut:
    await enforce(request, "mfa_yonetim", get_settings().rate_limit_login_per_min, str(principal.user_id))
    try:
        row = await _kullanici_row(session, principal)
        kodlar = await mfa_service.etkinlestir(session, mfa_service.TUR_KULLANICI, row, body.kod)
    except mfa_service.MfaError as exc:
        raise _mfa_http(exc)
    return MfaEtkinlestirOut(kurtarma_kodlari=kodlar)


@router.post("/2fa/kapat", status_code=204)
async def mfa_kapat(
    request: Request,
    body: MfaKapat,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_tenant_session),
) -> Response:
    await enforce(request, "mfa_yonetim", get_settings().rate_limit_login_per_min, str(principal.user_id))
    try:
        row = await _kullanici_row(session, principal)
        await mfa_service.kapat(session, mfa_service.TUR_KULLANICI, row, body.parola, body.kod)
    except mfa_service.MfaError as exc:
        raise _mfa_http(exc)
    return Response(status_code=204)


@router.post("/refresh", response_model=AccessTokenOut)
async def refresh(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> Any:
    oturum.csrf_dogrula(request)
    await enforce(request, "refresh", get_settings().rate_limit_login_per_min)
    raw = request.cookies.get(oturum.CEREZ_AD)
    try:
        if raw is None:
            raise service.IdentityError(401, "Invalid refresh token")
        sonuc = await service.refresh(session, raw)
    except service.IdentityError as exc:
        hata = _hata_yaniti(exc)
        _cerezleri_sil(hata)
        return hata
    except oturum.OturumYarisi:
        return oturum.yenileme_yarisi_yaniti()
    return _giris_yaniti(response, sonuc)


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> Response:
    oturum.csrf_dogrula(request)
    raw = request.cookies.get(oturum.CEREZ_AD)
    if raw is not None:
        await service.logout(session, raw)
    yanit = Response(status_code=204)
    _cerezleri_sil(yanit)
    return yanit


@router.get("/me", response_model=UserOut)
async def me(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> UserOut:
    try:
        user = await service.get_user(session, principal.user_id, principal.tenant_id)
    except service.IdentityError as exc:
        raise _http(exc)
    return UserOut(
        id=user.id,
        tenant_id=user.tenant_id,
        email=user.email,
        full_name=user.full_name,
        roles=[r.name for r in user.roles],
        email_verified=user.email_verified_at is not None,
        iki_asamali_aktif=user.totp_aktif,
    )


@router.post("/logout-all", status_code=204)
async def logout_all(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> Response:
    await service.logout_all(session, principal.user_id, principal.tenant_id)
    yanit = Response(status_code=204)
    _cerezleri_sil(yanit)
    return yanit


@router.post("/password-reset/request", status_code=202)
async def password_reset_request(
    request: Request,
    body: PasswordResetRequest,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> dict:
    await enforce(
        request, "pwreset", get_settings().rate_limit_email_per_min, f"{body.tenant_slug}|{body.email}"
    )
    if await ratelimit.hedef_adres_izni(body.email):
        issued = await service.request_password_reset(session, body.tenant_slug, body.email)
        if issued is not None:
            background.add_task(safe_send, *email_tokens.reset_message(*issued))
    return {"detail": "If the account exists, a reset email has been sent"}


@router.post("/password-reset/confirm", status_code=204)
async def password_reset_confirm(
    request: Request, body: PasswordResetConfirm, session: AsyncSession = Depends(get_session, scope="function")
) -> Response:
    await enforce(request, "pwreset_confirm", get_settings().rate_limit_login_per_min)
    try:
        await service.confirm_password_reset(session, body.token, body.new_password)
    except service.IdentityError as exc:
        raise _http(exc)
    await denetim_kimlik.parola_sifirlama_onay_yaz(request, session)
    return Response(status_code=204)


@router.post("/verify-email/request", status_code=202)
async def verify_email_request(
    request: Request,
    background: BackgroundTasks,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> dict:
    await enforce(request, "verify_req", get_settings().rate_limit_email_per_min, str(principal.user_id))
    try:
        issued = await service.request_verification(session, principal.user_id, principal.tenant_id)
    except service.IdentityError as exc:
        raise _http(exc)
    if issued is not None:
        background.add_task(safe_send, *email_tokens.verify_message(*issued))
    return {"detail": "Verification email sent if the address is not yet verified"}


@router.post("/dogrulama-yeniden-gonder", status_code=202)
async def dogrulama_yeniden_gonder(
    request: Request,
    body: DogrulamaYenidenGonder,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session, scope="function"),
) -> dict:
    await enforce(request, "dogrulama_yeniden_ip", DOGRULAMA_IP_DAKIKA_LIMITI)
    if await ratelimit.hedef_adres_izni(body.email):
        issued = await service.yeniden_dogrulama_talebi(session, body.tenant_slug, body.email)
        if issued is not None:
            background.add_task(safe_send, *email_tokens.verify_message(*issued))
    return {"mesaj": DOGRULAMA_YENIDEN_MESAJI}


@router.post("/verify-email/confirm", status_code=204)
async def verify_email_confirm(
    request: Request, body: VerifyEmailConfirm, session: AsyncSession = Depends(get_session, scope="function")
) -> Response:
    await enforce(request, "verify_confirm", get_settings().rate_limit_login_per_min)
    try:
        await service.confirm_verification(session, body.token)
    except service.IdentityError as exc:
        raise _http(exc)
    await denetim_kimlik.eposta_dogrulama_onay_yaz(request, session)
    return Response(status_code=204)


@router.post("/change-password", response_model=AccessTokenOut)
async def change_password(
    request: Request,
    response: Response,
    body: ChangePassword,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> AccessTokenOut:
    await enforce(request, "chpw", get_settings().rate_limit_login_per_min, str(principal.user_id))
    try:
        sonuc = await service.change_password(
            session,
            principal.user_id,
            principal.tenant_id,
            body.old_password,
            body.new_password,
            ip=client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
    except service.IdentityError as exc:
        raise _http(exc)
    return _giris_yaniti(response, sonuc)


@dev_router.post("/eposta-dogrula", status_code=204)
async def dev_eposta_dogrula(body: DevEpostaDogrula) -> Response:
    if get_settings().app_env not in service.GELISTIRME_ORTAMLARI:
        raise HTTPException(404, "Not Found")
    await service.gelistirme_eposta_dogrula(body.email)
    return Response(status_code=204)
