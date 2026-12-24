# src/genchat/domain/__init__.py

from genchat.domain.attachments import Attachment, AttachmentStatus
from genchat.domain.chat import ChatMessage, ChatSession, Role
from genchat.domain.exceptions import (
    AttachmentProcessingError,
    DomainError,
    DomainValidationError,
    EntityNotFoundError,
    FileSizeLimitExceededError,
    UnsupportedFileTypeError,
)
from genchat.domain.knowledge import (
    AccessContext,
    AclPolicy,
    ContextualChunk,
    DocumentStyleProfile,
    HybridKnowledgeContext,
    KnowledgeCollection,
    KnowledgeDocument,
    KnowledgeDomainType,
    KnowledgeEntity,
    KnowledgeLifecycleStatus,
    KnowledgeRelation,
    LogicalRule,
    QueryStrategy,
    RetrievalEvaluation,
)

__all__ = [
    "AccessContext",
    "AclPolicy",
    "Attachment",
    "AttachmentProcessingError",
    "AttachmentStatus",
    "ChatMessage",
    "ChatSession",
    "ContextualChunk",
    "DocumentStyleProfile",
    "DomainError",
    "DomainValidationError",
    "EntityNotFoundError",
    "FileSizeLimitExceededError",
    "HybridKnowledgeContext",
    "KnowledgeCollection",
    "KnowledgeDocument",
    "KnowledgeDomainType",
    "KnowledgeEntity",
    "KnowledgeLifecycleStatus",
    "KnowledgeRelation",
    "LogicalRule",
    "QueryStrategy",
    "RetrievalEvaluation",
    "Role",
    "UnsupportedFileTypeError",
]
