from __future__ import annotations

import asyncio
from typing import Any

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings
from app.core.modeller import tum_modelleri_yukle
from app.core.models import Base

tum_modelleri_yukle()

HARIC_TABLOLAR = frozenset({"isler"})
HARIC_KOLONLAR: dict[str, frozenset[str]] = {
    "tenants": frozenset({"iptal_tarihi", "silinme_planlanan", "iptal_gerekce"}),
}


def include_object(obj: Any, name: str, type_: str, reflected: bool, compare_to: Any) -> bool:
    if type_ == "table":
        return name not in HARIC_TABLOLAR
    tablo_adi = getattr(getattr(obj, "table", None), "name", None)
    if tablo_adi in HARIC_TABLOLAR:
        return False
    if type_ == "foreign_key_constraint":
        hedef = getattr(getattr(obj, "referred_table", None), "name", None)
        return hedef not in HARIC_TABLOLAR
    if type_ == "column" and name in HARIC_KOLONLAR.get(tablo_adi, frozenset()):
        return False
    return True


config = context.config
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, include_object=include_object)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    engine = create_async_engine(get_settings().database_url, poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
