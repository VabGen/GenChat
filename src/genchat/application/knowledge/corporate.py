# src/genchat/application/knowledge/corporate.py

from dataclasses import dataclass
from datetime import date
from typing import Protocol
from uuid import UUID, uuid7

from genchat.application.interfaces import (
    CorporateKnowledgeRepository,
    KnowledgeIngestionService,
    QueryRouter,
    RetrievalEvaluator,
)
from genchat.application.knowledge.search import EmbedQueryFn
from genchat.domain import (
    AccessContext,
    AclPolicy,
    Attachment,
    ContextualChunk,
    DocumentStyleProfile,
    EntityNotFoundError,
    HybridKnowledgeContext,
    KnowledgeDocument,
    KnowledgeDomainType,
    KnowledgeRelation,
    LogicalRule,
)


class StyleExtractorPort(Protocol):
    """Порт извлечения физического и речевого стиля документа (.docx / инструкции)."""

    async def extract_profile(
        self,
        *,
        content: bytes | None,
        content_type: str,
        extracted_text: str,
    ) -> DocumentStyleProfile: ...


@dataclass(frozen=True, slots=True)
class PublishKnowledgeDocumentCommand:
    """Входные параметры для публикации документа в корпоративную Базу Знаний."""

    collection_id: UUID
    attachment: Attachment
    raw_content: bytes | None
    title: str
    owner_id: str
    doc_number: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    supersedes_document_id: UUID | None = None
    acl: AclPolicy | None = None
    document_id: UUID | None = None


class PublishKnowledgeDocumentUseCase:
    """Публикует ТНПА, инструкцию или эталон письма в БЗ с версионированием и стилем Word."""

    def __init__(
        self,
        *,
        corporate_repo: CorporateKnowledgeRepository,
        ingestion_service: KnowledgeIngestionService,
        style_extractor: StyleExtractorPort | None = None,
    ) -> None:
        self._corporate_repo = corporate_repo
        self._ingestion_service = ingestion_service
        self._style_extractor = style_extractor

    async def execute(
        self, command: PublishKnowledgeDocumentCommand
    ) -> KnowledgeDocument:
        collection = await self._corporate_repo.get_collection(command.collection_id)
        if collection is None:
            raise EntityNotFoundError("KnowledgeCollection", command.collection_id)

        version = 1
        if command.supersedes_document_id is not None:
            old_doc = await self._corporate_repo.get_document(
                command.supersedes_document_id
            )
            if old_doc is not None:
                version = old_doc.version + 1
                old_doc.deprecate()
                await self._corporate_repo.save_document(old_doc)

        style_profile: DocumentStyleProfile | None = collection.default_style
        if (
            self._style_extractor is not None
            and command.attachment.extracted_text
            and collection.domain_type in ("style_exemplar", "tnpa")
        ):
            style_profile = await self._style_extractor.extract_profile(
                content=command.raw_content,
                content_type=command.attachment.content_type,
                extracted_text=command.attachment.extracted_text,
            )

        document = KnowledgeDocument(
            id=command.document_id or uuid7(),
            collection_id=collection.id,
            attachment_id=command.attachment.id,
            title=command.title.strip() or command.attachment.filename,
            domain_type=collection.domain_type,
            owner_id=command.owner_id,
            doc_number=command.doc_number,
            version=version,
            status="draft",
            effective_from=command.effective_from,
            effective_to=command.effective_to,
            supersedes_document_id=command.supersedes_document_id,
            acl=command.acl or collection.acl,
            style_profile=style_profile,
        )
        await self._corporate_repo.save_document(document)

        await self._ingestion_service.ingest(
            command.attachment,
            knowledge_document=document,
        )

        document.activate()
        await self._corporate_repo.save_document(document)
        return document


@dataclass(frozen=True, slots=True)
class CorporateSearchQuery:
    """Параметры ACL-поиска по корпоративной Базе Знаний."""

    query: str
    access: AccessContext
    domain_types: list[KnowledgeDomainType] | None = None
    collection_ids: list[UUID] | None = None
    as_of_date: date | None = None
    top_k: int = 6


