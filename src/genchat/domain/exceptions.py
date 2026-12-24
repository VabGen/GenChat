# src/genchat/domain/exceptions.py

from uuid import UUID


class DomainError(Exception):
    """Базовое исключение для всех ошибок бизнес-логики (домена)."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class EntityNotFoundError(DomainError):
    """Выбрасывается, когда запрашиваемая сущность не найдена."""

    def __init__(self, entity_name: str, entity_id: UUID | str) -> None:
        self.entity_name = entity_name
        self.entity_id = str(entity_id)
        super().__init__(f"{entity_name} с идентификатором '{entity_id}' не найден(а).")


class DomainValidationError(DomainError):
    """Выбрасывается при нарушении инвариантов или правил домена."""


class UnsupportedFileTypeError(DomainValidationError):
    """Выбрасывается при попытке загрузить неподдерживаемый формат файла."""

    def __init__(self, content_type: str, allowed_types: tuple[str, ...]) -> None:
        self.content_type = content_type
        self.allowed_types = allowed_types
        allowed = ", ".join(allowed_types)
        super().__init__(
            f"Неподдерживаемый тип файла '{content_type}'. Разрешены: {allowed}."
        )


class FileSizeLimitExceededError(DomainValidationError):
    """Выбрасывается при превышении максимально допустимого размера файла."""

    def __init__(self, size_bytes: int, max_size_bytes: int) -> None:
        self.size_bytes = size_bytes
        self.max_size_bytes = max_size_bytes
        super().__init__(
            f"Размер файла ({size_bytes} байт) превышает лимит ({max_size_bytes} байт)."
        )


class AttachmentProcessingError(DomainError):
    """Выбрасывается при сбое чтения или извлечения текста из файла."""
