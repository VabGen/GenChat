# src/genchat/api/exceptions.py

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from genchat.domain import (
    AttachmentProcessingError,
    DomainError,
    DomainValidationError,
    EntityNotFoundError,
    FileSizeLimitExceededError,
    UnsupportedFileTypeError,
)


def register_exception_handlers(app: FastAPI) -> None:
    """Регистрирует глобальные обработчики доменных исключений в приложении FastAPI."""

    @app.exception_handler(EntityNotFoundError)
    async def handle_not_found(
        _request: Request,
        exc: EntityNotFoundError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": exc.message, "code": "ENTITY_NOT_FOUND"},
        )

    @app.exception_handler(FileSizeLimitExceededError)
    async def handle_file_too_large(
        _request: Request,
        exc: FileSizeLimitExceededError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            content={"detail": exc.message, "code": "FILE_TOO_LARGE"},
        )

    @app.exception_handler(UnsupportedFileTypeError)
    async def handle_unsupported_media(
        _request: Request,
        exc: UnsupportedFileTypeError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            content={"detail": exc.message, "code": "UNSUPPORTED_FILE_TYPE"},
        )

    @app.exception_handler(DomainValidationError)
    async def handle_validation_error(
        _request: Request,
        exc: DomainValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": exc.message, "code": "DOMAIN_VALIDATION_ERROR"},
        )

    @app.exception_handler(AttachmentProcessingError)
    async def handle_attachment_processing(
        _request: Request,
        exc: AttachmentProcessingError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": exc.message, "code": "ATTACHMENT_PROCESSING_ERROR"},
        )

    @app.exception_handler(DomainError)
    async def handle_generic_domain_error(
        _request: Request,
        exc: DomainError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": exc.message, "code": "DOMAIN_ERROR"},
        )
