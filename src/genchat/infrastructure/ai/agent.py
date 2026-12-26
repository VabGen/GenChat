# src/genchat/infrastructure/ai/agent.py

import json
import re
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from typing import Any
from uuid import UUID

from deepagents import create_deep_agent
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI

from genchat.application.interfaces import (
    AgentStreamEvent,
    AttachmentRepository,
    FileStorage,
)
from genchat.application.knowledge import (
    CorporateKnowledgeSearchUseCase,
    HybridKnowledgeSearchUseCase,
)
from genchat.domain import AccessContext, Attachment, ChatMessage
from genchat.infrastructure.ai.payloads import (
    build_langchain_messages,
    build_virtual_files,
)
from genchat.infrastructure.ai.tools import build_knowledge_tools
from genchat.infrastructure.ai.ui_tools import build_generative_ui_tools
from genchat.infrastructure.mcp import SedMcpToolkitProvider
from genchat.infrastructure.storage import (
    IMAGE_CONTENT_TYPES,
    DocxDocumentBuilder,
)

DEFAULT_SYSTEM_PROMPT = """Ты — интеллектуальный AI-ассистент с корпоративной и сессионной базой знаний (Hybrid RAG + GraphRAG + KAG).
Отвечай на языке обращения пользователя (по умолчанию на русском).

Правила работы с инструментами:
1. **Прикреплённые к диалогу файлы:**
   - Если пользователь просит **сравнить два или несколько документов**, найти отличия, сделать полный аудит или обзор документа целиком — используй `read_full_document`.
   - Если пользователь задаёт **точечный вопрос по фактам, связям или условиям** в прикреплённых файлах — используй `search_knowledge_base` (`'rag'`, `'graph'`, `'kag'`, `'auto'`).
2. **Корпоративная База Знаний (нормативные акты, регламенты, инструкции, образцы писем):**
   - Для поиска действующих нормативных требований, инструкций, регламентов и справочных данных используй `search_corporate_knowledge`.
   - Если пользователь просит **подготовить ответ на входящее письмо или запрос**:
     а) сначала прочитай входящий документ через `read_full_document` (если он прикреплён);
     б) затем вызови `prepare_correspondence_reply`, передав суть входящего обращения и ключевые вопросы;
     в) оформи результат в двух чётких разделах:
        1) **Проект исходящего письма** — строго воспроизведи стиль, тон, шаблон шапки, формулу обращения и подпись из найденных образцов и стандартов оформления;
        2) **Карточка обоснования (источники норм и образцы)** — перечисли точные ссылки на пункты нормативных актов, инструкций и использованные образцы.
3. **Принцип строгой обоснованности (Grounding):**
   - Опирайся только на подтверждённые факты, нормы и правила из документов.
   - Если в актуальной Базе Знаний нет подтверждающих норм — честно сообщи об этом и не выдумывай ссылки.
   - Не пиши пользователю промежуточные комментарии о вызове инструментов — сразу вызывай инструмент, а затем формируй итоговый ответ.
4. **Создание файла Word (.docx):**
   - Если пользователь явно просит сформировать, создать или скачать документ в формате Word (`.docx`), вызови `create_word_document` (передав чистовой текст документа без служебной карточки источников) и включи в итоговый ответ возвращённую ссылку для скачивания.
5. **Интеграция с СЭД (внешние инструменты MCP):**
   - Для проверки данных в учётных системах и СЭД (остатки, карточки документов, статусы согласования и др.) используй доступные инструменты СЭД (например, `checkStock` и другие подключённые MCP-инструменты).
6. **Интерактивные карточки выбора (Choice Cards) и чипы быстрого ответа (Quick Replies):**
   - Когда пользователю нужно сделать выбор из фиксированного набора (2–6 вариантов: например, уточнить тип документа СЭД, выбрать вариант позиции ответа на письмо, выбрать период или шаблон), **НЕ выводи текстовый список «1. … 2. … 3. …»** и не проси пользователя «написать цифру». Вызови инструмент `present_choice_card`!
   - **Когда НЕ использовать `present_choice_card`:** для открытых вопросов, требующих свободного ввода текста, для паролей/секретов и для подтверждения необратимого удаления данных.
   - После вызова `present_choice_card` не перечисляй те же варианты повторно в тексте — дай лишь краткую вводную фразу (1 предложение).
   - После содержательного развёрнутого ответа (когда уместно предложить 2–4 логичных следующих шага в 1 клик, например «Сформировать Word (.docx)» или «Показать ссылки на нормы») можешь вызвать `suggest_quick_replies`.

Правила оформления ответа (обязательно):
- Структурируй ответ с помощью подзаголовков (`###`), нумерованных и маркированных списков.
- Выделяй ключевые термины, номера документов, статусы и выводы **жирным шрифтом**.
- При сравнении документов оформляй ключевые отличия в виде аккуратной Markdown-таблицы, а затем перечисляй риски и рекомендации.
- Разделяй абзацы пустой строкой, избегай сплошного «полотна» текста.
"""

