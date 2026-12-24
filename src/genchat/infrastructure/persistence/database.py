# src/genchat/infrastructure/persistence/database.py

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from genchat.config import Settings


class DatabaseManager:
    """Управляет жизненным циклом AsyncEngine и фабрикой сессий SQLAlchemy."""

    def __init__(self, settings: Settings) -> None:
        self._engine: AsyncEngine = create_async_engine(
            settings.database_url,
            echo=settings.debug and settings.app_env == "dev",
            pool_pre_ping=True,
            pool_size=10,
            max_overflow=20,
        )
        self._session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

    @property
    def engine(self) -> AsyncEngine:
        return self._engine

    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        return self._session_factory

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Предоставляет асинхронную сессию с автоматическим откатом при ошибке."""
        async with self._session_factory() as db_session:
            try:
                yield db_session
            except Exception:
                await db_session.rollback()
                raise

    async def dispose(self) -> None:
        """Закрывает пул соединений с базой данных при остановке приложения."""
        await self._engine.dispose()
