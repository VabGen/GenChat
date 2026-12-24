# src/genchat/infrastructure/ai/tools.py

import re
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Literal

from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

from genchat.application.interfaces import AttachmentRepository, FileStorage
from genchat.application.knowledge import (
    CorporateKnowledgeSearchUseCase,
    CorporateSearchQuery,
    HybridKnowledgeSearchUseCase,
    HybridSearchQuery,
)
from genchat.domain import (
    AccessContext,
    Attachment,
    DocumentStyleProfile,
    HybridKnowledgeContext,
    KnowledgeDomainType,
)
from genchat.infrastructure.storage.docx_builder import DocxDocumentBuilder

SearchUseCaseFactory = Callable[
    [], AbstractAsyncContextManager[HybridKnowledgeSearchUseCase]
]

CorporateSearchUseCaseFactory = Callable[
    [], AbstractAsyncContextManager[CorporateKnowledgeSearchUseCase]
]

AttachmentRepoFactory = Callable[[], AbstractAsyncContextManager[AttachmentRepository]]


class _HybridSearchToolInput(BaseModel):
    query: str = Field(
        description="Поисковый или аналитический запрос по прикреплённым к диалогу файлам."
    )
    mode: Literal["auto", "rag", "graph", "kag", "hybrid"] = Field(
        default="auto",
        description=(
            "Режим поиска: 'auto' (автоматический выбор), "
            "'rag' (текст и факты), 'graph' (связи между сущностями), "
            "'kag' (логические правила и условия), 'hybrid' (все источники сразу)."
        ),
    )


class _ReadFullDocumentInput(BaseModel):
    filename_query: str = Field(
        default="",
        description=(
            "Имя прикреплённого файла (или его часть). "
            "Оставь пустым, чтобы получить текст всех прикреплённых к диалогу документов."
        ),
    )


class _CorporateSearchToolInput(BaseModel):
    query: str = Field(
        description="Запрос по корпоративной Базе Знаний (нормативные акты, инструкции, приказы, справочники)."
    )
    domain: Literal["all", "tnpa", "style_exemplar", "reference"] = Field(
        default="all",
        description=(
            "Контур Базы Знаний: 'tnpa' (нормативные акты, регламенты, инструкции), "
            "'style_exemplar' (шаблоны и образцы исходящих писем), 'reference' (справочники), "
            "'all' (все доступные контуры)."
        ),
    )


class _CorrespondenceReplyInput(BaseModel):
    incoming_summary: str = Field(
        description=(
            "Суть входящего письма/обращения, реквизиты отправителя и ключевые вопросы, "
            "на которые требуется подготовить официальный ответ."
        )
    )


class _CreateWordDocInput(BaseModel):
    document_text: str = Field(
        description="Полный чистовой текст письма или документа в формате Markdown для сборки файла Word."
    )
    filename: str = Field(
        default="Исходящее_письмо.docx",
        description="Имя создаваемого файла .docx (например: 'Ответ_на_письмо_15.docx').",
    )


def _clean_document_text(raw_text: str) -> str:
    """Убирает служебные разделители страниц OCR и лишние пустые строки без потери текста."""
    cleaned = re.sub(r"---\s*Страница\s+\d+\s*---\n?", "", raw_text)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def _format_style_profiles(profiles: list[DocumentStyleProfile]) -> str:
    if not profiles:
        return ""
    lines: list[str] = [
        "### Стандарты оформления и стиля организации (для ответа и формирования Word .docx)"
    ]
    for idx, p in enumerate(profiles, start=1):
        margins = f"верх={p.margins_mm[0]}мм, право={p.margins_mm[1]}мм, низ={p.margins_mm[2]}мм, лево={p.margins_mm[3]}мм"
        lines.append(
            f"- **Профиль #{idx}:** Тон: *{p.tone}* | "
            f"Шрифт Word: `{p.font_family}`, {p.font_size_pt} pt, интервал {p.line_spacing}, поля ({margins})"
        )
        if p.header_template:
            lines.append(f"  - Шаблон шапки/реквизитов: `{p.header_template}`")
        if p.salutation_pattern:
            lines.append(f"  - Обращение: `{p.salutation_pattern}`")
        if p.signoff_pattern:
            lines.append(f"  - Подпись: `{p.signoff_pattern}`")
        if p.formatting_rules:
            rules_joined = "; ".join(p.formatting_rules)
            lines.append(f"  - Правила оформления: {rules_joined}")
    return "\n".join(lines)


