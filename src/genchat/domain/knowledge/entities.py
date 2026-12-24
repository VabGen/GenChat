# domain/knowledge/entities.py

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid7

from genchat.domain.knowledge.collections import (
    DocumentStyleProfile,
    KnowledgeDomainType,
)

QueryStrategy = Literal["rag", "graph", "kag", "hybrid"]


@dataclass(frozen=True, slots=True)
class ContextualChunk:
    """Фрагмент документа, обогащённый глобальным контекстом (Contextual Ingestion)."""

    attachment_id: UUID
    user_id: str
    chunk_index: int
    content: str
    contextual_header: str
    embedding: tuple[float, ...] = ()
    collection_id: UUID | None = None
    knowledge_document_id: UUID | None = None
    domain_type: KnowledgeDomainType | None = None
    source_citation: str = ""
    id: UUID = field(default_factory=uuid7)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def contextualized_text(self) -> str:
        """Возвращает текст с контекстным заголовком для векторизации и BM25."""
        if not self.contextual_header:
            return self.content
        return f"{self.contextual_header}\n\n{self.content}"


@dataclass(frozen=True, slots=True)
class KnowledgeEntity:
    """Узел графа знаний (сущность, термин, норма ТНПА, субъект)."""

    attachment_id: UUID
    user_id: str
    name: str
    entity_type: str
    description: str = ""
    collection_id: UUID | None = None
    knowledge_document_id: UUID | None = None
    id: UUID = field(default_factory=uuid7)


@dataclass(frozen=True, slots=True)
class KnowledgeRelation:
    """Направленная связь (триплет) между двумя узлами графа знаний (GraphRAG)."""

    attachment_id: UUID
    user_id: str
    source_entity: str
    relation_type: str
    target_entity: str
    evidence: str = ""
    source_chunk_id: UUID | None = None
    collection_id: UUID | None = None
    knowledge_document_id: UUID | None = None
    id: UUID = field(default_factory=uuid7)


@dataclass(frozen=True, slots=True)
class LogicalRule:
    """Формализованное логическое правило или норма для дедуктивного вывода (KAG)."""

    attachment_id: UUID
    user_id: str
    premise: str
    conclusion: str
    exceptions: str | None = None
    source_chunk_id: UUID | None = None
    collection_id: UUID | None = None
    knowledge_document_id: UUID | None = None
    source_citation: str = ""
    id: UUID = field(default_factory=uuid7)


@dataclass(frozen=True, slots=True)
class RetrievalEvaluation:
    """Результат оценки качества найденного контекста (Evaluation)."""

    relevance_score: float
    coverage_score: float
    is_sufficient: bool
    critique: str = ""


@dataclass(frozen=True, slots=True)
class HybridKnowledgeContext:
    """Итоговый структурированный контекст с цитированием и профилем оформления."""

    strategy: QueryStrategy
    chunks: list[ContextualChunk] = field(default_factory=list)
    relations: list[KnowledgeRelation] = field(default_factory=list)
    logical_rules: list[LogicalRule] = field(default_factory=list)
    style_profiles: list[DocumentStyleProfile] = field(default_factory=list)
    evaluation: RetrievalEvaluation | None = None
