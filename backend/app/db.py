from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from app.config import Settings

LIBPQ_ONLY_PARAMS = ("sslmode", "ssl", "channel_binding")
SYNC_POSTGRES_DRIVERS = frozenset({"postgres", "postgresql", "postgresql+psycopg2"})


def normalize_database_url(raw: str) -> tuple[URL, dict[str, Any]]:
    url = make_url(raw)
    connect_args: dict[str, Any] = {}
    if url.drivername in SYNC_POSTGRES_DRIVERS:
        url = url.set(drivername="postgresql+asyncpg")
    if url.get_backend_name() == "postgresql":
        ssl = url.query.get("ssl") or url.query.get("sslmode")
        if isinstance(ssl, str) and ssl != "disable":
            connect_args["ssl"] = ssl
        url = url.difference_update_query(LIBPQ_ONLY_PARAMS)
    return url, connect_args


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_engine(settings: Settings, *, command_timeout: float | None = None) -> AsyncEngine:
    url, connect_args = normalize_database_url(settings.database_url)
    if url.get_backend_name() == "sqlite":
        options: dict[str, Any] = {}
        if url.database in (None, "", ":memory:"):
            options["poolclass"] = StaticPool
        engine = create_async_engine(
            url, connect_args=connect_args, hide_parameters=True, **options
        )
        event.listen(engine.sync_engine, "connect", _enable_sqlite_foreign_keys)
        return engine
    connect_args["timeout"] = settings.db_connect_timeout_seconds
    if command_timeout is not None:
        connect_args["command_timeout"] = command_timeout
    return create_async_engine(
        url,
        connect_args=connect_args,
        hide_parameters=True,
        pool_pre_ping=True,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_recycle=settings.db_pool_recycle_seconds,
    )


class Database:
    def __init__(self, settings: Settings, *, command_timeout: float | None = None) -> None:
        self.engine = create_engine(settings, command_timeout=command_timeout)
        self.sessionmaker = async_sessionmaker(self.engine, expire_on_commit=False)

    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.sessionmaker() as session:
            yield session

    async def dispose(self) -> None:
        await self.engine.dispose()
