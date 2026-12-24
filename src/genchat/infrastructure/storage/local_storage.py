# src/genchat/infrastructure/storage/local_storage.py

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import uuid7


class LocalFileStorage:
    """Реализация FileStorage на базе локальной файловой системы."""

    def __init__(self, base_dir: Path) -> None:
        self._base_dir = base_dir.resolve()
        self._base_dir.mkdir(parents=True, exist_ok=True)

    async def save(
        self,
        *,
        user_id: str,
        filename: str,
        content: bytes,
    ) -> str:
        """Сохраняет байты файла на диск и возвращает относительный storage_path."""
        safe_user_dir = self._sanitize_segment(user_id)
        safe_filename = self._sanitize_segment(Path(filename).name or "file")
        unique_name = f"{uuid7()}_{safe_filename}"

        relative_path = Path(safe_user_dir) / unique_name
        target_path = self._resolve_safe_path(relative_path)

        await asyncio.to_thread(self._write_bytes, target_path, content)
        return relative_path.as_posix()

    async def read_stream(
        self,
        storage_path: str,
        chunk_size: int = 65536,
    ) -> AsyncIterator[bytes]:
        """Асинхронно читает файл с диска чанками заданного размера."""
        target_path = self._resolve_safe_path(Path(storage_path))
        file_obj = await asyncio.to_thread(target_path.open, "rb")
        try:
            while True:
                chunk = await asyncio.to_thread(file_obj.read, chunk_size)
                if not chunk:
                    break
                yield chunk
        finally:
            await asyncio.to_thread(file_obj.close)

    async def read(self, storage_path: str) -> bytes:
        """Асинхронно читает байты файла по относительному пути в хранилище."""
        target_path = self._resolve_safe_path(Path(storage_path))
        if not target_path.is_file():
            raise FileNotFoundError(f"Файл не найден в хранилище: {storage_path}")

        return await asyncio.to_thread(target_path.read_bytes)



    async def delete(self, storage_path: str) -> None:
        """Удаляет файл с диска, если он существует."""
        target_path = self._resolve_safe_path(Path(storage_path))
        await asyncio.to_thread(target_path.unlink, True)

    def _resolve_safe_path(self, relative_path: Path) -> Path:
        """Гарантирует, что итоговый путь не выходит за пределы base_dir."""
        resolved = (self._base_dir / relative_path).resolve()
        if not resolved.is_relative_to(self._base_dir):
            raise ValueError(f"Небезопасный путь к файлу: {relative_path}")
        return resolved

    @staticmethod
    def _sanitize_segment(value: str) -> str:
        """Оставляет в сегменте пути только безопасные символы."""
        cleaned = "".join(
            ch if ch.isalnum() or ch in ("-", "_", ".") else "_" for ch in value.strip()
        )
        return cleaned.lstrip(".") or "unnamed"

    @staticmethod
    def _write_bytes(path: Path, content: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