def build_knowledge_tools(
    *,
    search_use_case_factory: SearchUseCaseFactory,
    attachments: list[Attachment],
    corporate_search_factory: CorporateSearchUseCaseFactory | None = None,
    access_context: AccessContext | None = None,
    docx_builder: DocxDocumentBuilder | None = None,
    attachment_repo_factory: AttachmentRepoFactory | None = None,
    file_storage: FileStorage | None = None,
) -> list[BaseTool]:
    """Создаёт полный набор инструментов: по вложениям диалога, корпоративной БЗ и сборке Word (.docx)."""
    tools: list[BaseTool] = []
    attachment_ids = [item.id for item in attachments]
    effective_access = access_context or AccessContext(user_id="local-user")

    if attachment_ids:

        @tool("search_knowledge_base", args_schema=_HybridSearchToolInput)
        async def search_knowledge_base(
            query: str,
            mode: Literal["auto", "rag", "graph", "kag", "hybrid"] = "auto",
        ) -> str:
            """Ищет факты, связи и логические правила в прикреплённых к диалогу файлах."""
            forced = None if mode == "auto" else mode
            async with search_use_case_factory() as search_use_case:
                context = await search_use_case.execute(
                    HybridSearchQuery(
                        query=query,
                        attachment_ids=attachment_ids,
                        forced_strategy=forced,
                    )
                )
            formatted = _format_knowledge_context(context)
            if "не найдено" in formatted:
                return (
                    f"{formatted}\n"
                    "Подсказка: документ может ещё индексироваться в фоне. "
                    "Используй инструмент `read_full_document`, чтобы прочитать его текст напрямую."
                )
            return formatted

        @tool("read_full_document", args_schema=_ReadFullDocumentInput)
        async def read_full_document(filename_query: str = "") -> str:
            """Читает полный распознанный текст прикреплённого файла (для сравнения или анализа письма)."""
            needle = filename_query.strip().lower()
            matched = [
                att
                for att in attachments
                if not needle or needle in att.filename.lower()
            ]
            if not matched:
                available = ", ".join(att.filename for att in attachments)
                return (
                    f"Файл '{filename_query}' не найден. Доступные файлы: {available}"
                )

            parts: list[str] = []
            for att in matched:
                text = (att.extracted_text or "").strip()
                if text:
                    cleaned = _clean_document_text(text)
                    parts.append(f"=== ДОКУМЕНТ: {att.filename} ===\n{cleaned}")
                else:
                    parts.append(
                        f"=== ДОКУМЕНТ: {att.filename} ===\n(Текст отсутствует)"
                    )
            return "\n\n".join(parts)

        tools.extend([search_knowledge_base, read_full_document])

    if corporate_search_factory is not None:

        @tool("search_corporate_knowledge", args_schema=_CorporateSearchToolInput)
        async def search_corporate_knowledge(
            query: str,
            domain: Literal["all", "tnpa", "style_exemplar", "reference"] = "all",
        ) -> str:
            """Ищет действующие нормативные акты, регламенты, инструкции и справочники в корпоративной Базе Знаний."""
            domain_types: list[KnowledgeDomainType] | None = (
                None if domain == "all" else [domain]
            )
            async with corporate_search_factory() as corp_use_case:
                context = await corp_use_case.search(
                    CorporateSearchQuery(
                        query=query,
                        access=effective_access,
                        domain_types=domain_types,
                    )
                )
            formatted = _format_knowledge_context(context)
            if "не найдено" in formatted:
                return (
                    "В корпоративной Базе Знаний не найдено действующих норм или документов, "
                    "подтверждающих ответ на этот запрос. Не выдумывай нормы — честно сообщи пользователю "
                    "об отсутствии информации в актуальной Базе Знаний и предложи уточнить у ответственного специалиста."
                )
            return formatted

        @tool("prepare_correspondence_reply", args_schema=_CorrespondenceReplyInput)
        async def prepare_correspondence_reply(incoming_summary: str) -> str:
            """Подбирает нормативную базу и образцы писем из БЗ для составления ответа в стиле организации."""
            async with corporate_search_factory() as corp_use_case:
                bundle = await corp_use_case.prepare_correspondence_context(
                    incoming_summary=incoming_summary,
                    access=effective_access,
                )

            sections: list[str] = [
                "### 1. Применимые нормы, регламенты и инструкции (для сути ответа)",
                _format_knowledge_context(bundle.normative_context),
            ]

            if bundle.style_exemplars:
                exemplar_lines = [
                    f"- **[Образец: {c.source_citation}]** ({c.contextual_header})\n  {c.content}"
                    for c in bundle.style_exemplars
                ]
                sections.append(
                    "### 2. Образцы исходящих писем (воспроизведи их стиль, тон и структуру)\n"
                    + "\n".join(exemplar_lines)
                )
            else:
                sections.append(
                    "### 2. Образцы исходящих писем\n"
                    "Специфических образцов по данной теме не найдено — используй строгий официально-деловой стиль деловой переписки."
                )

            style_block = _format_style_profiles(bundle.style_profiles)
            if style_block:
                sections.append(style_block)

            return "\n\n".join(sections)

        tools.extend([search_corporate_knowledge, prepare_correspondence_reply])

    if (
        docx_builder is not None
        and file_storage is not None
        and attachment_repo_factory is not None
    ):

        @tool("create_word_document", args_schema=_CreateWordDocInput)
        async def create_word_document(
            document_text: str,
            filename: str = "Исходящее_письмо.docx",
        ) -> str:
            """Создаёт чистовой файл Word (.docx) по правилам оформления из Базы Знаний и возвращает ссылку для скачивания."""
            active_style: DocumentStyleProfile | None = None
            if corporate_search_factory is not None:
                async with corporate_search_factory() as corp_use_case:
                    bundle = await corp_use_case.prepare_correspondence_context(
                        incoming_summary=document_text[:1000],
                        access=effective_access,
                    )
                    if bundle.style_profiles:
                        active_style = bundle.style_profiles[0]

            build_result = await docx_builder.build_from_markdown(
                markdown_text=document_text,
                style_profile=active_style,
                suggested_filename=filename,
            )

            storage_path = await file_storage.save(
                user_id=effective_access.user_id,
                filename=build_result.filename,
                content=build_result.content,
            )

            attachment = Attachment(
                user_id=effective_access.user_id,
                filename=build_result.filename,
                content_type=build_result.content_type,
                size_bytes=len(build_result.content),
                storage_path=storage_path,
                status="ready",
                extracted_text=document_text,
            )

            async with attachment_repo_factory() as att_repo:
                await att_repo.save(attachment)

            return (
                f"Файл Word успешно сформирован по стандартам оформления организации: "
                f"[Скачать {attachment.filename}](/api/v1/attachments/{attachment.id}/download)"
            )

        tools.append(create_word_document)

    return tools


