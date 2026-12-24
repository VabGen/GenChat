# src/genchat/application/interfaces/agent.py

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol
from uuid import UUID

from genchat.domain import Attachment, ChatMessage

AgentEventType = Literal[
    "status",
    "thinking",
    "token",
    "tool_call",
    "tool_result",
    "done",
    "error",
]


@dataclass(frozen=True, slots=True)
class AgentStreamEvent:
    """Унифицированное событие потоковой генерации от AI-агента."""

    type: AgentEventType
    content: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class ChatAgent(Protocol):
    """Контракт AI-агента для обработки сообщений и работы с прикреплёнными файлами."""

    def stream_response(
        self,
        *,
        session_id: UUID,
        messages: list[ChatMessage],
        attachments: list[Attachment],
    ) -> AsyncIterator[AgentStreamEvent]:
        """Запускает агента и возвращает асинхронный поток событий генерации."""
        ...
