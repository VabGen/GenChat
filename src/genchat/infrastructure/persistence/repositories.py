# src/genchat/infrastructure/persistence/repositories.py

from typing import Any, cast
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from genchat.domain import (
    Attachment,
    AttachmentStatus,
    ChatMessage,
    ChatSession,
    Role,
)
from genchat.infrastructure.persistence.models import (
    AttachmentModel,
    ChatMessageModel,
    ChatSessionModel,
)


class SqlAlchemyChatSessionRepository:
    """Реализация ChatSessionRepository на базе SQLAlchemy 2.0 async."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, session_id: UUID) -> ChatSession | None:
        stmt = select(ChatSessionModel).where(ChatSessionModel.id == session_id)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        if model is None:
            return None
        return self._to_domain(model)

    async def list_by_user(
        self,
        user_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ChatSession]:
        stmt = (
            select(ChatSessionModel)
            .where(ChatSessionModel.user_id == user_id)
            .order_by(ChatSessionModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return [self._to_domain(row) for row in result.scalars().all()]

    async def save(self, session: ChatSession) -> None:
        stmt = select(ChatSessionModel).where(ChatSessionModel.id == session.id)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()

        serialized_attachments = [str(att_id) for att_id in session.attachment_ids]

        if model is None:
            model = ChatSessionModel(
                id=session.id,
                user_id=session.user_id,
                title=session.title,
                attachment_ids=serialized_attachments,
                created_at=session.created_at,
                messages=[
                    self._message_to_model(msg, session.id) for msg in session.messages
                ],
            )
            self._session.add(model)
        else:
            model.title = session.title
            model.attachment_ids = serialized_attachments
            existing_ids = {msg.id for msg in model.messages}
            for msg in session.messages:
                if msg.id not in existing_ids:
                    model.messages.append(self._message_to_model(msg, session.id))

        await self._session.commit()

    async def delete(self, session_id: UUID) -> None:
        stmt = delete(ChatSessionModel).where(ChatSessionModel.id == session_id)
        await self._session.execute(stmt)
        await self._session.commit()

    async def save_message_metadata(
        self,
        session_id: UUID,
        message_id: UUID,
        metadata: dict[str, Any],
    ) -> None:
        """Обновляет JSONB-метаданные сообщения (фиксация Receipt State карточки выбора)."""
        stmt = select(ChatMessageModel).where(
            ChatMessageModel.id == message_id,
            ChatMessageModel.session_id == session_id,
        )
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        if model is not None:
            model.metadata_ = dict(metadata)
            await self._session.commit()

    @staticmethod
    def _to_domain(model: ChatSessionModel) -> ChatSession:
        messages = [
            ChatMessage(
                id=msg.id,
                role=cast(Role, msg.role),
                content=msg.content,
                attachment_ids=tuple(UUID(att_id) for att_id in msg.attachment_ids),
                created_at=msg.created_at,
                tokens_used=msg.tokens_used,
                metadata=dict(msg.metadata_ or {}),
            )
            for msg in model.messages
        ]
        return ChatSession(
            id=model.id,
            user_id=model.user_id,
            title=model.title,
            messages=messages,
            attachment_ids=[UUID(att_id) for att_id in model.attachment_ids],
            created_at=model.created_at,
        )

    @staticmethod
    def _message_to_model(
        message: ChatMessage,
        session_id: UUID,
    ) -> ChatMessageModel:
        return ChatMessageModel(
            id=message.id,
            session_id=session_id,
            role=message.role,
            content=message.content,
            attachment_ids=[str(att_id) for att_id in message.attachment_ids],
            tokens_used=message.tokens_used,
            created_at=message.created_at,
            metadata_=dict(message.metadata or {}),
        )


class SqlAlchemyAttachmentRepository:
    """Реализация AttachmentRepository на базе SQLAlchemy 2.0 async."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, attachment_id: UUID) -> Attachment | None:
        stmt = select(AttachmentModel).where(AttachmentModel.id == attachment_id)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        if model is None:
            return None
        return self._to_domain(model)

    async def get_many_by_ids(self, attachment_ids: list[UUID]) -> list[Attachment]:
        if not attachment_ids:
            return []
        stmt = select(AttachmentModel).where(AttachmentModel.id.in_(attachment_ids))
        result = await self._session.execute(stmt)
        return [self._to_domain(row) for row in result.scalars().all()]

    async def save(self, attachment: Attachment) -> None:
        model = AttachmentModel(
            id=attachment.id,
            user_id=attachment.user_id,
            filename=attachment.filename,
            content_type=attachment.content_type,
            size_bytes=attachment.size_bytes,
            storage_path=attachment.storage_path,
            status=attachment.status,
            extracted_text=attachment.extracted_text,
            error_message=attachment.error_message,
            created_at=attachment.created_at,
        )
        await self._session.merge(model)
        await self._session.commit()

    async def delete(self, attachment_id: UUID) -> None:
        stmt = delete(AttachmentModel).where(AttachmentModel.id == attachment_id)
        await self._session.execute(stmt)
        await self._session.commit()

    @staticmethod
    def _to_domain(model: AttachmentModel) -> Attachment:
        return Attachment(
            id=model.id,
            user_id=model.user_id,
            filename=model.filename,
            content_type=model.content_type,
            size_bytes=model.size_bytes,
            storage_path=model.storage_path,
            status=cast(AttachmentStatus, model.status),
            extracted_text=model.extracted_text,
            error_message=model.error_message,
            created_at=model.created_at,
        )
