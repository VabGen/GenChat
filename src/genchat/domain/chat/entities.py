# src/genchat/domain/chat/entities.py

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid7

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """Неизменяемая сущность отдельного сообщения в чате."""

    role: Role
    content: str
    id: UUID = field(default_factory=uuid7)
    attachment_ids: tuple[UUID, ...] = ()
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    tokens_used: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ChatSession:
    """Агрегат сессии диалога пользователя с ИИ и прикреплёнными файлами."""

    user_id: str
    title: str = "Новый диалог"
    id: UUID = field(default_factory=uuid7)
    messages: list[ChatMessage] = field(default_factory=list)
    attachment_ids: list[UUID] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def add_message(self, message: ChatMessage) -> None:
        """Добавляет новое сообщение и регистрирует его вложения в сессии."""
        self.messages.append(message)
        for attachment_id in message.attachment_ids:
            if attachment_id not in self.attachment_ids:
                self.attachment_ids.append(attachment_id)
