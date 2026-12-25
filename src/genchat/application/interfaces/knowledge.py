# src/genchat/application/interfaces/knowledge.py

from datetime import date
from typing import Protocol
from uuid import UUID

from genchat.domain import (
    AccessContext,
    Attachment,
    ContextualChunk,
    DocumentStyleProfile,
    KnowledgeCollection,
    KnowledgeDocument,
    KnowledgeDomainType,
    KnowledgeEntity,
    KnowledgeLifecycleStatus,
    KnowledgeRelation,
    LogicalRule,
    QueryStrategy,
    RetrievalEvaluation,
)


class KnowledgeRepository(Protocol):
    """Порт хранилища знаний (оперативные вложения + корпоративная База Знаний)."""

    async def save_knowledge_bundle(
        self,
        *,
        chunks: list[ContextualChunk],
        entities: list[KnowledgeEntity],
        relations: list[KnowledgeRelation],
        rules: list[LogicalRule],
    ) -> None:
        """Атомарно сохраняет векторы, узлы графа, связи и логические правила."""
        ...

    async def hybrid_search_chunks(
        self,
        *,
        query_text: str,
        query_embedding: list[float],
        attachment_ids: list[UUID],
        limit: int = 6,
    ) -> list[ContextualChunk]:
        """Выполняет гибридный поиск (Vector + PostgreSQL FTS с RRF) по вложениям сессии."""
        ...

    async def traverse_graph(
        self,
        *,
        seed_terms: list[str],
        attachment_ids: list[UUID],
        max_hops: int = 2,
        limit: int = 12,
    ) -> list[KnowledgeRelation]:
        """Обходит граф связей (GraphRAG) на глубину max_hops от найденных сущностей."""
        ...

    async def search_logical_rules(
        self,
        *,
        query_text: str,
        attachment_ids: list[UUID],
        limit: int = 8,
    ) -> list[LogicalRule]:
        """Извлекает формализованные логические правила (KAG) по условиям запроса."""
        ...


class CorporateKnowledgeRepository(Protocol):
    """Порт управляемой корпоративной Базы Знаний с ACL и версионированием."""

    async def create_collection(
        self, collection: KnowledgeCollection
    ) -> KnowledgeCollection:
        """Создаёт новый контур (коллекцию) корпоративной Базы Знаний."""
        ...

    async def list_accessible_collections(
        self, access: AccessContext
    ) -> list[KnowledgeCollection]:
        """Возвращает коллекции, доступные пользователю с учётом ACL."""
        ...

    async def get_collection(self, collection_id: UUID) -> KnowledgeCollection | None:
        """Возвращает коллекцию по её идентификатору."""
        ...

    async def save_document(self, document: KnowledgeDocument) -> KnowledgeDocument:
        """Сохраняет или обновляет карточку документа в Базе Знаний."""
        ...

    async def get_document(self, document_id: UUID) -> KnowledgeDocument | None:
        """Возвращает документ Базы Знаний по его идентификатору."""
        ...

    async def list_documents(
        self,
        *,
        access: AccessContext,
        collection_id: UUID | None = None,
        domain_type: KnowledgeDomainType | None = None,
        status: KnowledgeLifecycleStatus | None = None,
    ) -> list[KnowledgeDocument]:
        """Возвращает список документов БЗ с фильтрацией по ACL, домену и статусу."""
        ...

    async def search_accessible_chunks(
        self,
        *,
        access: AccessContext,
        query_text: str,
        query_embedding: list[float],
        domain_types: list[KnowledgeDomainType] | None = None,
        collection_ids: list[UUID] | None = None,
        as_of_date: date | None = None,
        limit: int = 6,
    ) -> list[ContextualChunk]:
        """Гибридный поиск по активным и действующим на дату документам БЗ с учётом ACL."""
        ...

    async def traverse_accessible_graph(
        self,
        *,
        access: AccessContext,
        seed_terms: list[str],
        domain_types: list[KnowledgeDomainType] | None = None,
        collection_ids: list[UUID] | None = None,
        as_of_date: date | None = None,
        max_hops: int = 2,
        limit: int = 12,
    ) -> list[KnowledgeRelation]:
        """Обход графа связей (GraphRAG) по доступным и действующим документам БЗ."""
        ...

    async def search_accessible_rules(
        self,
        *,
        access: AccessContext,
        query_text: str,
        domain_types: list[KnowledgeDomainType] | None = None,
        collection_ids: list[UUID] | None = None,
        as_of_date: date | None = None,
        limit: int = 8,
    ) -> list[LogicalRule]:
        """Поиск логических правил KAG по действующим ТНПА и инструкциям с учётом ACL."""
        ...

    async def get_accessible_style_profiles(
        self,
        *,
        access: AccessContext,
        collection_ids: list[UUID] | None = None,
        limit: int = 3,
    ) -> list[DocumentStyleProfile]:
        """Извлекает профили оформления (Word .docx и речевой стиль) из эталонов и инструкций."""
        ...

    async def delete_collection(self, collection_id: UUID) -> None:
        """Удаляет коллекцию и все связанные с ней документы и индексы."""
        ...

    async def delete_document(self, document_id: UUID) -> None:
        """Удаляет документ Базы Знаний и все его чанки, связи и правила."""
        ...


class KnowledgeIngestionService(Protocol):
    """Порт фонового конвейера контекстной индексации (Столп 1)."""

    async def ingest(
        self,
        attachment: Attachment,
        *,
        knowledge_document: KnowledgeDocument | None = None,
    ) -> None:
        """Разбивает документ на контекстные чанки, векторизует, строит граф и правила KAG."""
        ...


class QueryRouter(Protocol):
    """Порт классификатора запросов (RAG vs GraphRAG vs KAG vs Hybrid)."""

    async def classify(self, query: str) -> tuple[QueryStrategy, list[str]]:
        """Определяет оптимальную стратегию извлечения и ключевые сущности запроса."""
        ...


class RetrievalEvaluator(Protocol):
    """Порт оценки качества извлечённого контекста (Столп 5)."""

    async def evaluate(
        self,
        *,
        query: str,
        strategy: QueryStrategy,
        chunks: list[ContextualChunk],
        relations: list[KnowledgeRelation],
        rules: list[LogicalRule],
    ) -> RetrievalEvaluation:
        """Оценивает релевантность и полноту найденного контекста."""
        ...
