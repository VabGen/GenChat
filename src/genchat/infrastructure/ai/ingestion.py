# src/genchat/infrastructure/ai/ingestion.py

import asyncio
from uuid import uuid7

from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from pydantic import BaseModel, Field

from genchat.application.interfaces import KnowledgeRepository
from genchat.domain import (
    Attachment,
    ContextualChunk,
    KnowledgeDocument,
    KnowledgeEntity,
    KnowledgeRelation,
    LogicalRule,
)


class _ExtractedEntitySchema(BaseModel):
    name: str = Field(
        description="Каноническое название сущности, нормы ТНПА, органа или объекта"
    )
    entity_type: str = Field(
        description="Тип: Организация, Документ, Норма_ТНПА, Термин, Условие, Роль, Система"
    )
    description: str = Field(
        default="", description="Краткое пояснение в контексте документа"
    )


class _ExtractedRelationSchema(BaseModel):
    source: str = Field(description="Исходная сущность")
    relation: str = Field(
        description="Тип связи: РЕГЛАМЕНТИРУЕТ, ТРЕБУЕТ, ССЫЛАЕТСЯ_НА, ОТВЕТСТВЕНЕН_ЗА, ЗАПРЕЩАЕТ, ВХОДИТ_В"
    )
    target: str = Field(description="Целевая сущность")
    evidence: str = Field(default="", description="Краткая цитата из фрагмента")


class _ExtractedRuleSchema(BaseModel):
    premise: str = Field(description="Условие или предпосылка (ЕСЛИ ...)")
    conclusion: str = Field(description="Следствие, требование или действие (ТО ...)")
    exceptions: str | None = Field(
        default=None, description="Исключения и оговорки (КРОМЕ / ЗА ИСКЛЮЧЕНИЕМ ...)"
    )


class _ChunkAnalysisOutput(BaseModel):
    contextual_header: str = Field(
        description="1-2 предложения, связывающие этот фрагмент с общим контекстом всего документа"
    )
    entities: list[_ExtractedEntitySchema] = Field(default_factory=list)
    relations: list[_ExtractedRelationSchema] = Field(default_factory=list)
    logical_rules: list[_ExtractedRuleSchema] = Field(default_factory=list)


