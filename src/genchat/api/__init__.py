# src/genchat/api/__init__.py

from genchat.api.exceptions import register_exception_handlers
from genchat.api.v1 import auth_router, knowledge_router, v1_router

__all__ = [
    "auth_router",
    "knowledge_router",
    "register_exception_handlers",
    "v1_router",
]
