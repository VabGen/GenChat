# src/genchat/infrastructure/storage/style_extractor.py

import asyncio
from io import BytesIO

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from genchat.domain import DocumentStyleProfile

DOCX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)


class _ExtractedStyleSchema(BaseModel):
    tone: str = Field(
        default="официально-деловой",
        description="Стиль и тональность документа (например: официально-деловой, строгий нормативный, информационный).",
    )
    header_template: str = Field(
        default="",
        description="Шаблон оформления шапки / углового штампа / реквизитов адресата из документа.",
    )
    salutation_pattern: str = Field(
        default="",
        description="Типовая формула обращения в начале документа (например: 'Уважаемый Иван Иванович!').",
    )
    signoff_pattern: str = Field(
        default="",
        description="Типовая заключительная формула и блок подписи руководителя/исполнителя.",
    )
    formatting_rules: list[str] = Field(
        default_factory=list,
        description="Конкретные правила оформления текста, списков, ссылок на ТНПА, абзацных отступов и таблиц.",
    )


class DocxStyleExtractor:
    """Извлекает физические стили из .docx и речевой профиль из эталонов/инструкций."""

    def __init__(self, llm: ChatOpenAI) -> None:
        self._structured_llm = llm.with_structured_output(
            _ExtractedStyleSchema
        ).with_config(
            tags=["internal_llm"],
            run_name="internal_style_extractor",
        )

    async def extract_profile(
        self,
        *,
        content: bytes | None,
        content_type: str,
        extracted_text: str,
    ) -> DocumentStyleProfile:
        """Комбинирует XML-параметры .docx и LLM-анализ речевого/структурного стиля."""
        font_family = "Times New Roman"
        font_size_pt = 14.0
        line_spacing = 1.15
        margins_mm = (20, 15, 20, 30)

        if content and content_type == DOCX_CONTENT_TYPE:
            (
                font_family,
                font_size_pt,
                line_spacing,
                margins_mm,
            ) = await asyncio.to_thread(self._read_docx_physical_styles, content)

        sample_text = extracted_text[:6000].strip()
        if not sample_text:
            return DocumentStyleProfile(
                font_family=font_family,
                font_size_pt=font_size_pt,
                line_spacing=line_spacing,
                margins_mm=margins_mm,
            )

        prompt = (
            "Проанализируй образец документа или инструкцию по оформлению и извлеки профиль стиля "
            "для последующей генерации ответов и формирования файлов Word (.docx) в таком же стиле:\n"
            "1. Тональность (tone).\n"
            "2. Шаблон шапки и реквизитов (header_template).\n"
            "3. Формула обращения (salutation_pattern).\n"
            "4. Заключительная формула и подпись (signoff_pattern).\n"
            "5. Правила форматирования абзацев, списков, таблиц и ссылок (formatting_rules).\n\n"
            f"Текст документа:\n---\n{sample_text}\n---"
        )
        semantic: _ExtractedStyleSchema = await self._structured_llm.ainvoke(prompt)  # type: ignore[assignment]

        return DocumentStyleProfile(
            font_family=font_family,
            font_size_pt=font_size_pt,
            line_spacing=line_spacing,
            margins_mm=margins_mm,
            tone=semantic.tone.strip() or "официально-деловой",
            header_template=semantic.header_template.strip(),
            salutation_pattern=semantic.salutation_pattern.strip(),
            signoff_pattern=semantic.signoff_pattern.strip(),
            formatting_rules=tuple(
                r.strip() for r in semantic.formatting_rules if r.strip()
            ),
        )

    @staticmethod
    def _read_docx_physical_styles(
        content: bytes,
    ) -> tuple[str, float, float, tuple[int, int, int, int]]:
        """Считывает шрифт, кегль, интервал и поля страницы в мм из XML структуры .docx."""
        import docx

        doc = docx.Document(BytesIO(content))

        margins_mm = (20, 15, 20, 30)
        if doc.sections:
            sec = doc.sections[0]
            top = round(sec.top_margin.mm) if sec.top_margin else 20
            right = round(sec.right_margin.mm) if sec.right_margin else 15
            bottom = round(sec.bottom_margin.mm) if sec.bottom_margin else 20
            left = round(sec.left_margin.mm) if sec.left_margin else 30
            margins_mm = (top, right, bottom, left)

        font_family = "Times New Roman"
        font_size_pt = 14.0
        line_spacing = 1.15

        try:
            normal_style = doc.styles["Normal"]
        except KeyError:
            normal_style = None

        if normal_style is not None:
            style_font = getattr(normal_style, "font", None)
            if style_font and style_font.name:
                font_family = style_font.name
            if style_font and style_font.size:
                font_size_pt = round(float(style_font.size.pt), 1)
            pf = getattr(normal_style, "paragraph_format", None)
            if pf and isinstance(pf.line_spacing, int | float):
                line_spacing = round(float(pf.line_spacing), 2)

        # Уточняем по первому непустому абзацу, если стиль задан напрямую в runs
        for p in doc.paragraphs:
            if not p.text.strip():
                continue
            if p.paragraph_format and isinstance(
                p.paragraph_format.line_spacing, int | float
            ):
                line_spacing = round(float(p.paragraph_format.line_spacing), 2)
            for run in p.runs:
                if run.font.name:
                    font_family = run.font.name
                if run.font.size:
                    font_size_pt = round(float(run.font.size.pt), 1)
                if run.font.name or run.font.size:
                    break
            break

        return font_family, font_size_pt, line_spacing, margins_mm
