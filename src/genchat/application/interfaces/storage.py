# src/genchat/application/interfaces/storage.py

from collections.abc import AsyncIterator
from typing import Protocol


class FileStorage(Protocol):
    """Контракт бинарного хранилища файлов (локальный диск, S3, MinIO)."""

    async def save(
        self,
        *,
        user_id: str,
        filename: str,
        content: bytes,
    ) -> str:
        """Сохраняет файл и возвращает уникальный путь/ключ в хранилище (storage_path)."""
        ...

    def read_stream(
        self,
        storage_path: str,
        chunk_size: int = 65536,
    ) -> AsyncIterator[bytes]:
        """Возвращает асинхронный поток байтов файла по его пути в хранилище."""
        ...

    async def read(self, storage_path: str) -> bytes:
        """Читает бинарное содержимое файла по относительному storage_path."""
        ...

    async def delete(self, storage_path: str) -> None:
        """Удаляет файл из хранилища по его пути."""
        ...


class TextExtractor(Protocol):
    """Контракт парсера для извлечения текстового содержимого из файлов."""

    def supports(self, content_type: str, filename: str) -> bool:
        """Проверяет, поддерживается ли данный тип или расширение файла."""
        ...

    async def extract(
        self,
        *,
        content: bytes,
        content_type: str,
        filename: str,
    ) -> str:
        """Извлекает текстовое представление документа для передачи в контекст ИИ."""
        ...
