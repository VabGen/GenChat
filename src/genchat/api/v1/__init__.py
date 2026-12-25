# src/genchat/api/v1/__init__.py

from fastapi import APIRouter

from genchat.api.v1.attachments import router as attachments_router
from genchat.api.v1.auth import router as auth_router
from genchat.api.v1.chat import router as chat_router
from genchat.api.v1.knowledge import router as knowledge_router

v1_router = APIRouter(prefix="/v1")
v1_router.include_router(attachments_router)
v1_router.include_router(auth_router)
v1_router.include_router(chat_router)
v1_router.include_router(knowledge_router)

__all__ = [
    "attachments_router",
    "auth_router",
    "chat_router",
    "knowledge_router",
    "v1_router",
]
