# src/genchat/infrastructure/persistence/knowledge_repository.py

from collections import defaultdict
from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from genchat.domain import (
    ContextualChunk,
    KnowledgeEntity,
    KnowledgeRelation,
    LogicalRule,
)
from genchat.infrastructure.persistence.knowledge_models import (
    KnowledgeChunkModel,
    KnowledgeEntityModel,
    KnowledgeRelationModel,
    LogicalRuleModel,
)

RRF_K = 60


class SqlAlchemyKnowledgeRepository:
    """Реализация KnowledgeRepository для Hybrid RAG (RRF), GraphRAG и KAG."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save_knowledge_bundle(
        self,
        *,
        chunks: list[ContextualChunk],
        entities: list[KnowledgeEntity],
        relations: list[KnowledgeRelation],
        rules: list[LogicalRule],
    ) -> None:
        """Атомарно сохраняет все извлечённые знания документа в PostgreSQL."""
        for chunk in chunks:
            self._session.add(
                KnowledgeChunkModel(
                    id=chunk.id,
                    attachment_id=chunk.attachment_id,
                    collection_id=chunk.collection_id,
                    knowledge_document_id=chunk.knowledge_document_id,
                    domain_type=chunk.domain_type,
                    source_citation=chunk.source_citation,
                    user_id=chunk.user_id,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    contextual_header=chunk.contextual_header,
                    embedding=list(chunk.embedding),
                    created_at=chunk.created_at,
                )
            )

        for entity in entities:
            self._session.add(
                KnowledgeEntityModel(
                    id=entity.id,
                    attachment_id=entity.attachment_id,
                    collection_id=entity.collection_id,
                    knowledge_document_id=entity.knowledge_document_id,
                    user_id=entity.user_id,
                    name=entity.name,
                    entity_type=entity.entity_type,
                    description=entity.description,
                )
            )

        for rel in relations:
            self._session.add(
                KnowledgeRelationModel(
                    id=rel.id,
                    attachment_id=rel.attachment_id,
                    collection_id=rel.collection_id,
                    knowledge_document_id=rel.knowledge_document_id,
                    user_id=rel.user_id,
                    source_entity=rel.source_entity,
                    relation_type=rel.relation_type,
                    target_entity=rel.target_entity,
                    evidence=rel.evidence,
                    source_chunk_id=rel.source_chunk_id,
                )
            )

        for rule in rules:
            self._session.add(
                LogicalRuleModel(
                    id=rule.id,
                    attachment_id=rule.attachment_id,
                    collection_id=rule.collection_id,
                    knowledge_document_id=rule.knowledge_document_id,
                    source_citation=rule.source_citation,
                    user_id=rule.user_id,
                    premise=rule.premise,
                    conclusion=rule.conclusion,
                    exceptions=rule.exceptions,
                    source_chunk_id=rule.source_chunk_id,
                )
            )

        await self._session.commit()

    async def hybrid_search_chunks(
        self,
        *,
        query_text: str,
        query_embedding: list[float],
        attachment_ids: list[UUID],
        limit: int = 6,
    ) -> list[ContextualChunk]:
        """Столп 2 (RAG): Векторный поиск + FTS с Reciprocal Rank Fusion (RRF)."""
        if not attachment_ids:
            return []

        candidate_limit = max(limit * 3, 15)

        vec_stmt = (
            select(KnowledgeChunkModel)
            .where(KnowledgeChunkModel.attachment_id.in_(attachment_ids))
            .order_by(KnowledgeChunkModel.embedding.cosine_distance(query_embedding))
            .limit(candidate_limit)
        )
        vec_rows = list((await self._session.execute(vec_stmt)).scalars().all())

        searchable_col = func.concat(
            KnowledgeChunkModel.contextual_header,
            " ",
            KnowledgeChunkModel.content,
        )
        ts_vector = func.to_tsvector("russian", searchable_col)
        ts_query = func.plainto_tsquery("russian", query_text)
        fts_rank = func.ts_rank_cd(ts_vector, ts_query)

        fts_stmt = (
            select(KnowledgeChunkModel)
            .where(
                KnowledgeChunkModel.attachment_id.in_(attachment_ids),
                ts_vector.op("@@")(ts_query),
            )
            .order_by(fts_rank.desc())
            .limit(candidate_limit)
        )
        fts_rows = list((await self._session.execute(fts_stmt)).scalars().all())

        rrf_scores: dict[UUID, float] = defaultdict(float)
        models_by_id: dict[UUID, KnowledgeChunkModel] = {}

        for rank, row in enumerate(vec_rows, start=1):
            rrf_scores[row.id] += 1.0 / (RRF_K + rank)
            models_by_id[row.id] = row

        for rank, row in enumerate(fts_rows, start=1):
            rrf_scores[row.id] += 1.0 / (RRF_K + rank)
            models_by_id[row.id] = row

        sorted_ids = sorted(
            rrf_scores.keys(),
            key=lambda item_id: rrf_scores[item_id],
            reverse=True,
        )[:limit]

        return [self._chunk_to_domain(models_by_id[item_id]) for item_id in sorted_ids]

    async def traverse_graph(
        self,
        *,
        seed_terms: list[str],
        attachment_ids: list[UUID],
        max_hops: int = 2,
        limit: int = 12,
    ) -> list[KnowledgeRelation]:
        """Столп 3 (GraphRAG): Многошаговый обход связей в ширину (BFS)."""
        if not attachment_ids or not seed_terms:
            return []

        frontier = {term.strip() for term in seed_terms if term.strip()}
        visited_terms: set[str] = set()
        collected: dict[UUID, KnowledgeRelation] = {}

        for _hop in range(max_hops):
            if not frontier or len(collected) >= limit:
                break

            like_clauses = []
            for term in frontier:
                pattern = f"%{term}%"
                like_clauses.append(KnowledgeRelationModel.source_entity.ilike(pattern))
                like_clauses.append(KnowledgeRelationModel.target_entity.ilike(pattern))

            stmt = (
                select(KnowledgeRelationModel)
                .where(
                    KnowledgeRelationModel.attachment_id.in_(attachment_ids),
                    or_(*like_clauses),
                )
                .limit(limit)
            )
            rows = (await self._session.execute(stmt)).scalars().all()

            visited_terms.update(frontier)
            next_frontier: set[str] = set()

            for row in rows:
                if row.id not in collected:
                    collected[row.id] = self._relation_to_domain(row)
                if row.source_entity not in visited_terms:
                    next_frontier.add(row.source_entity)
                if row.target_entity not in visited_terms:
                    next_frontier.add(row.target_entity)
                if len(collected) >= limit:
                    break

            frontier = next_frontier

        return list(collected.values())

    async def search_logical_rules(
        self,
        *,
        query_text: str,
        attachment_ids: list[UUID],
        limit: int = 8,
    ) -> list[LogicalRule]:
        """Столп 4 (KAG): Поиск формализованных условий и следствий."""
        if not attachment_ids:
            return []

        rule_text = func.concat(
            LogicalRuleModel.premise,
            " ",
            LogicalRuleModel.conclusion,
            " ",
            func.coalesce(LogicalRuleModel.exceptions, ""),
        )
        ts_vector = func.to_tsvector("russian", rule_text)
        ts_query = func.plainto_tsquery("russian", query_text)
        rank = func.ts_rank_cd(ts_vector, ts_query)

        stmt = (
            select(LogicalRuleModel)
            .where(
                LogicalRuleModel.attachment_id.in_(attachment_ids),
                ts_vector.op("@@")(ts_query),
            )
            .order_by(rank.desc())
            .limit(limit)
        )
        rows = list((await self._session.execute(stmt)).scalars().all())

        if not rows:
            fallback_stmt = (
                select(LogicalRuleModel)
                .where(LogicalRuleModel.attachment_id.in_(attachment_ids))
                .limit(limit)
            )
            rows = list((await self._session.execute(fallback_stmt)).scalars().all())

        return [self._rule_to_domain(row) for row in rows]

    async def delete_by_attachment(self, attachment_id: UUID) -> None:
        for model_cls in (
            LogicalRuleModel,
            KnowledgeRelationModel,
            KnowledgeEntityModel,
            KnowledgeChunkModel,
        ):
            stmt = delete(model_cls).where(model_cls.attachment_id == attachment_id)
            await self._session.execute(stmt)
        await self._session.commit()

    @staticmethod
    def _chunk_to_domain(model: KnowledgeChunkModel) -> ContextualChunk:
        return ContextualChunk(
            id=model.id,
            attachment_id=model.attachment_id,
            user_id=model.user_id,
            chunk_index=model.chunk_index,
            content=model.content,
            contextual_header=model.contextual_header,
            collection_id=model.collection_id,
            knowledge_document_id=model.knowledge_document_id,
            domain_type=model.domain_type,  # type: ignore[arg-type]
            source_citation=model.source_citation,
            created_at=model.created_at,
        )

    @staticmethod
    def _relation_to_domain(model: KnowledgeRelationModel) -> KnowledgeRelation:
        return KnowledgeRelation(
            id=model.id,
            attachment_id=model.attachment_id,
            user_id=model.user_id,
            source_entity=model.source_entity,
            relation_type=model.relation_type,
            target_entity=model.target_entity,
            evidence=model.evidence,
            source_chunk_id=model.source_chunk_id,
            collection_id=model.collection_id,
            knowledge_document_id=model.knowledge_document_id,
        )

    @staticmethod
    def _rule_to_domain(model: LogicalRuleModel) -> LogicalRule:
        return LogicalRule(
            id=model.id,
            attachment_id=model.attachment_id,
            user_id=model.user_id,
            premise=model.premise,
            conclusion=model.conclusion,
            exceptions=model.exceptions,
            source_chunk_id=model.source_chunk_id,
            collection_id=model.collection_id,
            knowledge_document_id=model.knowledge_document_id,
            source_citation=model.source_citation,
        )