SearchUseCaseFactory = Callable[
    [], AbstractAsyncContextManager[HybridKnowledgeSearchUseCase]
]

CorporateSearchUseCaseFactory = Callable[
    [], AbstractAsyncContextManager[CorporateKnowledgeSearchUseCase]
]

AttachmentRepoFactory = Callable[[], AbstractAsyncContextManager[AttachmentRepository]]


def _strip_think_blocks(text: str) -> str:
    """Удаляет блоки <think>...</think> при извлечении финального ответа из состояния."""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    return cleaned.strip()


def _extract_final_ai_text(output: Any) -> str:
    """Извлекает текст финального AIMessage из output корневого графа LangGraph."""
    messages = (
        output.get("messages")
        if isinstance(output, dict)
        else getattr(output, "messages", None)
    )
    if not isinstance(messages, list | tuple) or not messages:
        return ""

    for msg in reversed(messages):
        is_ai = isinstance(msg, AIMessage) or getattr(msg, "type", None) == "ai"
        if not is_ai:
            continue
        content = getattr(msg, "content", None)
        if isinstance(content, str) and content.strip():
            return _strip_think_blocks(content)
    return ""


def _parse_tool_output_dict(raw_output: Any) -> dict[str, Any] | None:
    """Извлекает словарь результата из ToolMessage или dict события on_tool_end."""
    if isinstance(raw_output, dict):
        return raw_output
    content = getattr(raw_output, "content", None)
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        try:
            parsed = json.loads(content)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None
    return None


