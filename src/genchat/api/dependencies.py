# src/genchat/api/dependencies.py

import asyncio
import base64
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Cookie, Depends, Header, Request
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from sqlalchemy.ext.asyncio import AsyncSession

from genchat.application import (
    AttachmentRepository,
    ChatAgent,
    ChatSessionRepository,
    CorporateKnowledgeRepository,
    FileStorage,
    KnowledgeIngestionService,
    KnowledgeRepository,
    SendMessageUseCase,
    TextExtractor,
    UploadAttachmentUseCase,
)
from genchat.config import Settings, get_settings
from genchat.domain import AccessContext
from genchat.infrastructure import (
    ContextualIngestionServiceImpl,
    DatabaseManager,
    DocumentTextExtractor,
    SqlAlchemyAttachmentRepository,
    SqlAlchemyChatSessionRepository,
    SqlAlchemyCorporateKnowledgeRepository,
    SqlAlchemyKnowledgeRepository,
)
from genchat.infrastructure.auth import SedAuthService

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_db_manager(request: Request) -> DatabaseManager:
    """Извлекает менеджер БД, инициализированный в lifespan приложения."""
    return request.app.state.db_manager


def get_file_storage(request: Request) -> FileStorage:
    """Извлекает файловое хранилище из состояния приложения."""
    return request.app.state.file_storage


def get_chat_agent(request: Request) -> ChatAgent:
    """Извлекает экземпляр DeepChatAgent из состояния приложения."""
    return request.app.state.chat_agent


def get_generative_model(request: Request) -> ChatOpenAI:
    """Извлекает клиент Qwen3.6 из состояния приложения."""
    return request.app.state.generative_model


def get_embedding_model(request: Request) -> OpenAIEmbeddings:
    """Извлекает клиент Qwen3-Embedding-8B из состояния приложения."""
    return request.app.state.embedding_model


def get_sed_auth_service(request: Request) -> SedAuthService:
    """Извлекает BFF-сервис аутентификации СЭД из состояния приложения."""
    return request.app.state.sed_auth_service


def get_text_extractor(
    llm: Annotated[ChatOpenAI, Depends(get_generative_model)],
) -> TextExtractor:
    """Возвращает парсер документов с поддержкой Vision OCR для сканов PDF."""

    async def vision_ocr(page_images: list[bytes]) -> str:
        semaphore = asyncio.Semaphore(5)

        async def recognize_single_page(page_num: int, img_bytes: bytes) -> str:
            b64 = base64.b64encode(img_bytes).decode("ascii")
            msg = HumanMessage(
                content=[
                    {
                        "type": "text",
                        "text": (
                            f"Распознай весь текст со страницы {page_num} дословно, "
                            "сохраняя структуру, номера пунктов, названия ПО, "
                            "регистрационные номера и таблицы. Верни только текст без комментариев."
                        ),
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                    },
                ]
            )
            async with semaphore:
                response = await llm.ainvoke([msg])
            text = response.content if isinstance(response.content, str) else ""
            if not text.strip():
                return ""
            return f"--- Страница {page_num} ---\n{text.strip()}"

        pages = await asyncio.gather(
            *[
                recognize_single_page(idx, img_bytes)
                for idx, img_bytes in enumerate(page_images, start=1)
            ]
        )
        return "\n\n".join(p for p in pages if p)

    return DocumentTextExtractor(vision_ocr_fn=vision_ocr)


async def get_db_session(
    db_manager: Annotated[DatabaseManager, Depends(get_db_manager)],
) -> AsyncIterator[AsyncSession]:
    """Открывает асинхронную сессию БД на время жизни HTTP-запроса."""
    async with db_manager.session() as session:
        yield session


DbSessionDep = Annotated[AsyncSession, Depends(get_db_session)]


def get_chat_session_repository(
    session: DbSessionDep,
) -> ChatSessionRepository:
    return SqlAlchemyChatSessionRepository(session)


def get_attachment_repository(
    session: DbSessionDep,
) -> AttachmentRepository:
    return SqlAlchemyAttachmentRepository(session)


def get_knowledge_repository(
    session: DbSessionDep,
) -> KnowledgeRepository:
    return SqlAlchemyKnowledgeRepository(session)


