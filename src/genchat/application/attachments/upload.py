# src/genchat/application/attachments/upload.py

from dataclasses import dataclass

from genchat.application.interfaces import (
    AttachmentRepository,
    FileStorage,
    KnowledgeIngestionService,
    TextExtractor,
)
from genchat.domain import (
    Attachment,
    AttachmentProcessingError,
    FileSizeLimitExceededError,
    UnsupportedFileTypeError,
)

DEFAULT_MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 МБ

DOCUMENT_CONTENT_TYPES: tuple[str, ...] = (
    "text/plain",
    "text/markdown",
    "text/csv",
    "application/json",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
)

IMAGE_CONTENT_TYPES: tuple[str, ...] = (
    "image/png",
    "image/jpeg",
    "image/webp",
)

ALLOWED_CONTENT_TYPES: tuple[str, ...] = (
    *DOCUMENT_CONTENT_TYPES,
    *IMAGE_CONTENT_TYPES,
)


@dataclass(frozen=True, slots=True)
class UploadAttachmentCommand:
    """Входные данные (DTO) для сценария загрузки файла."""

    user_id: str
    filename: str
    content_type: str
    content: bytes


class UploadAttachmentUseCase:
    """Сценарий загрузки файла/изображения, сохранения и контекстной индексации."""

    def __init__(
        self,
        *,
        storage: FileStorage,
        extractor: TextExtractor,
        repository: AttachmentRepository,
        ingestion_service: KnowledgeIngestionService | None = None,
        max_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
        allowed_types: tuple[str, ...] = ALLOWED_CONTENT_TYPES,
    ) -> None:
        self._storage = storage
        self._extractor = extractor
        self._repository = repository
        self._ingestion_service = ingestion_service
        self._max_size_bytes = max_size_bytes
        self._allowed_types = allowed_types

    async def execute(
        self,
        command: UploadAttachmentCommand,
        *,
        defer_ingestion: bool = False,
    ) -> Attachment:
        """Выполняет валидацию, сохранение, извлечение текста и (опционально) индексацию."""
        size_bytes = len(command.content)

        if size_bytes > self._max_size_bytes:
            raise FileSizeLimitExceededError(
                size_bytes=size_bytes,
                max_size_bytes=self._max_size_bytes,
            )

        if (
            command.content_type not in self._allowed_types
            or not self._extractor.supports(command.content_type, command.filename)
        ):
            raise UnsupportedFileTypeError(
                content_type=command.content_type,
                allowed_types=self._allowed_types,
            )

        storage_path = await self._storage.save(
            user_id=command.user_id,
            filename=command.filename,
            content=command.content,
        )

        attachment = Attachment(
            user_id=command.user_id,
            filename=command.filename,
            content_type=command.content_type,
            size_bytes=size_bytes,
            storage_path=storage_path,
        )

        try:
            extracted_text = await self._extractor.extract(
                content=command.content,
                content_type=command.content_type,
                filename=command.filename,
            )
            attachment.mark_ready(extracted_text=extracted_text or None)
            await self._repository.save(attachment)

            if (
                not defer_ingestion
                and self._ingestion_service is not None
                and attachment.extracted_text
            ):
                await self._ingestion_service.ingest(attachment)
        except Exception as exc:
            attachment.mark_failed(reason=str(exc))
            await self._repository.save(attachment)
            raise AttachmentProcessingError(
                f"Не удалось обработать файл '{command.filename}': {exc}"
            ) from exc

        return attachment