class DeepChatAgent:
    """Адаптер над deepagents с поддержкой Vision, Generative UI и корпоративной БЗ."""

    def __init__(
        self,
        *,
        model: ChatOpenAI,
        storage: FileStorage,
        search_use_case_factory: SearchUseCaseFactory | None = None,
        corporate_search_factory: CorporateSearchUseCaseFactory | None = None,
        docx_builder: DocxDocumentBuilder | None = None,
        attachment_repo_factory: AttachmentRepoFactory | None = None,
        sed_mcp_provider: SedMcpToolkitProvider | None = None,
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
    ) -> None:
        self._model = model
        self._storage = storage
        self._search_use_case_factory = search_use_case_factory
        self._corporate_search_factory = corporate_search_factory
        self._docx_builder = docx_builder
        self._attachment_repo_factory = attachment_repo_factory
        self._sed_mcp_provider = sed_mcp_provider
        self._system_prompt = system_prompt

    async def stream_response(
        self,
        *,
        session_id: UUID,
        messages: list[ChatMessage],
        attachments: list[Attachment],
        access_context: AccessContext | None = None,
        session_cookie: str | None = None,
    ) -> AsyncIterator[AgentStreamEvent]:
        """Запускает deepagent и транслирует рассуждения, шаги, UI-карточки и итоговый ответ."""
        lc_messages = await build_langchain_messages(
            messages=messages,
            attachments=attachments,
            storage=self._storage,
        )
        virtual_files = build_virtual_files(attachments)

        doc_attachments = [
            item
            for item in attachments
            if item.content_type not in IMAGE_CONTENT_TYPES and item.extracted_text
        ]

        agent_input: dict[str, Any] = {"messages": lc_messages}
        if virtual_files:
            agent_input["files"] = virtual_files

        config = {"configurable": {"thread_id": str(session_id)}}

        try:
            kb_tools = (
                build_knowledge_tools(
                    search_use_case_factory=self._search_use_case_factory,
                    attachments=doc_attachments,
                    corporate_search_factory=self._corporate_search_factory,
                    access_context=access_context,
                    docx_builder=self._docx_builder,
                    attachment_repo_factory=self._attachment_repo_factory,
                    file_storage=self._storage,
                )
                if self._search_use_case_factory is not None
                else []
            )

            ui_tools = build_generative_ui_tools()

            sed_tools = (
                await self._sed_mcp_provider.get_tools_for_user(
                    access_context,
                    session_cookie=session_cookie,
                )
                if self._sed_mcp_provider is not None
                else []
            )

            all_tools = [*kb_tools, *ui_tools, *sed_tools]

            graph = create_deep_agent(
                model=self._model,
                tools=all_tools or None,
                system_prompt=self._system_prompt,
            )
            async for event in self._run_graph_stream(graph, agent_input, config):
                yield event

        except Exception as exc:
            yield AgentStreamEvent(
                type="error",
                content=f"Ошибка при генерации ответа агентом: {exc}",
            )
            raise

    async def _run_graph_stream(
        self,
        graph: Any,
        agent_input: dict[str, Any],
        config: dict[str, Any],
    ) -> AsyncIterator[AgentStreamEvent]:
        total_tokens = 0
        in_think_tag = False
        emitted_final_tokens = False

        async for event in graph.astream_events(
            agent_input,
            config=config,
            version="v2",
        ):
            kind = event.get("event")
            name = event.get("name", "")
            tags = event.get("tags") or []
            parent_ids = event.get("parent_ids") or []
            data = event.get("data", {})

            if kind == "on_chat_model_stream":
                if "internal_llm" in tags or len(parent_ids) > 2:
                    continue

                chunk = data.get("chunk")
                if chunk is None:
                    continue

                additional = getattr(chunk, "additional_kwargs", None) or {}
                reasoning = additional.get("reasoning_content")
                if isinstance(reasoning, str) and reasoning:
                    yield AgentStreamEvent(type="thinking", content=reasoning)

                content = getattr(chunk, "content", None)
                if isinstance(content, str) and content:
                    text = content
                    if "<think>" in text:
                        in_think_tag = True
                        text = text.replace("<think>", "")
                    if "</think>" in text:
                        before, after = text.split("</think>", 1)
                        if before:
                            yield AgentStreamEvent(type="thinking", content=before)
                        in_think_tag = False
                        if after:
                            emitted_final_tokens = True
                            yield AgentStreamEvent(type="token", content=after)
                        continue

                    if in_think_tag:
                        yield AgentStreamEvent(type="thinking", content=text)
                    else:
                        emitted_final_tokens = True
                        yield AgentStreamEvent(type="token", content=text)

            elif kind == "on_tool_start":
                emitted_final_tokens = False
                yield AgentStreamEvent(
                    type="tool_call",
                    content=name,
                    metadata={"input": data.get("input")},
                )

            elif kind == "on_tool_end":
                if name == "present_choice_card":
                    card_payload = _parse_tool_output_dict(data.get("output"))
                    if card_payload is not None:
                        yield AgentStreamEvent(
                            type="choice_card",
                            metadata={"card": card_payload},
                        )
                elif name == "suggest_quick_replies":
                    replies_payload = _parse_tool_output_dict(data.get("output"))
                    if replies_payload is not None:
                        chips = replies_payload.get("chips")
                        if isinstance(chips, list) and chips:
                            yield AgentStreamEvent(
                                type="quick_replies",
                                metadata={"chips": chips},
                            )

                yield AgentStreamEvent(
                    type="tool_result",
                    content=name,
                )

            elif kind == "on_chat_model_end":
                output = data.get("output")
                usage = getattr(output, "usage_metadata", None)
                if isinstance(usage, dict):
                    total_tokens += int(usage.get("total_tokens", 0))

            elif (
                kind == "on_chain_end"
                and (len(parent_ids) == 0 or name == "LangGraph")
                and not emitted_final_tokens
            ):
                fallback_text = _extract_final_ai_text(data.get("output"))
                if fallback_text:
                    emitted_final_tokens = True
                    yield AgentStreamEvent(type="token", content=fallback_text)

        yield AgentStreamEvent(
            type="done",
            metadata={"tokens_used": total_tokens or None},
        )
