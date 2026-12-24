# src/genchat/infrastructure/storage/docx_builder.py

import re
from dataclasses import dataclass
from io import BytesIO

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from genchat.domain import DocumentStyleProfile

DOCX_MIME_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)


class _DocxSectionBlock(BaseModel):
    kind: str = Field(
        default="paragraph",
        description="Тип блока: 'heading', 'paragraph', 'bullet_list', 'numbered_list', 'table'",
    )
    text: str = Field(default="", description="Текст абзаца или заголовка")
    items: list[str] = Field(
        default_factory=list,
        description="Элементы списка (для bullet_list / numbered_list)",
    )
    table_rows: list[list[str]] = Field(
        default_factory=list, description="Строки таблицы (первая строка — шапка)"
    )


class _StructuredDocxSchema(BaseModel):
    recipient_block: list[str] = Field(
        default_factory=list,
        description="Строки блока адресата в правом верхнем углу (кому, организация, ФИО). Пусто, если не письмо.",
    )
    doc_title: str = Field(
        default="",
        description="Заголовок документа или тема письма (например: 'О рассмотрении обращения')",
    )
    salutation: str = Field(
        default="",
        description="Формула обращения (например: 'Уважаемый Иван Иванович!')",
    )
    body_blocks: list[_DocxSectionBlock] = Field(
        default_factory=list,
        description="Основное содержание документа по блокам (без служебных комментариев ИИ и без карточки источников)",
    )
    signoff_position: str = Field(
        default="",
        description="Должность подписанта (например: 'Генеральный директор')",
    )
    signoff_name: str = Field(
        default="",
        description="Инициалы и фамилия подписанта (например: 'И.И. Иванов')",
    )


@dataclass(frozen=True, slots=True)
class DocxBuildResult:
    filename: str
    content: bytes
    content_type: str = DOCX_MIME_TYPE


