# src/genchat/application/interfaces/repositories.py

from typing import Any, Protocol
from uuid import UUID

from genchat.domain import Attachment, ChatSession


class ChatSessionRepository(Protocol):
    """Контракт хранилища для управления сессиями диалогов."""

    async def get_by_id(self, session_id: UUID) -> ChatSession | None:
        """Возвращает сессию по ID или None, если она не найдена."""
        ...

    async def list_by_user(
        self,
        user_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ChatSession]:
        """Возвращает список сессий пользователя с пагинацией."""
        ...

    async def save(self, session: ChatSession) -> None:
        """Сохраняет новую или обновляет существующую сессию с её сообщениями."""
        ...

    async def delete(self, session_id: UUID) -> None:
        """Удаляет сессию по идентификатору."""
        ...

    async def save_message_metadata(
        self,
        session_id: UUID,
        message_id: UUID,
        metadata: dict[str, Any],
    ) -> None: ...


class AttachmentRepository(Protocol):
    """Контракт хранилища метаданных загруженных файлов."""

    async def get_by_id(self, attachment_id: UUID) -> Attachment | None:
        """Возвращает метаданные файла по ID или None."""
        ...

    async def get_many_by_ids(self, attachment_ids: list[UUID]) -> list[Attachment]:
        """Возвращает список вложений по набору их идентификаторов."""
        ...

    async def save(self, attachment: Attachment) -> None:
        """Сохраняет или обновляет запись о файле в БД."""
        ...

    async def delete(self, attachment_id: UUID) -> None:
        """Удаляет запись о файле из БД."""
        ...
