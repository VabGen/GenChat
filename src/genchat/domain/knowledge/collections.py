# src/genchat/domain/knowledge/collections.py

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID, uuid7

KnowledgeDomainType = Literal["tnpa", "style_exemplar", "reference"]
KnowledgeLifecycleStatus = Literal["draft", "active", "deprecated", "archived"]


@dataclass(frozen=True, slots=True)
class AccessContext:
    """Контекст прав доступа текущего пользователя при выполнении запроса."""

    user_id: str
    department_ids: tuple[str, ...] = ()
    roles: tuple[str, ...] = ()
    clearance_level: int = 0


@dataclass(frozen=True, slots=True)
class AclPolicy:
    """Политика доступа (ACL) на уровне коллекции или документа Базы Знаний."""

    is_public: bool = True
    allowed_departments: tuple[str, ...] = ()
    allowed_roles: tuple[str, ...] = ()
    required_clearance: int = 0

    def is_accessible_by(self, ctx: AccessContext) -> bool:
        """Проверяет право доступа пользователя к объекту знаний."""
        if ctx.clearance_level < self.required_clearance:
            return False
        if self.is_public:
            return True
        if self.allowed_departments and any(
            dept in ctx.department_ids for dept in self.allowed_departments
        ):
            return True
        return bool(
            self.allowed_roles and any(role in ctx.roles for role in self.allowed_roles)
        )


@dataclass(frozen=True, slots=True)
class DocumentStyleProfile:
    """Профиль форматирования и стиля для генерации ответов и плагина Word (.docx)."""

    font_family: str = "Times New Roman"
    font_size_pt: float = 14.0
    line_spacing: float = 1.15
    margins_mm: tuple[int, int, int, int] = (20, 15, 20, 30)  # top, right, bottom, left
    tone: str = "официально-деловой"
    header_template: str = ""
    salutation_pattern: str = ""
    signoff_pattern: str = ""
    formatting_rules: tuple[str, ...] = ()


@dataclass(slots=True)
class KnowledgeCollection:
    """Управляемая коллекция (контур) корпоративной Базы Знаний."""

    name: str
    domain_type: KnowledgeDomainType
    owner_id: str
    description: str = ""
    acl: AclPolicy = field(default_factory=AclPolicy)
    default_style: DocumentStyleProfile | None = None
    id: UUID = field(default_factory=uuid7)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(slots=True)
class KnowledgeDocument:
    """Управляемый документ в Базе Знаний с версионированием, ACL и профилем Word."""

    collection_id: UUID
    attachment_id: UUID
    title: str
    domain_type: KnowledgeDomainType
    owner_id: str
    doc_number: str | None = None
    version: int = 1
    status: KnowledgeLifecycleStatus = "draft"
    effective_from: date | None = None
    effective_to: date | None = None
    supersedes_document_id: UUID | None = None
    acl: AclPolicy = field(default_factory=AclPolicy)
    style_profile: DocumentStyleProfile | None = None
    id: UUID = field(default_factory=uuid7)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def is_effective_on(self, target_date: date | None = None) -> bool:
        """Проверяет, активен ли документ и действует ли он на указанную дату."""
        if self.status != "active":
            return False
        check_date = target_date or datetime.now(UTC).date()
        if self.effective_from and check_date < self.effective_from:
            return False
        return not (self.effective_to and check_date > self.effective_to)

    def activate(self) -> None:
        """Переводит документ в рабочий статус после завершения индексации."""
        self.status = "active"
        self.updated_at = datetime.now(UTC)

    def deprecate(self) -> None:
        """Помечает редакцию документа как устаревшую (заменённую новой версией)."""
        self.status = "deprecated"
        self.updated_at = datetime.now(UTC)
