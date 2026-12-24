# src/genchat/domain/attachments/entities.py

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid7

AttachmentStatus = Literal["pending", "ready", "failed"]


@dataclass(slots=True)
class Attachment:
    """Доменная сущность файла, загруженного пользователем в чат."""

    user_id: str
    filename: str
    content_type: str
    size_bytes: int
    storage_path: str
    id: UUID = field(default_factory=uuid7)
    status: AttachmentStatus = "pending"
    extracted_text: str | None = None
    error_message: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def mark_ready(self, extracted_text: str | None = None) -> None:
        """Переводит файл в статус готовности к работе с ИИ."""
        self.status = "ready"
        self.extracted_text = extracted_text
        self.error_message = None

    def mark_failed(self, reason: str) -> None:
        """Фиксирует ошибку при обработке или парсинге файла."""
        self.status = "failed"
        self.error_message = reason
