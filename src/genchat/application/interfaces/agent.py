# src/genchat/application/interfaces/agent.py

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol
from uuid import UUID

from genchat.domain import AccessContext, Attachment, ChatMessage

AgentEventType = Literal[
    "status",
    "thinking",
    "tool_call",
    "tool_result",
    "choice_card",
    "quick_replies",
    "token",
    "done",
    "error",
]


@dataclass(frozen=True, slots=True)
class AgentStreamEvent:
    """Событие потоковой генерации ответа от AI-агента."""

    type: AgentEventType
    content: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class ChatAgent(Protocol):
    """Контракт AI-агента (реализуется через deepagents в слое infrastructure)."""

    def stream_response(
        self,
        *,
        session_id: UUID,
        messages: list[ChatMessage],
        attachments: list[Attachment],
        access_context: AccessContext | None = None,
        session_cookie: str | None = None,
    ) -> AsyncIterator[AgentStreamEvent]:
        """Генерирует ответ потоком событий (рассуждения, вызовы инструментов, UI-карточки, токены)."""
        ...
