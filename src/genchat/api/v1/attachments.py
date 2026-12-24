# src/genchat/api/v1/attachments.py

import logging
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Response,
    UploadFile,
    status,
)
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from genchat.api.dependencies import (
    AttachmentRepoDep,
    CurrentUserIdDep,
    FileStorage,
    UploadAttachmentDep,
    get_db_manager,
    get_embedding_model,
    get_file_storage,
    get_generative_model,
)
from genchat.api.schemas import AttachmentResponse
from genchat.application import UploadAttachmentCommand
from genchat.domain import Attachment, EntityNotFoundError
from genchat.infrastructure import (
    ContextualIngestionServiceImpl,
    DatabaseManager,
    SqlAlchemyKnowledgeRepository,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/attachments", tags=["Attachments"])


async def _run_background_ingestion(
    *,
    attachment: Attachment,
    db_manager: DatabaseManager,
    llm: ChatOpenAI,
    embeddings: OpenAIEmbeddings,
) -> None:
    """Выполняет Contextual Ingestion в фоне с изолированной сессией БД."""
    try:
        async with db_manager.session() as session:
            knowledge_repo = SqlAlchemyKnowledgeRepository(session)
            ingestion_service = ContextualIngestionServiceImpl(
                llm=llm,
                embeddings=embeddings,
                repository=knowledge_repo,
            )
            await ingestion_service.ingest(attachment)
        logger.info("Фоновая индексация завершена для файла %s", attachment.id)
    except Exception:
        logger.exception(
            "Ошибка фоновой индексации для файла %s (%s)",
            attachment.id,
            attachment.filename,
        )


@router.post(
    "",
    response_model=AttachmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Загрузить файл или изображение для использования в чате",
)
async def upload_attachment(
    background_tasks: BackgroundTasks,
    user_id: CurrentUserIdDep,
    use_case: UploadAttachmentDep,
    db_manager: Annotated[DatabaseManager, Depends(get_db_manager)],
    llm: Annotated[ChatOpenAI, Depends(get_generative_model)],
    embeddings: Annotated[OpenAIEmbeddings, Depends(get_embedding_model)],
    file: Annotated[UploadFile, File(...)],
) -> AttachmentResponse:
    """Принимает файл, сохраняет его и запускает индексацию знаний в фоне."""
    raw_content = await file.read()
    command = UploadAttachmentCommand(
        user_id=user_id,
        filename=file.filename or "unnamed",
        content_type=file.content_type or "application/octet-stream",
        content=raw_content,
    )
    attachment = await use_case.execute(command, defer_ingestion=True)

    if attachment.extracted_text:
        background_tasks.add_task(
            _run_background_ingestion,
            attachment=attachment,
            db_manager=db_manager,
            llm=llm,
            embeddings=embeddings,
        )

    return AttachmentResponse.model_validate(attachment)


@router.get(
    "/{attachment_id}",
    response_model=AttachmentResponse,
    summary="Получить статус и метаданные загруженного вложения",
)
async def get_attachment(
    attachment_id: UUID,
    user_id: CurrentUserIdDep,
    repository: AttachmentRepoDep,
) -> AttachmentResponse:
    """Возвращает метаданные вложения текущего пользователя по его ID."""
    attachment = await repository.get_by_id(attachment_id)
    if attachment is None or attachment.user_id != user_id:
        raise EntityNotFoundError("Attachment", attachment_id)
    return AttachmentResponse.model_validate(attachment)


@router.get(
    "/{attachment_id}/download",
    summary="Скачать файл вложения (включая созданные ассистентом документы Word)",
)
async def download_attachment(
    attachment_id: UUID,
    user_id: CurrentUserIdDep,
    repository: AttachmentRepoDep,
    storage: Annotated[FileStorage, Depends(get_file_storage)],
) -> Response:
    """Возвращает бинарное содержимое файла с заголовком для скачивания."""
    attachment = await repository.get_by_id(attachment_id)
    if attachment is None or attachment.user_id != user_id:
        raise EntityNotFoundError("Attachment", attachment_id)

    content = await storage.read(attachment.storage_path)
    encoded_name = quote(attachment.filename)
    return Response(
        content=content,
        media_type=attachment.content_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}",
        },
    )
