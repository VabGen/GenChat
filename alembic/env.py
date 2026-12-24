# src/alembic/env.py

"""
uv run alembic init -t async alembic

uv run python -c "import psycopg; conn = psycopg.connect('postgresql://postgres:1234@127.0.0.1:5432/postgres', autocommit=True); conn.execute('CREATE DATABASE genchat'); conn.close()"
uv run python -c "import psycopg; conn = psycopg.connect('postgresql://postgres:1234@127.0.0.1:5432/genchat', autocommit=True); conn.execute('CREATE EXTENSION IF NOT EXISTS vector'); conn.close()"
uv run alembic revision --autogenerate -m "init_chat_and_attachments"
uv run alembic revision --autogenerate -m "add_hybrid_rag_graph_kag"
alembic revision
uv run alembic upgrade head
"""

import asyncio
import sys
from logging.config import fileConfig

import pgvector.sqlalchemy  # noqa: F401
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from genchat.config import get_settings
from genchat.infrastructure.persistence import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.database_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Запускает миграции в offline-режиме."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
        user_module_prefix="pgvector.sqlalchemy.",
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Выполняет миграции в рамках синхронного моста соединения."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
        user_module_prefix="pgvector.sqlalchemy.",
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Создаёт AsyncEngine и запускает миграции асинхронно."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Запускает миграции в online-режиме через asyncio."""
    if sys.platform == "win32":
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            runner.run(run_async_migrations())
    else:
        asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