def split_text_into_chunks(
    text: str,
    chunk_size: int = 2000,
    overlap: int = 250,
) -> list[str]:
    """Разбивает текст на перекрывающиеся смысловые фрагменты."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    text_len = len(cleaned)

    while start < text_len:
        end = min(start + chunk_size, text_len)
        if end < text_len:
            split_pos = cleaned.rfind("\n\n", start + chunk_size // 2, end)
            if split_pos == -1:
                split_pos = cleaned.rfind(". ", start + chunk_size // 2, end)
            if split_pos != -1:
                end = split_pos + 1

        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= text_len:
            break
        start = max(end - overlap, start + 1)

    return chunks


def _build_citation(
    knowledge_document: KnowledgeDocument | None,
    filename: str,
    chunk_idx: int,
) -> str:
    """Формирует проверяемую ссылку-цитату на источник знаний."""
    if knowledge_document is None:
        return f"{filename}, фрагмент {chunk_idx + 1}"
    doc_ref = (
        f"{knowledge_document.title} (№ {knowledge_document.doc_number})"
        if knowledge_document.doc_number
        else knowledge_document.title
    )
    return f"{doc_ref}, фрагмент {chunk_idx + 1}"


class ContextualIngestionServiceImpl:
    """Конвейер индексации: Contextual Retrieval + GraphRAG + KAG + Qwen3-Embedding-8B."""

    def __init__(
        self,
        *,
        llm: ChatOpenAI,
        embeddings: OpenAIEmbeddings,
        repository: KnowledgeRepository,
        chunk_size: int = 2000,
        overlap: int = 250,
        max_concurrency: int = 8,
    ) -> None:
        self._structured_llm = llm.with_structured_output(
            _ChunkAnalysisOutput
        ).with_config(
            tags=["internal_llm"],
            run_name="internal_chunk_ingestion",
        )
        self._embeddings = embeddings
        self._repository = repository
        self._chunk_size = chunk_size
        self._overlap = overlap
        self._semaphore = asyncio.Semaphore(max_concurrency)

    async def ingest(
        self,
        attachment: Attachment,
        *,
        knowledge_document: KnowledgeDocument | None = None,
    ) -> None:
        """Индексирует документ (оперативный файл или документ корпоративной БЗ)."""
        if not attachment.extracted_text or not attachment.extracted_text.strip():
            return

        raw_chunks = split_text_into_chunks(
            attachment.extracted_text,
            chunk_size=self._chunk_size,
            overlap=self._overlap,
        )
        if not raw_chunks:
            return

        doc_summary_context = attachment.extracted_text[:4500]
        domain_hint = ""
        if knowledge_document is not None:
            if knowledge_document.domain_type == "tnpa":
                domain_hint = (
                    "Это нормативный документ / инструкция (ТНПА). Особое внимание удели "
                    "строгим правилам (ЕСЛИ -> ТО -> КРОМЕ), срокам, компетенциям и ссылкам на пункты.\n"
                )
            elif knowledge_document.domain_type == "style_exemplar":
                domain_hint = (
                    "Это эталонный образец официального письма. Выдели предмет обращения, "
                    "типовые правовые аргументы и речевые конструкции.\n"
                )

        async def analyze_single_chunk(
            idx: int, chunk_text: str
        ) -> tuple[int, str, _ChunkAnalysisOutput]:
            prompt = (
                "Ты — аналитик корпоративной базы знаний. Проанализируй фрагмент документа "
                f"'{attachment.filename}' в контексте всего документа.\n"
                f"{domain_hint}\n"
                f"Начало документа (общий контекст):\n---\n{doc_summary_context}\n---\n\n"
                f"Текущий фрагмент #{idx + 1}:\n---\n{chunk_text}\n---\n\n"
                "Задача:\n"
                "1. Напиши краткий contextual_header (1-2 предложения), поясняющий место этого фрагмента в документе.\n"
                "2. Извлеки ключевые сущности (entities) и связи между ними (relations).\n"
                "3. Извлеки формализованные логические правила/условия (logical_rules: ЕСЛИ -> ТО -> КРОМЕ)."
            )
            async with self._semaphore:
                analysis: _ChunkAnalysisOutput = await self._structured_llm.ainvoke(
                    prompt
                )  # type: ignore[assignment]
            return idx, chunk_text, analysis

        analyzed_items = await asyncio.gather(
            *[analyze_single_chunk(idx, text) for idx, text in enumerate(raw_chunks)]
        )

        contextualized_texts = [
            f"{analysis.contextual_header}\n\n{chunk_text}"
            if analysis.contextual_header
            else chunk_text
            for _, chunk_text, analysis in analyzed_items
        ]
        vectors = await self._embeddings.aembed_documents(contextualized_texts)

        collection_id = knowledge_document.collection_id if knowledge_document else None
        kb_doc_id = knowledge_document.id if knowledge_document else None
        domain_type = knowledge_document.domain_type if knowledge_document else None

        domain_chunks: list[ContextualChunk] = []
        domain_entities: list[KnowledgeEntity] = []
        domain_relations: list[KnowledgeRelation] = []
        domain_rules: list[LogicalRule] = []
        seen_entity_keys: set[tuple[str, str]] = set()

        for (idx, chunk_text, analysis), vector in zip(
            analyzed_items, vectors, strict=True
        ):
            chunk_id = uuid7()
            citation = _build_citation(knowledge_document, attachment.filename, idx)

            domain_chunks.append(
                ContextualChunk(
                    id=chunk_id,
                    attachment_id=attachment.id,
                    user_id=attachment.user_id,
                    chunk_index=idx,
                    content=chunk_text,
                    contextual_header=analysis.contextual_header.strip(),
                    embedding=tuple(vector),
                    collection_id=collection_id,
                    knowledge_document_id=kb_doc_id,
                    domain_type=domain_type,
                    source_citation=citation,
                )
            )

            for ent in analysis.entities:
                clean_name = ent.name.strip()
                clean_type = ent.entity_type.strip() or "Сущность"
                key = (clean_name.lower(), clean_type.lower())
                if clean_name and key not in seen_entity_keys:
                    seen_entity_keys.add(key)
                    domain_entities.append(
                        KnowledgeEntity(
                            attachment_id=attachment.id,
                            user_id=attachment.user_id,
                            name=clean_name,
                            entity_type=clean_type,
                            description=ent.description.strip(),
                            collection_id=collection_id,
                            knowledge_document_id=kb_doc_id,
                        )
                    )

            for rel in analysis.relations:
                if rel.source.strip() and rel.target.strip():
                    domain_relations.append(
                        KnowledgeRelation(
                            attachment_id=attachment.id,
                            user_id=attachment.user_id,
                            source_entity=rel.source.strip(),
                            relation_type=rel.relation.strip() or "СВЯЗАН_С",
                            target_entity=rel.target.strip(),
                            evidence=rel.evidence.strip(),
                            source_chunk_id=chunk_id,
                            collection_id=collection_id,
                            knowledge_document_id=kb_doc_id,
                        )
                    )

            for rule in analysis.logical_rules:
                if rule.premise.strip() and rule.conclusion.strip():
                    domain_rules.append(
                        LogicalRule(
                            attachment_id=attachment.id,
                            user_id=attachment.user_id,
                            premise=rule.premise.strip(),
                            conclusion=rule.conclusion.strip(),
                            exceptions=(
                                rule.exceptions.strip() if rule.exceptions else None
                            ),
                            source_chunk_id=chunk_id,
                            collection_id=collection_id,
                            knowledge_document_id=kb_doc_id,
                            source_citation=citation,
                        )
                    )

        await self._repository.save_knowledge_bundle(
            chunks=domain_chunks,
            entities=domain_entities,
            relations=domain_relations,
            rules=domain_rules,
        )
