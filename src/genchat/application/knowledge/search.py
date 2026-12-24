# src/genchat/application/knowledge/search.py

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from genchat.application.interfaces import (
    KnowledgeRepository,
    QueryRouter,
    RetrievalEvaluator,
)
from genchat.domain import (
    ContextualChunk,
    HybridKnowledgeContext,
    KnowledgeRelation,
    LogicalRule,
    QueryStrategy,
)

EmbedQueryFn = Callable[[str], Awaitable[list[float]]]


@dataclass(frozen=True, slots=True)
class HybridSearchQuery:
    """Входные параметры для поиска по гибридной базе знаний."""

    query: str
    attachment_ids: list[UUID]
    forced_strategy: QueryStrategy | None = None
    top_k_chunks: int = 6


class HybridKnowledgeSearchUseCase:
    """Оркестратор 5 столпов: Routing -> Hybrid RAG / GraphRAG / KAG -> Evaluation."""

    def __init__(
        self,
        *,
        repository: KnowledgeRepository,
        router: QueryRouter,
        evaluator: RetrievalEvaluator,
        embed_query: EmbedQueryFn,
    ) -> None:
        self._repository = repository
        self._router = router
        self._evaluator = evaluator
        self._embed_query = embed_query

    async def execute(self, request: HybridSearchQuery) -> HybridKnowledgeContext:
        """Выполняет маршрутизацию, извлечение и оценку качества знаний."""
        if not request.attachment_ids:
            return HybridKnowledgeContext(strategy="rag")

        if request.forced_strategy is not None:
            strategy: QueryStrategy = request.forced_strategy
            seed_terms = [request.query]
        else:
            strategy, seed_terms = await self._router.classify(request.query)

        chunks, relations, rules = await self._retrieve_by_strategy(
            strategy=strategy,
            query=request.query,
            seed_terms=seed_terms or [request.query],
            attachment_ids=request.attachment_ids,
            top_k=request.top_k_chunks,
        )

        evaluation = await self._evaluator.evaluate(
            query=request.query,
            strategy=strategy,
            chunks=chunks,
            relations=relations,
            rules=rules,
        )

        # Если узкой стратегии не хватило — автоматически расширяем до полного hybrid
        if not evaluation.is_sufficient and strategy != "hybrid":
            strategy = "hybrid"
            chunks, relations, rules = await self._retrieve_by_strategy(
                strategy="hybrid",
                query=request.query,
                seed_terms=seed_terms or [request.query],
                attachment_ids=request.attachment_ids,
                top_k=request.top_k_chunks,
            )
            evaluation = await self._evaluator.evaluate(
                query=request.query,
                strategy=strategy,
                chunks=chunks,
                relations=relations,
                rules=rules,
            )

        return HybridKnowledgeContext(
            strategy=strategy,
            chunks=chunks,
            relations=relations,
            logical_rules=rules,
            evaluation=evaluation,
        )

    async def _retrieve_by_strategy(
        self,
        *,
        strategy: QueryStrategy,
        query: str,
        seed_terms: list[str],
        attachment_ids: list[UUID],
        top_k: int,
    ) -> tuple[list[ContextualChunk], list[KnowledgeRelation], list[LogicalRule]]:
        query_embedding = await self._embed_query(query)

        if strategy == "rag":
            chunks = await self._repository.hybrid_search_chunks(
                query_text=query,
                query_embedding=query_embedding,
                attachment_ids=attachment_ids,
                limit=top_k,
            )
            return chunks, [], []

        if strategy == "graph":
            chunks = await self._repository.hybrid_search_chunks(
                query_text=query,
                query_embedding=query_embedding,
                attachment_ids=attachment_ids,
                limit=max(3, top_k // 2),
            )
            relations = await self._repository.traverse_graph(
                seed_terms=seed_terms,
                attachment_ids=attachment_ids,
                max_hops=2,
                limit=12,
            )
            return chunks, relations, []

        if strategy == "kag":
            chunks = await self._repository.hybrid_search_chunks(
                query_text=query,
                query_embedding=query_embedding,
                attachment_ids=attachment_ids,
                limit=max(3, top_k // 2),
            )
            rules = await self._repository.search_logical_rules(
                query_text=query,
                attachment_ids=attachment_ids,
                limit=8,
            )
            return chunks, [], rules

        # strategy == "hybrid": последовательно опрашиваем все 3 столпа в рамках одной AsyncSession
        chunks = await self._repository.hybrid_search_chunks(
            query_text=query,
            query_embedding=query_embedding,
            attachment_ids=attachment_ids,
            limit=top_k,
        )
        relations = await self._repository.traverse_graph(
            seed_terms=seed_terms,
            attachment_ids=attachment_ids,
            max_hops=2,
            limit=12,
        )
        rules = await self._repository.search_logical_rules(
            query_text=query,
            attachment_ids=attachment_ids,
            limit=8,
        )
        return chunks, relations, rules