@dataclass(frozen=True, slots=True)
class CorrespondenceReplyContext:
    """Двухпоточный контекст для подготовки ответа на входящий документ."""

    normative_context: HybridKnowledgeContext
    style_exemplars: list[ContextualChunk]
    style_profiles: list[DocumentStyleProfile]


class CorporateKnowledgeSearchUseCase:
    """ACL-поиск по ТНПА/справочникам и двухпоточный подбор стиля для ответов на письма."""

    def __init__(
        self,
        *,
        corporate_repo: CorporateKnowledgeRepository,
        router: QueryRouter,
        evaluator: RetrievalEvaluator,
        embed_query: EmbedQueryFn,
    ) -> None:
        self._corporate_repo = corporate_repo
        self._router = router
        self._evaluator = evaluator
        self._embed_query = embed_query

    async def search(self, request: CorporateSearchQuery) -> HybridKnowledgeContext:
        """Выполняет ACL-защищённый 5-столповый поиск по действующим документам БЗ."""
        strategy, seed_terms = await self._router.classify(request.query)
        query_embedding = await self._embed_query(request.query)

        chunks = await self._corporate_repo.search_accessible_chunks(
            access=request.access,
            query_text=request.query,
            query_embedding=query_embedding,
            domain_types=request.domain_types,
            collection_ids=request.collection_ids,
            as_of_date=request.as_of_date,
            limit=request.top_k,
        )

        relations: list[KnowledgeRelation] = []
        if strategy in ("graph", "hybrid"):
            relations = await self._corporate_repo.traverse_accessible_graph(
                access=request.access,
                seed_terms=seed_terms or [request.query],
                domain_types=request.domain_types,
                collection_ids=request.collection_ids,
                as_of_date=request.as_of_date,
                max_hops=2,
                limit=12,
            )

        rules: list[LogicalRule] = []
        if strategy in ("kag", "hybrid"):
            rules = await self._corporate_repo.search_accessible_rules(
                access=request.access,
                query_text=request.query,
                domain_types=request.domain_types,
                collection_ids=request.collection_ids,
                as_of_date=request.as_of_date,
                limit=8,
            )

        evaluation = await self._evaluator.evaluate(
            query=request.query,
            strategy=strategy,
            chunks=chunks,
            relations=relations,
            rules=rules,
        )

        style_profiles = await self._corporate_repo.get_accessible_style_profiles(
            access=request.access,
            collection_ids=request.collection_ids,
            limit=2,
        )

        return HybridKnowledgeContext(
            strategy=strategy,
            chunks=chunks,
            relations=relations,
            logical_rules=rules,
            style_profiles=style_profiles,
            evaluation=evaluation,
        )

    async def prepare_correspondence_context(
        self,
        *,
        incoming_summary: str,
        access: AccessContext,
        as_of_date: date | None = None,
    ) -> CorrespondenceReplyContext:
        """Двухпоточный поиск: (1) нормы ТНПА/инструкции + (2) эталоны стиля исходящих писем."""
        normative_context = await self.search(
            CorporateSearchQuery(
                query=incoming_summary,
                access=access,
                domain_types=["tnpa", "reference"],
                as_of_date=as_of_date,
                top_k=6,
            )
        )

        query_embedding = await self._embed_query(incoming_summary)
        style_exemplars = await self._corporate_repo.search_accessible_chunks(
            access=access,
            query_text=incoming_summary,
            query_embedding=query_embedding,
            domain_types=["style_exemplar"],
            as_of_date=as_of_date,
            limit=3,
        )
        style_profiles = await self._corporate_repo.get_accessible_style_profiles(
            access=access,
            limit=3,
        )

        return CorrespondenceReplyContext(
            normative_context=normative_context,
            style_exemplars=style_exemplars,
            style_profiles=style_profiles,
        )
