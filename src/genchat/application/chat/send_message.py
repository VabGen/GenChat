# src/genchat/application/chat/send_message.py

from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID

from genchat.application.interfaces import (
    AgentStreamEvent,
    AttachmentRepository,
    ChatAgent,
    ChatSessionRepository,
)
from genchat.domain import (
    AccessContext,
    ChatMessage,
    ChatSession,
    DomainValidationError,
    EntityNotFoundError,
)


@dataclass(frozen=True, slots=True)
class SendMessageCommand:
    """Входные данные (DTO) для отправки сообщения в чат."""

    user_id: str
    content: str
    session_id: UUID | None = None
    attachment_ids: tuple[UUID, ...] = ()
    access_context: AccessContext | None = None
    session_cookie: str | None = None


class SendMessageUseCase:
    """Сценарий отправки сообщения пользователя и потоковой генерации ответа ИИ."""

    def __init__(
        self,
        *,
        session_repository: ChatSessionRepository,
        attachment_repository: AttachmentRepository,
        agent: ChatAgent,
    ) -> None:
        self._session_repository = session_repository
        self._attachment_repository = attachment_repository
        self._agent = agent

    async def execute(
        self,
        command: SendMessageCommand,
    ) -> AsyncIterator[AgentStreamEvent]:
        """Создаёт или загружает сессию, запускает агента и стримит события ответа."""
        cleaned_content = command.content.strip()
        if not cleaned_content and not command.attachment_ids:
            raise DomainValidationError(
                "Сообщение не может быть пустым без прикреплённых файлов."
            )

        session = await self._get_or_create_session(command)

        user_message = ChatMessage(
            role="user",
            content=cleaned_content,
            attachment_ids=command.attachment_ids,
        )
        session.add_message(user_message)
        await self._session_repository.save(session)

        yield AgentStreamEvent(
            type="status",
            content="session_ready",
            metadata={"session_id": str(session.id), "title": session.title},
        )

        all_attachments = await self._attachment_repository.get_many_by_ids(
            session.attachment_ids
        )
        ready_attachments = [item for item in all_attachments if item.status == "ready"]

        assistant_chunks: list[str] = []
        tokens_used: int | None = None

        async for event in self._agent.stream_response(
            session_id=session.id,
            messages=session.messages,
            attachments=ready_attachments,
            access_context=command.access_context,
            session_cookie=command.session_cookie,
        ):
            if event.type == "token":
                assistant_chunks.append(event.content)
            elif event.type == "done":
                raw_tokens = event.metadata.get("tokens_used")
                if isinstance(raw_tokens, int):
                    tokens_used = raw_tokens

            yield event

        full_response = "".join(assistant_chunks).strip()
        if full_response:
            assistant_message = ChatMessage(
                role="assistant",
                content=full_response,
                tokens_used=tokens_used,
            )
            session.add_message(assistant_message)
            await self._session_repository.save(session)

    async def _get_or_create_session(
        self,
        command: SendMessageCommand,
    ) -> ChatSession:
        """Возвращает существующую сессию пользователя или создаёт новую."""
        if command.session_id is None:
            title = command.content.strip()[:60] or "Новый диалог"
            return ChatSession(user_id=command.user_id, title=title)

        session = await self._session_repository.get_by_id(command.session_id)
        if session is None or session.user_id != command.user_id:
            raise EntityNotFoundError("ChatSession", command.session_id)

        return session
