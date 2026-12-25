# src/genchat/main.py
# http://localhost:8000/docs

import asyncio
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from genchat.api import register_exception_handlers, v1_router
from genchat.application import (
    CorporateKnowledgeSearchUseCase,
    HybridKnowledgeSearchUseCase,
)
from genchat.config import get_settings
from genchat.infrastructure import (
    DatabaseManager,
    DeepChatAgent,
    DocxDocumentBuilder,
    LlmQueryRouter,
    LlmRetrievalEvaluator,
    LocalFileStorage,
    SedMcpToolkitProvider,
    SqlAlchemyAttachmentRepository,
    SqlAlchemyCorporateKnowledgeRepository,
    SqlAlchemyKnowledgeRepository,
    create_embedding_model,
    create_generative_model,
)
from genchat.infrastructure.auth import SedAuthService


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Инициализирует ресурсы при старте приложения и освобождает их при остановке."""
    settings = get_settings()

    db_manager = DatabaseManager(settings)
    file_storage = LocalFileStorage(settings.storage_dir)
    generative_model = create_generative_model(settings)
    embedding_model = create_embedding_model(settings)
    sed_auth_service = SedAuthService(
        sed_base_url=settings.sed_base_url,
        storage_dir=settings.storage_dir,
    )

    query_router = LlmQueryRouter(generative_model)
    retrieval_evaluator = LlmRetrievalEvaluator(generative_model)
    docx_builder = DocxDocumentBuilder(generative_model)

    @asynccontextmanager
    async def search_use_case_factory() -> AsyncIterator[HybridKnowledgeSearchUseCase]:
        async with db_manager.session() as db_session:
            knowledge_repo = SqlAlchemyKnowledgeRepository(db_session)
            yield HybridKnowledgeSearchUseCase(
                repository=knowledge_repo,
                router=query_router,
                evaluator=retrieval_evaluator,
                embed_query=embedding_model.aembed_query,
            )

    @asynccontextmanager
    async def corporate_search_factory() -> AsyncIterator[
        CorporateKnowledgeSearchUseCase
    ]:
        async with db_manager.session() as db_session:
            corp_repo = SqlAlchemyCorporateKnowledgeRepository(db_session)
            yield CorporateKnowledgeSearchUseCase(
                corporate_repo=corp_repo,
                router=query_router,
                evaluator=retrieval_evaluator,
                embed_query=embedding_model.aembed_query,
            )

    @asynccontextmanager
    async def attachment_repo_factory() -> AsyncIterator[
        SqlAlchemyAttachmentRepository
    ]:
        async with db_manager.session() as db_session:
            yield SqlAlchemyAttachmentRepository(db_session)

    sed_mcp_provider = SedMcpToolkitProvider(
        mcp_url=settings.sed_mcp_url,
        enabled=settings.sed_mcp_enabled,
        timeout_sec=settings.sed_mcp_timeout_sec,
        auth_service=sed_auth_service,
    )

    chat_agent = DeepChatAgent(
        model=generative_model,
        storage=file_storage,
        search_use_case_factory=search_use_case_factory,
        corporate_search_factory=corporate_search_factory,
        docx_builder=docx_builder,
        attachment_repo_factory=attachment_repo_factory,
        sed_mcp_provider=sed_mcp_provider,
    )

    app.state.db_manager = db_manager
    app.state.file_storage = file_storage
    app.state.generative_model = generative_model
    app.state.embedding_model = embedding_model
    app.state.sed_auth_service = sed_auth_service
    app.state.chat_agent = chat_agent

    try:
        yield
    finally:
        await db_manager.dispose()


def create_app() -> FastAPI:
    """Фабрика приложения FastAPI."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        debug=settings.debug,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(v1_router, prefix="/api")

    @app.get("/", include_in_schema=False)
    async def root() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health", tags=["System"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok", "app": settings.app_name}

    return app


app = create_app()


def main() -> None:
    """Точка входа CLI (uv run genchat)."""
    config = uvicorn.Config(
        "genchat.main:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
    )
    server = uvicorn.Server(config)

    if sys.platform == "win32":
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            runner.run(server.serve())
    else:
        asyncio.run(server.serve())
