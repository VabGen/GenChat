# src/genchat/infrastructure/ai/payloads.py

import base64
from pathlib import Path
from uuid import UUID

from deepagents.backends.utils import create_file_data
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from genchat.application.interfaces import FileStorage
from genchat.domain import Attachment, ChatMessage
from genchat.infrastructure.storage import IMAGE_CONTENT_TYPES

VIRTUAL_ATTACHMENTS_DIR = "/attachments"


def build_virtual_files(attachments: list[Attachment]) -> dict[str, dict]:
    """Формирует виртуальную ФС для StateBackend в deepagents из текстовых вложений."""
    virtual_files: dict[str, dict] = {}
    for item in attachments:
        if item.content_type in IMAGE_CONTENT_TYPES:
            continue
        if not item.extracted_text:
            continue

        virtual_path = _to_virtual_path(item)
        virtual_files[virtual_path] = create_file_data(item.extracted_text)

    return virtual_files


async def build_langchain_messages(
    *,
    messages: list[ChatMessage],
    attachments: list[Attachment],
    storage: FileStorage,
) -> list[BaseMessage]:
    """Преобразует доменную историю чата в LangChain-сообщения с поддержкой Vision."""
    attachments_by_id: dict[UUID, Attachment] = {item.id: item for item in attachments}
    result: list[BaseMessage] = []

    for msg in messages:
        if msg.role == "system":
            result.append(SystemMessage(content=msg.content))
            continue

        if msg.role == "assistant":
            result.append(AIMessage(content=msg.content))
            continue

        msg_attachments = [
            attachments_by_id[att_id]
            for att_id in msg.attachment_ids
            if att_id in attachments_by_id
        ]

        text_part = _enrich_text_with_doc_refs(msg.content, msg_attachments)
        image_attachments = [
            item for item in msg_attachments if item.content_type in IMAGE_CONTENT_TYPES
        ]

        if not image_attachments:
            result.append(HumanMessage(content=text_part))
            continue

        content_blocks: list[dict] = []
        if text_part:
            content_blocks.append({"type": "text", "text": text_part})

        for img in image_attachments:
            data_url = await _encode_image_to_data_url(img, storage)
            content_blocks.append(
                {
                    "type": "image_url",
                    "image_url": {"url": data_url},
                }
            )

        result.append(HumanMessage(content=content_blocks))

    return result


def _to_virtual_path(attachment: Attachment) -> str:
    safe_name = Path(attachment.filename).name.replace(" ", "_")
    return f"{VIRTUAL_ATTACHMENTS_DIR}/{attachment.id}_{safe_name}"


def _enrich_text_with_doc_refs(text: str, msg_attachments: list[Attachment]) -> str:
    doc_refs = [
        f"- {item.filename} (путь: {_to_virtual_path(item)})"
        for item in msg_attachments
        if item.content_type not in IMAGE_CONTENT_TYPES and item.extracted_text
    ]
    if not doc_refs:
        return text

    refs_block = "\n".join(doc_refs)
    return (
        f"{text}\n\n"
        f"[Прикреплённые документы доступны через read_file / grep:\n{refs_block}]"
    ).strip()


async def _encode_image_to_data_url(
    attachment: Attachment,
    storage: FileStorage,
) -> str:
    chunks: list[bytes] = []
    async for chunk in storage.read_stream(attachment.storage_path):
        chunks.append(chunk)

    raw_bytes = b"".join(chunks)
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    return f"data:{attachment.content_type};base64,{encoded}"