def get_corporate_knowledge_repository(
    session: DbSessionDep,
) -> CorporateKnowledgeRepository:
    return SqlAlchemyCorporateKnowledgeRepository(session)


SessionRepoDep = Annotated[
    ChatSessionRepository,
    Depends(get_chat_session_repository),
]
AttachmentRepoDep = Annotated[
    AttachmentRepository,
    Depends(get_attachment_repository),
]
KnowledgeRepoDep = Annotated[
    KnowledgeRepository,
    Depends(get_knowledge_repository),
]
CorporateKnowledgeRepoDep = Annotated[
    CorporateKnowledgeRepository,
    Depends(get_corporate_knowledge_repository),
]


def get_ingestion_service(
    llm: Annotated[ChatOpenAI, Depends(get_generative_model)],
    embeddings: Annotated[OpenAIEmbeddings, Depends(get_embedding_model)],
    repository: KnowledgeRepoDep,
) -> KnowledgeIngestionService:
    return ContextualIngestionServiceImpl(
        llm=llm,
        embeddings=embeddings,
        repository=repository,
    )


def get_upload_attachment_use_case(
    storage: Annotated[FileStorage, Depends(get_file_storage)],
    extractor: Annotated[TextExtractor, Depends(get_text_extractor)],
    repository: AttachmentRepoDep,
    ingestion_service: Annotated[
        KnowledgeIngestionService,
        Depends(get_ingestion_service),
    ],
    settings: SettingsDep,
) -> UploadAttachmentUseCase:
    return UploadAttachmentUseCase(
        storage=storage,
        extractor=extractor,
        repository=repository,
        ingestion_service=ingestion_service,
        max_size_bytes=settings.max_upload_size_bytes,
    )


def get_send_message_use_case(
    session_repository: SessionRepoDep,
    attachment_repository: AttachmentRepoDep,
    agent: Annotated[ChatAgent, Depends(get_chat_agent)],
) -> SendMessageUseCase:
    return SendMessageUseCase(
        session_repository=session_repository,
        attachment_repository=attachment_repository,
        agent=agent,
    )


UploadAttachmentDep = Annotated[
    UploadAttachmentUseCase,
    Depends(get_upload_attachment_use_case),
]
SendMessageDep = Annotated[
    SendMessageUseCase,
    Depends(get_send_message_use_case),
]


async def get_current_user_id(
    auth_service: Annotated[SedAuthService, Depends(get_sed_auth_service)],
    session_cookie: Annotated[str | None, Cookie(alias="genchat_session")] = None,
    x_user_id: Annotated[str | None, Header()] = None,
) -> str:
    """Определяет ID текущего пользователя из BFF-сессии СЭД или заголовка."""
    session = await auth_service.get_valid_session(session_cookie)
    if session is not None:
        return session.profile.id

    cleaned = (x_user_id or "").strip()
    return cleaned or "local-user"


CurrentUserIdDep = Annotated[str, Depends(get_current_user_id)]


async def get_current_access_context(
    auth_service: Annotated[SedAuthService, Depends(get_sed_auth_service)],
    session_cookie: Annotated[str | None, Cookie(alias="genchat_session")] = None,
    x_user_id: Annotated[str | None, Header()] = None,
    x_department_ids: Annotated[str | None, Header()] = None,
    x_user_roles: Annotated[str | None, Header()] = None,
) -> AccessContext:
    """Формирует ACL-контекст пользователя из активной сессии СЭД или заголовков."""
    session = await auth_service.get_valid_session(session_cookie)
    if session is not None:
        prof = session.profile
        raw_depts = [prof.department_id, *prof.subordinate_departments]
        unique_depts = tuple(dict.fromkeys(d.strip() for d in raw_depts if d.strip()))
        return AccessContext(
            user_id=prof.id,
            department_ids=unique_depts,
            roles=tuple(prof.roles),
        )

    user_id = (x_user_id or "").strip() or "local-user"
    depts = tuple(d.strip() for d in (x_department_ids or "").split(",") if d.strip())
    roles = tuple(r.strip() for r in (x_user_roles or "").split(",") if r.strip())
    return AccessContext(
        user_id=user_id,
        department_ids=depts,
        roles=roles,
    )
