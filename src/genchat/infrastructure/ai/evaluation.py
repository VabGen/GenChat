# src/genchat/infrastructure/ai/evaluation.py

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from genchat.domain import (
    ContextualChunk,
    KnowledgeRelation,
    LogicalRule,
    QueryStrategy,
    RetrievalEvaluation,
)


class _RouteDecisionSchema(BaseModel):
    strategy: QueryStrategy = Field(
        description=(
            "Выбери стратегию: 'rag' для поиска фактов/текста, "
            "'graph' для поиска связей и зависимостей между сущностями, "
            "'kag' для дедуктивного вывода по правилам/условиям/исключениям, "
            "'hybrid' если нужны и текст, и связи, и логика."
        )
    )
    seed_terms: list[str] = Field(
        default_factory=list,
        description="Ключевые сущности, термины и понятия из вопроса для обхода графа знаний.",
    )


class _EvaluationDecisionSchema(BaseModel):
    relevance_score: float = Field(
        ge=0.0, le=1.0, description="Релевантность найденного контекста вопросу (0..1)"
    )
    coverage_score: float = Field(
        ge=0.0, le=1.0, description="Полнота покрытия всех аспектов вопроса (0..1)"
    )
    is_sufficient: bool = Field(
        description="Достаточно ли этих данных для точного ответа без домыслов"
    )
    critique: str = Field(
        default="",
        description="Краткое пояснение, чего не хватает (если is_sufficient=False)",
    )


class LlmQueryRouter:
    """Классификатор типа запроса: RAG (текст), GraphRAG (связи), KAG (логика) или Hybrid."""

    def __init__(self, llm: ChatOpenAI) -> None:
        self._structured_llm = llm.with_structured_output(
            _RouteDecisionSchema
        ).with_config(
            tags=["internal_llm"],
            run_name="internal_query_router",
        )

    async def classify(self, query: str) -> tuple[QueryStrategy, list[str]]:
        prompt = (
            "Определи оптимальный режим поиска по базе знаний для вопроса пользователя:\n"
            "- 'rag' — поиск текстовых фактов, определений, цитат (широта).\n"
            "- 'graph' — поиск связей, зависимостей, участников, цепочек влияния (GraphRAG).\n"
            "- 'kag' — логический вывод по условиям, правилам, ограничениям, исключениям ('если... то...') (глубина).\n"
            "- 'hybrid' — комплексный вопрос, требующий нескольких источников одновременно.\n\n"
            f"Вопрос пользователя: {query}"
        )
        decision: _RouteDecisionSchema = await self._structured_llm.ainvoke(prompt)  # type: ignore[assignment]
        return decision.strategy, decision.seed_terms


class LlmRetrievalEvaluator:
    """Столп 5 (Evaluation): Самопроверка релевантности и полноты извлечённого контекста."""

    def __init__(self, llm: ChatOpenAI) -> None:
        self._structured_llm = llm.with_structured_output(
            _EvaluationDecisionSchema
        ).with_config(
            tags=["internal_llm"],
            run_name="internal_retrieval_evaluator",
        )

    async def evaluate(
        self,
        *,
        query: str,
        strategy: QueryStrategy,
        chunks: list[ContextualChunk],
        relations: list[KnowledgeRelation],
        rules: list[LogicalRule],
    ) -> RetrievalEvaluation:
        if not chunks and not relations and not rules:
            return RetrievalEvaluation(
                relevance_score=0.0,
                coverage_score=0.0,
                is_sufficient=False,
                critique="По запросу не найдено ни текстовых фрагментов, ни связей, ни правил.",
            )

        chunks_preview = (
            "\n".join(
                f"- [Чанк {c.chunk_index}] {c.contextualized_text[:350]}"
                for c in chunks[:5]
            )
            or "Нет"
        )
        relations_preview = (
            "\n".join(
                f"- {r.source_entity} --[{r.relation_type}]--> {r.target_entity}"
                for r in relations[:8]
            )
            or "Нет"
        )
        rules_preview = (
            "\n".join(f"- ЕСЛИ {r.premise} ТО {r.conclusion}" for r in rules[:6])
            or "Нет"
        )

        prompt = (
            f"Оцени качество найденного контекста (стратегия: {strategy}) для ответа на вопрос.\n"
            f"Вопрос: {query}\n\n"
            f"Найденные фрагменты (RAG):\n{chunks_preview}\n\n"
            f"Найденные связи (GraphRAG):\n{relations_preview}\n\n"
            f"Найденные логические правила (KAG):\n{rules_preview}\n\n"
            "Будь строгим: если вопрос касается связей или условий, а в контексте только общие фразы, ставь is_sufficient=False."
        )
        result: _EvaluationDecisionSchema = await self._structured_llm.ainvoke(prompt)  # type: ignore[assignment]
        return RetrievalEvaluation(
            relevance_score=result.relevance_score,
            coverage_score=result.coverage_score,
            is_sufficient=result.is_sufficient,
            critique=result.critique,
        )
