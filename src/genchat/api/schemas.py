# src/genchat/api/schemas.py

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from genchat.domain import AttachmentStatus, Role

KnowledgeDomainLiteral = Literal["tnpa", "style_exemplar", "reference"]
KnowledgeStatusLiteral = Literal["draft", "active", "deprecated", "archived"]


class AttachmentResponse(BaseModel):
    """Ответ API с метаданными загруженного вложения."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    status: AttachmentStatus
    error_message: str | None = None
    created_at: datetime


class SendMessageRequest(BaseModel):
    """Запрос на отправку сообщения в чат (с созданием или продолжением сессии)."""

    content: str = Field(
        default="",
        max_length=32_000,
        description="Текст вопроса пользователя",
    )
    session_id: UUID | None = Field(
        default=None,
        description="ID существующей сессии (если None — будет создана новая)",
    )
    attachment_ids: list[UUID] = Field(
        default_factory=list,
        description="Список ID предварительно загруженных вложений",
    )


class ChatMessageResponse(BaseModel):
    """Ответ API с одним сообщением из истории диалога."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: Role
    content: str
    attachment_ids: list[UUID]
    tokens_used: int | None = None
    created_at: datetime


class SessionSummaryResponse(BaseModel):
    """Краткая карточка сессии для боковой панели истории."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    created_at: datetime


class SessionDetailResponse(BaseModel):
    """Детальная информация о сессии вместе со всей историей сообщений."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    attachment_ids: list[UUID]
    messages: list[ChatMessageResponse]
    created_at: datetime


class ErrorResponse(BaseModel):
    """Единый формат ответа об ошибке API."""

    detail: str
    code: str


class AclPolicySchema(BaseModel):
    """Схема правил доступа (ACL) для коллекции или документа БЗ."""

    is_public: bool = True
    allowed_departments: list[str] = Field(default_factory=list)
    allowed_roles: list[str] = Field(default_factory=list)
    required_clearance: int = Field(default=0, ge=0)


class DocumentStyleProfileSchema(BaseModel):
    """Схема профиля форматирования (для ответов ИИ и плагина Word .docx)."""

    font_family: str = "Times New Roman"
    font_size_pt: float = 14.0
    line_spacing: float = 1.15
    margins_mm: list[int] = Field(default_factory=lambda: [20, 15, 20, 30])
    tone: str = "официально-деловой"
    header_template: str = ""
    salutation_pattern: str = ""
    signoff_pattern: str = ""
    formatting_rules: list[str] = Field(default_factory=list)


class CreateKnowledgeCollectionRequest(BaseModel):
    """Запрос на создание контура (коллекции) корпоративной Базы Знаний."""

    name: str = Field(..., min_length=2, max_length=255)
    domain_type: KnowledgeDomainLiteral
    description: str = Field(default="", max_length=2000)
    acl: AclPolicySchema = Field(default_factory=AclPolicySchema)


class KnowledgeCollectionResponse(BaseModel):
    """Ответ API с данными коллекции Базы Знаний."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    domain_type: KnowledgeDomainLiteral
    owner_id: str
    description: str
    acl: AclPolicySchema
    created_at: datetime


class KnowledgeDocumentResponse(BaseModel):
    """Ответ API с данными документа Базы Знаний, версией и профилем стиля Word."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    collection_id: UUID
    attachment_id: UUID
    title: str
    domain_type: KnowledgeDomainLiteral
    owner_id: str
    doc_number: str | None = None
    version: int
    status: KnowledgeStatusLiteral
    effective_from: date | None = None
    effective_to: date | None = None
    supersedes_document_id: UUID | None = None
    acl: AclPolicySchema
    style_profile: DocumentStyleProfileSchema | None = None
    created_at: datetime
    updated_at: datetime


class ExportDocxRequest(BaseModel):
    """Запрос на формирование чистового файла Word (.docx) из ответа ассистента."""

    content: str = Field(..., min_length=1, max_length=64_000)
    filename: str = Field(default="Ответ_на_обращение.docx", max_length=255)
    collection_id: UUID | None = None


class SedLoginRequest(BaseModel):
    """Запрос на вход по логину и паролю СЭД."""

    login: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=1, max_length=512)


class SedUserProfileResponse(BaseModel):
    """Профиль сотрудника СЭД."""

    id: str
    login: str
    full_name: str
    display_name: str
    initials: str
    email: str = ""
    department_id: str = ""
    department_name: str = ""
    post_name: str = ""
    org_id: str = ""


class AuthStateResponse(BaseModel):
    """Текущий статус аутентификации (Гость или сотрудник СЭД)."""

    authenticated: bool
    user: SedUserProfileResponse | None = None
    sed_base_url: str