class DocxDocumentBuilder:
    """Собирает чистовой файл Word (.docx) по профилю оформления из Базы Знаний."""

    def __init__(self, llm: ChatOpenAI) -> None:
        self._structured_llm = llm.with_structured_output(
            _StructuredDocxSchema
        ).with_config(
            tags=["internal_llm"],
            run_name="internal_docx_blueprint_builder",
        )

    async def build_from_markdown(
        self,
        *,
        markdown_text: str,
        style_profile: DocumentStyleProfile | None = None,
        suggested_filename: str = "Документ.docx",
    ) -> DocxBuildResult:
        """Преобразует ответ ассистента в структурированный .docx по правилам стиля БЗ."""
        profile = style_profile or DocumentStyleProfile()
        clean_source = self._strip_grounding_appendix(markdown_text)

        style_context = (
            f"Тональность: {profile.tone}. "
            f"Шаблон шапки: {profile.header_template or 'не задан'}. "
            f"Обращение: {profile.salutation_pattern or 'по контексту'}. "
            f"Подпись: {profile.signoff_pattern or 'по контексту'}."
        )

        prompt = (
            "Подготовь чистовую структуру официального документа Word (.docx) на основе текста ниже.\n"
            "Правила:\n"
            "1. Убери любые разговорные вступления ИИ ('Вот проект письма:', 'Ниже представлен анализ:') "
            "и служебные разделы вроде 'Карточка обоснования' или 'Источники ТНПА' — оставь только чистовой документ.\n"
            "2. Сохрани все формулировки, пункты, списки и таблицы основного документа дословно.\n"
            "3. Если это официальное письмо, выдели блок адресата (recipient_block), обращение (salutation), "
            "основные блоки текста (body_blocks) и блок подписи (signoff_position / signoff_name).\n"
            f"Ориентиры стиля организации: {style_context}\n\n"
            f"Исходный текст:\n---\n{clean_source[:24000]}\n---"
        )

        blueprint: _StructuredDocxSchema = await self._structured_llm.ainvoke(prompt)  # type: ignore[assignment]
        docx_bytes = self._render_docx(blueprint=blueprint, profile=profile)

        safe_name = self._normalize_filename(suggested_filename)
        return DocxBuildResult(filename=safe_name, content=docx_bytes)

    @staticmethod
    def _strip_grounding_appendix(text: str) -> str:
        """Отсекает служебную карточку обоснования источников перед экспортом в чистовой Word."""
        markers = [
            r"###\s*Карточка обоснования",
            r"###\s*Источники ТНПА",
            r"##\s*Карточка обоснования",
        ]
        result = text
        for pattern in markers:
            match = re.search(pattern, result, flags=re.IGNORECASE)
            if match:
                result = result[: match.start()].strip()
        return result.strip()

    @staticmethod
    def _normalize_filename(name: str) -> str:
        cleaned = re.sub(r'[<>:"/\\|?*]+', "_", name).strip()
        if not cleaned:
            cleaned = "Документ"
        if not cleaned.lower().endswith(".docx"):
            cleaned = f"{cleaned}.docx"
        return cleaned

    @staticmethod
    def _render_docx(
        *,
        blueprint: _StructuredDocxSchema,
        profile: DocumentStyleProfile,
    ) -> bytes:
        import docx
        from docx.enum.table import WD_TABLE_ALIGNMENT
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Mm, Pt, RGBColor

        doc = docx.Document()

        # 1. Настройка полей страницы в миллиметрах (по стандарту БЗ / СТБ 6.38-2016)
        top_mm, right_mm, bottom_mm, left_mm = profile.margins_mm
        for section in doc.sections:
            section.top_margin = Mm(top_mm)
            section.right_margin = Mm(right_mm)
            section.bottom_margin = Mm(bottom_mm)
            section.left_margin = Mm(left_mm)

        # 2. Базовый стиль Normal
        normal = doc.styles["Normal"]
        normal.font.name = profile.font_family
        normal.font.size = Pt(profile.font_size_pt)
        normal.font.color.rgb = RGBColor(0, 0, 0)
        normal.paragraph_format.line_spacing = profile.line_spacing
        normal.paragraph_format.space_after = Pt(4)

        def apply_font(run: docx.text.run.Run, bold: bool = False) -> None:
            run.font.name = profile.font_family
            run.font.size = Pt(profile.font_size_pt)
            run.font.color.rgb = RGBColor(0, 0, 0)
            run.bold = bold

        # 3. Блок адресата (правый верхний угол, без красной строки)
        if blueprint.recipient_block:
            for line in blueprint.recipient_block:
                if not line.strip():
                    continue
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                p.paragraph_format.space_after = Pt(1)
                p.paragraph_format.line_spacing = 1.05
                run = p.add_run(line.strip())
                apply_font(run)
            doc.add_paragraph()

        # 4. Заголовок документа / тема письма
        if blueprint.doc_title.strip():
            title_p = doc.add_paragraph()
            title_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            title_p.paragraph_format.space_after = Pt(8)
            run = title_p.add_run(blueprint.doc_title.strip())
            apply_font(run, bold=True)

        # 5. Обращение (по центру с абзацным отступом или по стандарту письма)
        if blueprint.salutation.strip():
            sal_p = doc.add_paragraph()
            sal_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            sal_p.paragraph_format.space_after = Pt(6)
            run = sal_p.add_run(blueprint.salutation.strip())
            apply_font(run)

        # 6. Основной текст (абзацы по ширине с красной строкой 12.5 мм, списки, таблицы)
        for block in blueprint.body_blocks:
            if block.kind == "heading" and block.text.strip():
                hp = doc.add_paragraph()
                hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
                hp.paragraph_format.space_before = Pt(8)
                hp.paragraph_format.space_after = Pt(4)
                run = hp.add_run(block.text.strip())
                apply_font(run, bold=True)

            elif block.kind in ("bullet_list", "numbered_list") and block.items:
                list_style = (
                    "List Bullet" if block.kind == "bullet_list" else "List Number"
                )
                for item in block.items:
                    if not item.strip():
                        continue
                    lp = doc.add_paragraph(style=list_style)
                    lp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                    lp.paragraph_format.line_spacing = profile.line_spacing
                    lp.paragraph_format.space_after = Pt(2)
                    run = lp.add_run(item.strip())
                    apply_font(run)

            elif block.kind == "table" and block.table_rows:
                rows_count = len(block.table_rows)
                cols_count = max(len(r) for r in block.table_rows)
                if cols_count > 0:
                    table = doc.add_table(rows=rows_count, cols=cols_count)
                    table.style = "Table Grid"
                    table.alignment = WD_TABLE_ALIGNMENT.CENTER
                    for r_idx, row_data in enumerate(block.table_rows):
                        for c_idx in range(cols_count):
                            cell_text = (
                                row_data[c_idx].strip() if c_idx < len(row_data) else ""
                            )
                            cell = table.cell(r_idx, c_idx)
                            cp = cell.paragraphs[0]
                            cp.paragraph_format.line_spacing = 1.05
                            cp.paragraph_format.space_after = Pt(1)
                            run = cp.add_run(cell_text)
                            apply_font(run, bold=(r_idx == 0))
                    doc.add_paragraph()

            elif block.text.strip():
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.first_line_indent = Mm(12.5)
                p.paragraph_format.line_spacing = profile.line_spacing
                p.paragraph_format.space_after = Pt(4)
                run = p.add_run(block.text.strip())
                apply_font(run)

        # 7. Блок подписи руководителя (аккуратная таблица без границ: должность слева, ФИО справа)
        if blueprint.signoff_position.strip() or blueprint.signoff_name.strip():
            doc.add_paragraph()
            sign_table = doc.add_table(rows=1, cols=2)
            sign_table.alignment = WD_TABLE_ALIGNMENT.CENTER
            left_cell = sign_table.cell(0, 0)
            right_cell = sign_table.cell(0, 1)

            lp = left_cell.paragraphs[0]
            lp.alignment = WD_ALIGN_PARAGRAPH.LEFT
            l_run = lp.add_run(blueprint.signoff_position.strip())
            apply_font(l_run)

            rp = right_cell.paragraphs[0]
            rp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            r_run = rp.add_run(blueprint.signoff_name.strip())
            apply_font(r_run)

        buffer = BytesIO()
        doc.save(buffer)
        return buffer.getvalue()
