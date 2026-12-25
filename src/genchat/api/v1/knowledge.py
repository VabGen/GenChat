# src/genchat/api/v1/knowledge.py

import logging
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Query,
    UploadFile,
    status,
)
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from genchat.api.dependencies import (
    AttachmentRepoDep,
    CorporateKnowledgeRepoDep,
    CurrentUserIdDep,
    UploadAttachmentDep,
    get_current_access_context,
    get_db_manager,
    get_embedding_model,
    get_file_storage,
    get_generative_model,
)
from genchat.api.schemas import (
    AclPolicySchema,
    CreateKnowledgeCollectionRequest,
    DocumentStyleProfileSchema,
    KnowledgeCollectionResponse,
    KnowledgeDocumentResponse,
    KnowledgeDomainLiteral,
    KnowledgeStatusLiteral,
)
from genchat.application import (
    AttachmentRepository,
    FileStorage,
    PublishKnowledgeDocumentCommand,
    PublishKnowledgeDocumentUseCase,
    UploadAttachmentCommand,
)
from genchat.domain import (
    AccessContext,
    AclPolicy,
    Attachment,
    DomainValidationError,
    EntityNotFoundError,
    KnowledgeCollection,
    KnowledgeDocument,
)
from genchat.infrastructure import (
    ContextualIngestionServiceImpl,
    DatabaseManager,
    DocxStyleExtractor,
    SqlAlchemyCorporateKnowledgeRepository,
    SqlAlchemyKnowledgeRepository,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/knowledge", tags=["Corporate Knowledge Base"])

AccessContextDep = Annotated[AccessContext, Depends(get_current_access_context)]
FileStorageDep = Annotated[FileStorage, Depends(get_file_storage)]


def _to_collection_response(item: KnowledgeCollection) -> KnowledgeCollectionResponse:
    return KnowledgeCollectionResponse(
        id=item.id,
        name=item.name,
        domain_type=item.domain_type,
        owner_id=item.owner_id,
        description=item.description,
        acl=AclPolicySchema(
            is_public=item.acl.is_public,
            allowed_departments=list(item.acl.allowed_departments),
            allowed_roles=list(item.acl.allowed_roles),
            required_clearance=item.acl.required_clearance,
        ),
        created_at=item.created_at,
    )


def _to_document_response(item: KnowledgeDocument) -> KnowledgeDocumentResponse:
    style_dto = None
    if item.style_profile is not None:
        style_dto = DocumentStyleProfileSchema(
            font_family=item.style_profile.font_family,
            font_size_pt=item.style_profile.font_size_pt,
            line_spacing=item.style_profile.line_spacing,
            margins_mm=list(item.style_profile.margins_mm),
            tone=item.style_profile.tone,
            header_template=item.style_profile.header_template,
            salutation_pattern=item.style_profile.salutation_pattern,
            signoff_pattern=item.style_profile.signoff_pattern,
            formatting_rules=list(item.style_profile.formatting_rules),
        )

    return KnowledgeDocumentResponse(
        id=item.id,
        collection_id=item.collection_id,
        attachment_id=item.attachment_id,
        title=item.title,
        domain_type=item.domain_type,
        owner_id=item.owner_id,
        doc_number=item.doc_number,
        version=item.version,
        status=item.status,
        effective_from=item.effective_from,
        effective_to=item.effective_to,
        supersedes_document_id=item.supersedes_document_id,
        acl=AclPolicySchema(
            is_public=item.acl.is_public,
            allowed_departments=list(item.acl.allowed_departments),
            allowed_roles=list(item.acl.allowed_roles),
            required_clearance=item.acl.required_clearance,
        ),
        style_profile=style_dto,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


async def _cleanup_attachments(
    *,
    attachment_ids: list[UUID],
    attachment_repo: AttachmentRepository,
    storage: FileStorage,
) -> None:
    """Удаляет физические файлы с диска и записи вложений из БД."""
    unique_ids = list(dict.fromkeys(attachment_ids))
    if not unique_ids:
        return

    attachments = await attachment_repo.get_many_by_ids(unique_ids)
    for att in attachments:
        try:
            await storage.delete(att.storage_path)
        except OSError as exc:
            logger.warning(
                "Не удалось удалить файл '%s' с диска при очистке БЗ: %s",
                att.storage_path,
                exc,
            )
        await attachment_repo.delete(att.id)


async def _run_background_publish(
    *,
    command: PublishKnowledgeDocumentCommand,
    db_manager: DatabaseManager,
    llm: ChatOpenAI,
    embeddings: OpenAIEmbeddings,
) -> None:
    """Выполняет публикацию документа в БЗ (стиль Word + индексация) в фоне."""
    try:
        async with db_manager.session() as session:
            corporate_repo = SqlAlchemyCorporateKnowledgeRepository(session)
            knowledge_repo = SqlAlchemyKnowledgeRepository(session)
            ingestion_service = ContextualIngestionServiceImpl(
                llm=llm,
                embeddings=embeddings,
                repository=knowledge_repo,
            )
            style_extractor = DocxStyleExtractor(llm)
            use_case = PublishKnowledgeDocumentUseCase(
                corporate_repo=corporate_repo,
                ingestion_service=ingestion_service,
                style_extractor=style_extractor,
            )
            published = await use_case.execute(command)
        logger.info(
            "Документ БЗ '%s' (%s) успешно опубликован", published.title, published.id
        )
    except Exception:
        logger.exception("Ошибка фоновой публикации документа БЗ '%s'", command.title)


@router.get(
    "/collections",
    response_model=list[KnowledgeCollectionResponse],
    summary="Получить доступные пользователю коллекции корпоративной Базы Знаний",
)
async def list_collections(
    access: AccessContextDep,
    corporate_repo: CorporateKnowledgeRepoDep,
) -> list[KnowledgeCollectionResponse]:
    collections = await corporate_repo.list_accessible_collections(access)
    return [_to_collection_response(item) for item in collections]


@router.post(
    "/collections",
    response_model=KnowledgeCollectionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать коллекцию (контур) корпоративной Базы Знаний",
)
async def create_collection(
    payload: CreateKnowledgeCollectionRequest,
    user_id: CurrentUserIdDep,
    corporate_repo: CorporateKnowledgeRepoDep,
) -> KnowledgeCollectionResponse:
    collection = KnowledgeCollection(
        name=payload.name.strip(),
        domain_type=payload.domain_type,
        owner_id=user_id,
        description=payload.description.strip(),
        acl=AclPolicy(
            is_public=payload.acl.is_public,
            allowed_departments=tuple(payload.acl.allowed_departments),
            allowed_roles=tuple(payload.acl.allowed_roles),
            required_clearance=payload.acl.required_clearance,
        ),
    )
    saved = await corporate_repo.create_collection(collection)
    return _to_collection_response(saved)


@router.get(
    "/documents",
    response_model=list[KnowledgeDocumentResponse],
    summary="Получить список документов корпоративной Базы Знаний",
)
async def list_documents(
    access: AccessContextDep,
    corporate_repo: CorporateKnowledgeRepoDep,
    collection_id: Annotated[UUID | None, Query()] = None,
    domain_type: Annotated[KnowledgeDomainLiteral | None, Query()] = None,
    doc_status: Annotated[KnowledgeStatusLiteral | None, Query(alias="status")] = None,
) -> list[KnowledgeDocumentResponse]:
    docs = await corporate_repo.list_documents(
        access=access,
        collection_id=collection_id,
        domain_type=domain_type,
        status=doc_status,
    )
    return [_to_document_response(item) for item in docs]


@router.post(
    "/documents",
    response_model=KnowledgeDocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Загрузить ТНПА, инструкцию или эталон письма в Базу Знаний",
)
async def upload_knowledge_document(
    background_tasks: BackgroundTasks,
    user_id: CurrentUserIdDep,
    upload_use_case: UploadAttachmentDep,
    corporate_repo: CorporateKnowledgeRepoDep,
    db_manager: Annotated[DatabaseManager, Depends(get_db_manager)],
    llm: Annotated[ChatOpenAI, Depends(get_generative_model)],
    embeddings: Annotated[OpenAIEmbeddings, Depends(get_embedding_model)],
    collection_id: Annotated[UUID, Form(...)],
    file: Annotated[UploadFile, File(...)],
    title: Annotated[str, Form()] = "",
    doc_number: Annotated[str | None, Form()] = None,
    effective_from: Annotated[date | None, Form()] = None,
    effective_to: Annotated[date | None, Form()] = None,
    supersedes_document_id: Annotated[UUID | None, Form()] = None,
    is_public: Annotated[bool, Form()] = True,
    allowed_departments: Annotated[str, Form()] = "",
) -> KnowledgeDocumentResponse:
    collection = await corporate_repo.get_collection(collection_id)
    if collection is None:
        raise EntityNotFoundError("KnowledgeCollection", collection_id)

    raw_content = await file.read()
    attachment: Attachment = await upload_use_case.execute(
        UploadAttachmentCommand(
            user_id=user_id,
            filename=file.filename or "document",
            content_type=file.content_type or "application/octet-stream",
            content=raw_content,
        ),
        defer_ingestion=True,
    )

    depts = tuple(d.strip() for d in allowed_departments.split(",") if d.strip())
    acl = AclPolicy(
        is_public=is_public,
        allowed_departments=depts or collection.acl.allowed_departments,
        allowed_roles=collection.acl.allowed_roles,
        required_clearance=collection.acl.required_clearance,
    )

    draft_doc = KnowledgeDocument(
        collection_id=collection.id,
        attachment_id=attachment.id,
        title=title.strip() or attachment.filename,
        domain_type=collection.domain_type,
        owner_id=user_id,
        doc_number=doc_number.strip() if doc_number else None,
        status="draft",
        effective_from=effective_from,
        effective_to=effective_to,
        supersedes_document_id=supersedes_document_id,
        acl=acl,
    )
    saved_draft = await corporate_repo.save_document(draft_doc)

    command = PublishKnowledgeDocumentCommand(
        collection_id=collection.id,
        attachment=attachment,
        raw_content=raw_content,
        title=saved_draft.title,
        owner_id=user_id,
        doc_number=saved_draft.doc_number,
        effective_from=effective_from,
        effective_to=effective_to,
        supersedes_document_id=supersedes_document_id,
        acl=acl,
        document_id=saved_draft.id,
    )

    background_tasks.add_task(
        _run_background_publish,
        command=command,
        db_manager=db_manager,
        llm=llm,
        embeddings=embeddings,
    )

    return _to_document_response(saved_draft)


@router.patch(
    "/documents/{document_id}/archive",
    response_model=KnowledgeDocumentResponse,
    summary="Перевести документ Базы Знаний в архив",
)
async def archive_knowledge_document(
    document_id: UUID,
    corporate_repo: CorporateKnowledgeRepoDep,
) -> KnowledgeDocumentResponse:
    doc = await corporate_repo.get_document(document_id)
    if doc is None:
        raise EntityNotFoundError("KnowledgeDocument", document_id)
    doc.status = "archived"
    saved = await corporate_repo.save_document(doc)
    return _to_document_response(saved)


@router.delete(
    "/collections/{collection_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить коллекцию Базы Знаний вместе со всеми документами и файлами",
)
async def delete_collection(
    collection_id: UUID,
    access: AccessContextDep,
    corp_repo: CorporateKnowledgeRepoDep,
    attachment_repo: AttachmentRepoDep,
    storage: FileStorageDep,
) -> None:
    collection = await corp_repo.get_collection(collection_id)
    if collection is None:
        raise EntityNotFoundError("KnowledgeCollection", collection_id)
    if not collection.acl.is_public and collection.owner_id != access.user_id:
        raise DomainValidationError("Нет прав на удаление чужой приватной коллекции.")

    docs = await corp_repo.list_documents(access=access, collection_id=collection_id)
    attachment_ids = [doc.attachment_id for doc in docs]

    await corp_repo.delete_collection(collection_id)
    await _cleanup_attachments(
        attachment_ids=attachment_ids,
        attachment_repo=attachment_repo,
        storage=storage,
    )


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Полностью удалить документ из Базы Знаний вместе с файлом на диске",
)
async def delete_document(
    document_id: UUID,
    access: AccessContextDep,
    corp_repo: CorporateKnowledgeRepoDep,
    attachment_repo: AttachmentRepoDep,
    storage: FileStorageDep,
) -> None:
    document = await corp_repo.get_document(document_id)
    if document is None:
        raise EntityNotFoundError("KnowledgeDocument", document_id)
    if not document.acl.is_public and document.owner_id != access.user_id:
        raise DomainValidationError("Нет прав на удаление чужой приватного документа.")

    attachment_id = document.attachment_id
    await corp_repo.delete_document(document_id)
    await _cleanup_attachments(
        attachment_ids=[attachment_id],
        attachment_repo=attachment_repo,
        storage=storage,
    )
