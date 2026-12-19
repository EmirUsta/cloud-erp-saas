from __future__ import annotations

import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

EMAIL_TOKEN_GUC = "app.email_token_hash"
EMAIL_SUBJECT_USER_GUC = "app.email_subject_user_id"
MUSAVIR_GUC = "app.musavir_id"
MUSAVIR_DAVET_GUC = "app.musavir_davet_kod_hash"


async def guc_ayarla(session: AsyncSession, ad: str, deger: str) -> None:
    await session.execute(text("SELECT set_config(:ad, :d, true)"), {"ad": ad, "d": deger})


async def musavir_baglami(session: AsyncSession, musavir_id: uuid.UUID) -> None:
    await guc_ayarla(session, MUSAVIR_GUC, str(musavir_id))


async def musavir_davet_baglami(session: AsyncSession, kod_hash: str) -> None:
    await guc_ayarla(session, MUSAVIR_DAVET_GUC, kod_hash)
