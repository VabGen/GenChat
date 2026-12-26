# src/genchat/infrastructure/ai/ui_tools.py

from typing import Any
from uuid import uuid7

from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field


class _ChoiceOptionInput(BaseModel):
    id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Уникальный идентификатор опции (например: 'opt_1', 'approve', 'request_info').",
    )
    label: str = Field(
        ...,
        min_length=1,
        max_length=35,
        description="Короткий заголовок кнопки выбора (до 25-35 символов, без нумерации '1.').",
    )
    description: str = Field(
        default="",
        max_length=140,
        description="Краткое пояснение в одну строку о смысле или последствиях выбора.",
    )


class _ChoiceQuestionInput(BaseModel):
    id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Уникальный идентификатор вопроса (например: 'q_1').",
    )
    question: str = Field(
        ...,
        min_length=1,
        max_length=250,
        description="Чёткий текст вопроса для пользователя.",
    )
    options: list[_ChoiceOptionInput] = Field(
        ...,
        min_length=2,
        max_length=6,
        description="Список вариантов выбора (строго от 2 до 6 опций).",
    )
    multiple: bool = Field(
        default=False,
        description="True, если можно выбрать несколько вариантов одновременно; False — только один.",
    )
    required: bool = Field(
        default=True,
        description="Обязателен ли ответ на этот вопрос.",
    )


class _PresentChoiceCardArgs(BaseModel):
    title: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Краткий заголовок карточки выбора.",
    )
    questions: list[_ChoiceQuestionInput] = Field(
        ...,
        min_length=1,
        max_length=5,
        description="Список вопросов (от 1 до 5; если вопросов несколько, UI покажет их пошагово по одному).",
    )
    fallback_text: str = Field(
        ...,
        min_length=1,
        max_length=1500,
        description="Чистый текстовый эквивалент вопроса и вариантов для сред без поддержки интерактивных карточек.",
    )


class _SuggestQuickRepliesArgs(BaseModel):
    chips: list[str] = Field(
        ...,
        min_length=2,
        max_length=5,
        description="От 2 до 5 коротких вариантов следующих действий/вопросов (до 35 символов каждый).",
    )


def build_generative_ui_tools() -> list[BaseTool]:
    """Создаёт инструменты Generative UI для агента deepagents (Choice Cards и Quick Replies)."""

    @tool("present_choice_card", args_schema=_PresentChoiceCardArgs)
    def present_choice_card(
        title: str,
        questions: list[_ChoiceQuestionInput],
        fallback_text: str,
    ) -> dict[str, Any]:
        """Отрисовывает интерактивную карточку выбора (Choice Card) вместо текстового списка '1. ... 2. ...'.

        Вызывай этот инструмент, когда пользователю нужно выбрать один или несколько вариантов
        из фиксированного набора (2–6 опций): например, выбор варианта ответа на письмо,
        уточнение документа/периода в СЭД, выбор шаблона оформления или фильтрация норм.
        После вызова этого инструмента НЕ дублируй варианты списком в тексте — просто кратко
        поясни контекст (1 предложение) и дождись клика пользователя.
        """
        return {
            "card_id": str(uuid7()),
            "title": title.strip(),
            "questions": [q.model_dump() for q in questions],
            "fallback_text": fallback_text.strip(),
            "submission": None,
        }

    @tool("suggest_quick_replies", args_schema=_SuggestQuickRepliesArgs)
    def suggest_quick_replies(chips: list[str]) -> dict[str, Any]:
        """Добавляет 2–5 коротких чипов быстрого продолжения диалога под твоим ответом."""
        cleaned = [c.strip()[:45] for c in chips if c.strip()][:5]
        return {"chips": cleaned}

    return [present_choice_card, suggest_quick_replies]
