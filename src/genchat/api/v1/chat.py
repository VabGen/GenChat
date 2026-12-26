# src/genchat/api/v1/chat.py

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, Query, status
from fastapi.responses import Response, StreamingResponse
from langchain_openai import ChatOpenAI

from genchat.api.dependencies import (
    CorporateKnowledgeRepoDep,
    CurrentUserIdDep,
    SendMessageDep,
    SessionRepoDep,
    get_current_access_context,
    get_generative_model,
)
from genchat.api.schemas import (
    ChatMessageResponse,
    ExportDocxRequest,
    SendMessageRequest,
    SessionDetailResponse,
    SessionSummaryResponse,
)
from genchat.application import SendMessageCommand
from genchat.domain import AccessContext, EntityNotFoundError
from genchat.infrastructure import DocxDocumentBuilder

router = APIRouter(prefix="/chat", tags=["Chat"])

SSE_HEARTBEAT_INTERVAL_SEC = 10.0


@router.post(
    "/stream",
    summary="Отправить сообщение или выбор Choice Card и получить ответ ассистента потоком (SSE)",
)
async def stream_chat_message(
    payload: SendMessageRequest,
    user_id: CurrentUserIdDep,
    access: Annotated[AccessContext, Depends(get_current_access_context)],
    use_case: SendMessageDep,
    session_cookie: Annotated[str | None, Cookie(alias="genchat_session")] = None,
) -> StreamingResponse:
    """Запускает сценарий генерации ответа и стримит события с SSE Heartbeat."""
    command = SendMessageCommand(
        user_id=user_id,
        content=payload.content,
        session_id=payload.session_id,
        attachment_ids=tuple(payload.attachment_ids),
        access_context=access,
        session_cookie=session_cookie,
        choice_response=(
            payload.choice_response.model_dump()
            if payload.choice_response is not None
            else None
        ),
    )

    async def event_generator() -> AsyncIterator[str]:
        stream_iter = use_case.execute(command).__aiter__()
        next_task: asyncio.Task[object] | None = None

        try:
            while True:
                if next_task is None:
                    next_task = asyncio.create_task(anext(stream_iter))

                done, _ = await asyncio.wait(
                    {next_task},
                    timeout=SSE_HEARTBEAT_INTERVAL_SEC,
                )

                if not done:
                    yield ": ping\n\n"
                    continue

                try:
                    event = next_task.result()
                except StopAsyncIteration:
                    break
                finally:
                    next_task = None

                payload_json = json.dumps(
                    {
                        "type": event.type,  # type: ignore[attr-defined]
                        "content": event.content,  # type: ignore[attr-defined]
                        "metadata": event.metadata,  # type: ignore[attr-defined]
                    },
                    ensure_ascii=False,
                )
                yield f"data: {payload_json}\n\n"
        finally:
            if next_task is not None and not next_task.done():
                next_task.cancel()
                with contextlib.suppress(asyncio.CancelledError, StopAsyncIteration):
                    await next_task
            if hasattr(stream_iter, "aclose"):
                with contextlib.suppress(Exception):
                    await stream_iter.aclose()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/sessions",
    response_model=list[SessionSummaryResponse],
    summary="Получить список диалогов пользователя",
)
async def list_sessions(
    user_id: CurrentUserIdDep,
    session_repository: SessionRepoDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[SessionSummaryResponse]:
    """Возвращает список сессий пользователя, отсортированный от новых к старым."""
    sessions = await session_repository.list_by_user(
        user_id=user_id,
        limit=limit,
        offset=offset,
    )
    return [SessionSummaryResponse.model_validate(item) for item in sessions]


@router.get(
    "/sessions/{session_id}",
    response_model=SessionDetailResponse,
    summary="Получить полную историю сообщений конкретной сессии",
)
async def get_session_detail(
    session_id: UUID,
    user_id: CurrentUserIdDep,
    session_repository: SessionRepoDep,
) -> SessionDetailResponse:
    """Возвращает сессию со всеми сообщениями и списком прикреплённых файлов."""
    session = await session_repository.get_by_id(session_id)
    if session is None or session.user_id != user_id:
        raise EntityNotFoundError("ChatSession", session_id)

    return SessionDetailResponse(
        id=session.id,
        title=session.title,
        attachment_ids=session.attachment_ids,
        created_at=session.created_at,
        messages=[ChatMessageResponse.model_validate(msg) for msg in session.messages],
    )


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить диалог и всю его историю",
)
async def delete_session(
    session_id: UUID,
    user_id: CurrentUserIdDep,
    session_repository: SessionRepoDep,
) -> None:
    """Удаляет сессию пользователя по её идентификатору."""
    session = await session_repository.get_by_id(session_id)
    if session is None or session.user_id != user_id:
        raise EntityNotFoundError("ChatSession", session_id)

    await session_repository.delete(session_id)


@router.post(
    "/export/docx",
    summary="Сформировать и скачать готовый файл Word (.docx) по правилам стиля из Базы Знаний",
)
async def export_message_to_docx(
    payload: ExportDocxRequest,
    access: Annotated[AccessContext, Depends(get_current_access_context)],
    corporate_repo: CorporateKnowledgeRepoDep,
    llm: Annotated[ChatOpenAI, Depends(get_generative_model)],
) -> Response:
    """Преобразует ответ ассистента в .docx с применением стандартов и эталонов из БЗ."""
    collection_ids = [payload.collection_id] if payload.collection_id else None
    profiles = await corporate_repo.get_accessible_style_profiles(
        access=access,
        collection_ids=collection_ids,
        limit=1,
    )
    active_style = profiles[0] if profiles else None

    builder = DocxDocumentBuilder(llm)
    result = await builder.build_from_markdown(
        markdown_text=payload.content,
        style_profile=active_style,
        suggested_filename=payload.filename,
    )

    encoded_name = quote(result.filename)
    return Response(
        content=result.content,
        media_type=result.content_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}",
        },
    )
