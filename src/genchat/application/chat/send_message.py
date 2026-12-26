# src/genchat/application/chat/send_message.py

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any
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
    """Входные данные (DTO) для отправки сообщения или структурированного выбора в чат."""

    user_id: str
    content: str
    session_id: UUID | None = None
    attachment_ids: tuple[UUID, ...] = ()
    access_context: AccessContext | None = None
    session_cookie: str | None = None
    choice_response: dict[str, Any] | None = None


class SendMessageUseCase:
    """Сценарий отправки сообщения пользователя, фиксации Choice Card и генерации ответа ИИ."""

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
        """Создаёт или загружает сессию, фиксирует выбор в карточке и стримит ответ агента."""
        cleaned_content = command.content.strip()
        if (
            not cleaned_content
            and not command.attachment_ids
            and command.choice_response is None
        ):
            raise DomainValidationError(
                "Сообщение не может быть пустым без прикреплённых файлов или выбора."
            )

        session = await self._get_or_create_session(command)

        user_metadata: dict[str, Any] = {}
        display_content = cleaned_content
        if command.choice_response is not None:
            await self._lock_choice_card_receipt(session, command.choice_response)
            user_metadata["choice_response"] = command.choice_response
            summary = str(command.choice_response.get("summary_text") or "").strip()
            display_content = summary or cleaned_content or "Выбор подтверждён"

        user_message = ChatMessage(
            role="user",
            content=display_content,
            attachment_ids=command.attachment_ids,
            metadata=user_metadata,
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

        # Для LLM подставляем структурированное событие выбора, если оно есть
        agent_messages = self._build_messages_for_agent(session.messages)

        assistant_chunks: list[str] = []
        assistant_metadata: dict[str, Any] = {}
        tokens_used: int | None = None

        async for event in self._agent.stream_response(
            session_id=session.id,
            messages=agent_messages,
            attachments=ready_attachments,
            access_context=command.access_context,
            session_cookie=command.session_cookie,
        ):
            if event.type == "token":
                assistant_chunks.append(event.content)
            elif event.type == "choice_card":
                card_data = event.metadata.get("card")
                if isinstance(card_data, dict):
                    assistant_metadata["choice_card"] = card_data
            elif event.type == "quick_replies":
                chips = event.metadata.get("chips")
                if isinstance(chips, list):
                    assistant_metadata["quick_replies"] = chips
            elif event.type == "done":
                raw_tokens = event.metadata.get("tokens_used")
                if isinstance(raw_tokens, int):
                    tokens_used = raw_tokens

            yield event

        full_response = "".join(assistant_chunks).strip()
        if not full_response and "choice_card" in assistant_metadata:
            card_obj = assistant_metadata["choice_card"]
            full_response = str(
                card_obj.get("fallback_text") or card_obj.get("title") or ""
            )

        if full_response or assistant_metadata:
            assistant_message = ChatMessage(
                role="assistant",
                content=full_response,
                tokens_used=tokens_used,
                metadata=assistant_metadata,
            )
            session.add_message(assistant_message)
            await self._session_repository.save(session)

    async def _lock_choice_card_receipt(
        self,
        session: ChatSession,
        choice_response: dict[str, Any],
    ) -> None:
        """Переводит карточку выбора в неизменяемый Receipt State в БД (защита от повторного клика)."""
        target_card_id = str(choice_response.get("card_id") or "").strip()
        if not target_card_id:
            raise DomainValidationError(
                "Отсутствует идентификатор карточки выбора (card_id)."
            )

        for idx, msg in enumerate(session.messages):
            if msg.role != "assistant":
                continue
            card = msg.metadata.get("choice_card")
            if not isinstance(card, dict) or str(card.get("card_id")) != target_card_id:
                continue

            if card.get("submission") is not None:
                raise DomainValidationError(
                    "Выбор по этой карточке уже зафиксирован и не может быть изменён."
                )

            updated_card = {**card, "submission": choice_response}
            updated_meta = {**msg.metadata, "choice_card": updated_card}

            # Обновляем сообщение в памяти текущей сессии и атомарно в PostgreSQL
            session.messages[idx] = ChatMessage(
                id=msg.id,
                role=msg.role,
                content=msg.content,
                attachment_ids=msg.attachment_ids,
                created_at=msg.created_at,
                tokens_used=msg.tokens_used,
                metadata=updated_meta,
            )
            await self._session_repository.save_message_metadata(
                session.id,
                msg.id,
                updated_meta,
            )
            return

    @staticmethod
    def _build_messages_for_agent(messages: list[ChatMessage]) -> list[ChatMessage]:
        """Обогащает сообщения пользователя структурированным событием выбора для LLM."""
        enriched: list[ChatMessage] = []
        for msg in messages:
            choice_resp = msg.metadata.get("choice_response")
            if msg.role == "user" and isinstance(choice_resp, dict):
                structured_payload = {
                    "event": "choice_selected",
                    "card_id": choice_resp.get("card_id"),
                    "answers": choice_resp.get("answers"),
                }
                llm_content = (
                    f"{msg.content}\n\n"
                    f"[Структурированный выбор пользователя]: "
                    f"{json.dumps(structured_payload, ensure_ascii=False)}"
                )
                enriched.append(
                    ChatMessage(
                        id=msg.id,
                        role=msg.role,
                        content=llm_content,
                        attachment_ids=msg.attachment_ids,
                        created_at=msg.created_at,
                        tokens_used=msg.tokens_used,
                        metadata=msg.metadata,
                    )
                )
            else:
                enriched.append(msg)
        return enriched

    async def _get_or_create_session(
        self,
        command: SendMessageCommand,
    ) -> ChatSession:
        """Возвращает существующую сессию пользователя или создаёт новую."""
        if command.session_id is None:
            raw_title = (
                command.choice_response.get("summary_text", "")
                if command.choice_response
                else command.content
            )
            title = str(raw_title).strip()[:60] or "Новый диалог"
            return ChatSession(user_id=command.user_id, title=title)

        session = await self._session_repository.get_by_id(command.session_id)
        if session is None or session.user_id != command.user_id:
            raise EntityNotFoundError("ChatSession", command.session_id)

        return session