def _format_knowledge_context(ctx: HybridKnowledgeContext) -> str:
    sections: list[str] = [f"### Использованная стратегия: `{ctx.strategy}`"]

    if ctx.evaluation is not None:
        sections.append(
            f"**Оценка обоснованности (Grounding):** "
            f"релевантность={ctx.evaluation.relevance_score:.2f}, "
            f"полнота={ctx.evaluation.coverage_score:.2f}"
            + (f" ({ctx.evaluation.critique})" if ctx.evaluation.critique else "")
        )

    if ctx.chunks:
        chunk_lines: list[str] = []
        for c in ctx.chunks:
            source_tag = (
                f" | Источник: **{c.source_citation}**" if c.source_citation else ""
            )
            chunk_lines.append(
                f"- **[Фрагмент #{c.chunk_index}{source_tag}]** ({c.contextual_header})\n  {c.content}"
            )
        sections.append(
            "### 1. Текстовые факты и нормы (Hybrid RAG)\n" + "\n".join(chunk_lines)
        )

    if ctx.relations:
        rel_lines = [
            f"- `{r.source_entity}` —[**{r.relation_type}**]→ `{r.target_entity}`"
            + (f" _(подтверждение: {r.evidence})_" if r.evidence else "")
            for r in ctx.relations
        ]
        sections.append("### 2. Граф связей (GraphRAG)\n" + "\n".join(rel_lines))

    if ctx.logical_rules:
        rule_lines: list[str] = []
        for rule in ctx.logical_rules:
            cite = f" *[{rule.source_citation}]*" if rule.source_citation else ""
            exc = f" (**ИСКЛЮЧЕНИЕ:** {rule.exceptions})" if rule.exceptions else ""
            rule_lines.append(
                f"- **ЕСЛИ:** {rule.premise} → **ТО:** {rule.conclusion}{exc}{cite}"
            )
        sections.append("### 3. Логические правила (KAG)\n" + "\n".join(rule_lines))

    style_block = _format_style_profiles(ctx.style_profiles)
    if style_block:
        sections.append(style_block)

    if len(sections) <= 2:
        return "По данному запросу релевантных фрагментов, связей и правил не найдено."

    return "\n\n".join(sections)
