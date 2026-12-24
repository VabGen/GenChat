# src/genchat/infrastructure/storage/text_extractor.py

import asyncio
from collections.abc import Awaitable, Callable
from io import BytesIO
from pathlib import Path

from genchat.domain import AttachmentProcessingError

TEXT_CONTENT_TYPES = frozenset(
    {
        "text/plain",
        "text/markdown",
        "text/csv",
        "application/json",
    }
)
PDF_CONTENT_TYPE = "application/pdf"
DOCX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)
IMAGE_CONTENT_TYPES = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/webp",
    }
)

ALLOWED_EXTENSIONS = frozenset(
    {
        ".txt",
        ".md",
        ".csv",
        ".json",
        ".pdf",
        ".docx",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
    }
)

VisionOcrFn = Callable[[list[bytes]], Awaitable[str]]


class DocumentTextExtractor:
    """Извлекает текст из документов, а для сканированных PDF применяет Vision OCR."""

    def __init__(self, vision_ocr_fn: VisionOcrFn | None = None) -> None:
        self._vision_ocr_fn = vision_ocr_fn

    def supports(self, content_type: str, filename: str) -> bool:
        ext = Path(filename).suffix.lower()
        return ext in ALLOWED_EXTENSIONS and (
            content_type in TEXT_CONTENT_TYPES
            or content_type in IMAGE_CONTENT_TYPES
            or content_type in (PDF_CONTENT_TYPE, DOCX_CONTENT_TYPE)
        )

    async def extract(
        self,
        *,
        content: bytes,
        content_type: str,
        filename: str,
    ) -> str:
        if content_type in IMAGE_CONTENT_TYPES:
            return ""

        if content_type in TEXT_CONTENT_TYPES:
            return self._extract_plain_text(content)

        if content_type == PDF_CONTENT_TYPE:
            extracted = await asyncio.to_thread(self._extract_pdf, content)
            if extracted.strip():
                return extracted
            # Если текстовый слой пустой — это скан PDF, запускаем Vision OCR
            if self._vision_ocr_fn is not None:
                page_images = await asyncio.to_thread(
                    self._render_pdf_pages_to_png, content
                )
                if page_images:
                    return await self._vision_ocr_fn(page_images)
            return ""

        if content_type == DOCX_CONTENT_TYPE:
            return await asyncio.to_thread(self._extract_docx, content)

        raise AttachmentProcessingError(
            f"Неподдерживаемый тип файла для извлечения текста: {content_type}"
        )

    @staticmethod
    def _extract_plain_text(content: bytes) -> str:
        try:
            return content.decode("utf-8").strip()
        except UnicodeDecodeError:
            return content.decode("cp1251", errors="replace").strip()

    @staticmethod
    def _extract_pdf(content: bytes) -> str:
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise AttachmentProcessingError(
                "Для чтения PDF установите библиотеку 'pypdf' (uv add pypdf)."
            ) from exc

        reader = PdfReader(BytesIO(content))
        pages_text = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(text.strip() for text in pages_text if text.strip())

    @staticmethod
    def _render_pdf_pages_to_png(content: bytes, max_pages: int = 25) -> list[bytes]:
        try:
            import pypdfium2 as pdfium
        except ImportError as exc:
            raise AttachmentProcessingError(
                "Для OCR сканированных PDF установите 'pypdfium2' (uv add pypdfium2)."
            ) from exc

        pdf = pdfium.PdfDocument(content)
        images: list[bytes] = []
        try:
            page_count = min(len(pdf), max_pages)
            for idx in range(page_count):
                page = pdf[idx]
                bitmap = page.render(scale=1.5)
                pil_image = bitmap.to_pil().convert("RGB")
                buf = BytesIO()
                pil_image.save(buf, format="JPEG", quality=85, optimize=True)
                images.append(buf.getvalue())
                page.close()
        finally:
            pdf.close()
        return images

    @staticmethod
    def _extract_docx(content: bytes) -> str:
        try:
            import docx
        except ImportError as exc:
            raise AttachmentProcessingError(
                "Для чтения DOCX установите библиотеку 'python-docx' (uv add python-docx)."
            ) from exc

        document = docx.Document(BytesIO(content))
        paragraphs = [p.text.strip() for p in document.paragraphs if p.text.strip()]
        return "\n\n".join(paragraphs)
