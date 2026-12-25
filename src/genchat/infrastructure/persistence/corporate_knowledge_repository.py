# src/genchat/infrastructure/persistence/corporate_knowledge_repository.py

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from genchat.domain import (
    AccessContext,
    AclPolicy,
    ContextualChunk,
    DocumentStyleProfile,
    KnowledgeCollection,
    KnowledgeDocument,
    KnowledgeDomainType,
    KnowledgeLifecycleStatus,
    KnowledgeRelation,
    LogicalRule,
)
from genchat.infrastructure.persistence.knowledge_models import (
    KnowledgeChunkModel,
    KnowledgeCollectionModel,
    KnowledgeDocumentModel,
    KnowledgeRelationModel,
    LogicalRuleModel,
)

RRF_K = 60


def _serialize_acl(acl: AclPolicy) -> dict[str, Any]:
    return {
        "is_public": acl.is_public,
        "allowed_departments": list(acl.allowed_departments),
        "allowed_roles": list(acl.allowed_roles),
        "required_clearance": acl.required_clearance,
    }


def _deserialize_acl(raw: dict[str, Any] | None) -> AclPolicy:
    if not raw:
        return AclPolicy()
    return AclPolicy(
        is_public=bool(raw.get("is_public", True)),
        allowed_departments=tuple(raw.get("allowed_departments") or ()),
        allowed_roles=tuple(raw.get("allowed_roles") or ()),
        required_clearance=int(raw.get("required_clearance", 0)),
    )


def _serialize_style(style: DocumentStyleProfile | None) -> dict[str, Any] | None:
    if style is None:
        return None
    return {
        "font_family": style.font_family,
        "font_size_pt": style.font_size_pt,
        "line_spacing": style.line_spacing,
        "margins_mm": list(style.margins_mm),
        "tone": style.tone,
        "header_template": style.header_template,
        "salutation_pattern": style.salutation_pattern,
        "signoff_pattern": style.signoff_pattern,
        "formatting_rules": list(style.formatting_rules),
    }


def _deserialize_style(raw: dict[str, Any] | None) -> DocumentStyleProfile | None:
    if not raw:
        return None
    margins = raw.get("margins_mm") or [20, 15, 20, 30]
    margins_tuple = (
        int(margins[0]),
        int(margins[1]),
        int(margins[2]),
        int(margins[3]),
    )
    return DocumentStyleProfile(
        font_family=str(raw.get("font_family", "Times New Roman")),
        font_size_pt=float(raw.get("font_size_pt", 14.0)),
        line_spacing=float(raw.get("line_spacing", 1.15)),
        margins_mm=margins_tuple,
        tone=str(raw.get("tone", "официально-деловой")),
        header_template=str(raw.get("header_template", "")),
        salutation_pattern=str(raw.get("salutation_pattern", "")),
        signoff_pattern=str(raw.get("signoff_pattern", "")),
        formatting_rules=tuple(raw.get("formatting_rules") or ()),
    )


class SqlAlchemyCorporateKnowledgeRepository:
    """PostgreSQL 18 + pgvector репозиторий корпоративной Базы Знаний с ACL."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_collection(
        self, collection: KnowledgeCollection
    ) -> KnowledgeCollection:
        model = KnowledgeCollectionModel(
            id=collection.id,
            name=collection.name,
            domain_type=collection.domain_type,
            owner_id=collection.owner_id,
            description=collection.description,
            acl_policy=_serialize_acl(collection.acl),
            default_style=_serialize_style(collection.default_style),
            created_at=collection.created_at,
        )
        self._session.add(model)
        await self._session.commit()
        return collection

    async def list_accessible_collections(
        self, access: AccessContext
    ) -> list[KnowledgeCollection]:
        stmt = select(KnowledgeCollectionModel).order_by(
            KnowledgeCollectionModel.created_at.desc()
        )
        rows = (await self._session.scalars(stmt)).all()
        result: list[KnowledgeCollection] = []
        for row in rows:
            domain = self._to_collection_domain(row)
            if domain.acl.is_accessible_by(access):
                result.append(domain)
        return result

    async def get_collection(self, collection_id: UUID) -> KnowledgeCollection | None:
        row = await self._session.get(KnowledgeCollectionModel, collection_id)
        return self._to_collection_domain(row) if row is not None else None

    async def save_document(self, document: KnowledgeDocument) -> KnowledgeDocument:
        existing = await self._session.get(KnowledgeDocumentModel, document.id)
        if existing is None:
            model = KnowledgeDocumentModel(
                id=document.id,
                collection_id=document.collection_id,
                attachment_id=document.attachment_id,
                title=document.title,
                domain_type=document.domain_type,
                owner_id=document.owner_id,
                doc_number=document.doc_number,
                version=document.version,
                status=document.status,
                effective_from=document.effective_from,
                effective_to=document.effective_to,
                supersedes_document_id=document.supersedes_document_id,
                acl_policy=_serialize_acl(document.acl),
                style_profile=_serialize_style(document.style_profile),
                created_at=document.created_at,
                updated_at=document.updated_at,
            )
            self._session.add(model)
        else:
            existing.title = document.title
            existing.doc_number = document.doc_number
            existing.version = document.version
            existing.status = document.status
            existing.effective_from = document.effective_from
            existing.effective_to = document.effective_to
            existing.supersedes_document_id = document.supersedes_document_id
            existing.acl_policy = _serialize_acl(document.acl)
            existing.style_profile = _serialize_style(document.style_profile)
            existing.updated_at = document.updated_at
        await self._session.commit()
        return document

    async def get_document(self, document_id: UUID) -> KnowledgeDocument | None:
        row = await self._session.get(KnowledgeDocumentModel, document_id)
        return self._to_document_domain(row) if row is not None else None

    async def list_documents(
        self,
        *,
        access: AccessContext,
        collection_id: UUID | None = None,
        domain_type: KnowledgeDomainType | None = None,
        status: KnowledgeLifecycleStatus | None = None,
    ) -> list[KnowledgeDocument]:
        stmt = select(KnowledgeDocumentModel).order_by(
            KnowledgeDocumentModel.updated_at.desc()
        )
        if collection_id is not None:
            stmt = stmt.where(KnowledgeDocumentModel.collection_id == collection_id)
        if domain_type is not None:
            stmt = stmt.where(KnowledgeDocumentModel.domain_type == domain_type)
        if status is not None:
            stmt = stmt.where(KnowledgeDocumentModel.status == status)

        rows = (await self._session.scalars(stmt)).all()
        result: list[KnowledgeDocument] = []
        for row in rows:
            doc = self._to_document_domain(row)
            if doc.acl.is_accessible_by(access):
                result.append(doc)
        return result

    async def search_accessible_chunks(
        self,
        *,
        access: AccessContext,
        query_text: str,
        query_embedding: list[float],
        domain_types: list[KnowledgeDomainType] | None = None,
        collection_ids: list[UUID] | None = None,
        as_of_date: date | None = None,
        limit: int = 6,
    ) -> list[ContextualChunk]:
        allowed_doc_ids = await self._resolve_accessible_document_ids(
            access=access,
            domain_types=domain_types,
            collection_ids=collection_ids,
            as_of_date=as_of_date,
        )
        if not allowed_doc_ids:
            return []

        candidate_limit = max(limit * 3, 15)

        vec_stmt = (
            select(KnowledgeChunkModel)
            .where(KnowledgeChunkModel.knowledge_document_id.in_(allowed_doc_ids))
            .order_by(KnowledgeChunkModel.embedding.cosine_distance(query_embedding))
            .limit(candidate_limit)
        )
        vec_rows = (await self._session.scalars(vec_stmt)).all()

        ts_vector = func.to_tsvector(
            "russian",
            KnowledgeChunkModel.contextual_header + " " + KnowledgeChunkModel.content,
        )
        ts_query = func.plainto_tsquery("russian", query_text)
        fts_stmt = (
            select(KnowledgeChunkModel)
            .where(
                KnowledgeChunkModel.knowledge_document_id.in_(allowed_doc_ids),
                ts_vector.op("@@")(ts_query),
            )
            .order_by(func.ts_rank_cd(ts_vector, ts_query).desc())
            .limit(candidate_limit)
        )
        fts_rows = (await self._session.scalars(fts_stmt)).all()

        scores: dict[UUID, float] = {}
        models_by_id: dict[UUID, KnowledgeChunkModel] = {}

        for rank, row in enumerate(vec_rows, start=1):
            scores[row.id] = scores.get(row.id, 0.0) + 1.0 / (RRF_K + rank)
            models_by_id[row.id] = row

        for rank, row in enumerate(fts_rows, start=1):
            scores[row.id] = scores.get(row.id, 0.0) + 1.0 / (RRF_K + rank)
            models_by_id[row.id] = row

        ranked_ids = sorted(scores, key=lambda cid: scores[cid], reverse=True)[:limit]
        return [self._to_chunk_domain(models_by_id[cid]) for cid in ranked_ids]

    async def traverse_accessible_graph(
        self,
        *,
        access: AccessContext,
        seed_terms: list[str],
        domain_types: list[KnowledgeDomainType] | None = None,
        collection_ids: list[UUID] | None = None,
        as_of_date: date | None = None,
        max_hops: int = 2,
        limit: int = 12,
    ) -> list[KnowledgeRelation]:
        allowed_doc_ids = await self._resolve_accessible_document_ids(
            access=access,
            domain_types=domain_types,
            collection_ids=collection_ids,
            as_of_date=as_of_date,
        )
        if not allowed_doc_ids or not seed_terms:
            return []

        visited_ids: set[UUID] = set()
        collected: list[KnowledgeRelation] = []
        frontier = {term.strip() for term in seed_terms if term.strip()}

        for _ in range(max_hops):
            if not frontier or len(collected) >= limit:
                break

            like_clauses = []
            for term in list(frontier)[:10]:
                pattern = f"%{term}%"
                like_clauses.append(KnowledgeRelationModel.source_entity.ilike(pattern))
                like_clauses.append(KnowledgeRelationModel.target_entity.ilike(pattern))

            stmt = (
                select(KnowledgeRelationModel)
                .where(
                    KnowledgeRelationModel.knowledge_document_id.in_(allowed_doc_ids),
                    or_(*like_clauses),
                )
                .limit(limit * 2)
            )
            rows = (await self._session.scalars(stmt)).all()

            next_frontier: set[str] = set()
            for row in rows:
                if row.id in visited_ids:
                    continue
                visited_ids.add(row.id)
                collected.append(
                    KnowledgeRelation(
                        id=row.id,
                        attachment_id=row.attachment_id,
                        user_id=row.user_id,
                        source_entity=row.source_entity,
                        relation_type=row.relation_type,
                        target_entity=row.target_entity,
                        evidence=row.evidence,
                        source_chunk_id=row.source_chunk_id,
                        collection_id=row.collection_id,
                        knowledge_document_id=row.knowledge_document_id,
                    )
                )
                next_frontier.add(row.source_entity)
                next_frontier.add(row.target_entity)
                if len(collected) >= limit:
                    break

            frontier = next_frontier

        return collected

    async def search_accessible_rules(
        self,
        *,
        access: AccessContext,
        query_text: str,
        domain_types: list[KnowledgeDomainType] | None = None,
        collection_ids: list[UUID] | None = None,
        as_of_date: date | None = None,
        limit: int = 8,
    ) -> list[LogicalRule]:
        allowed_doc_ids = await self._resolve_accessible_document_ids(
            access=access,
            domain_types=domain_types,
            collection_ids=collection_ids,
            as_of_date=as_of_date,
        )
        if not allowed_doc_ids:
            return []

        ts_vector = func.to_tsvector(
            "russian",
            LogicalRuleModel.premise
            + " "
            + LogicalRuleModel.conclusion
            + " "
            + func.coalesce(LogicalRuleModel.exceptions, ""),
        )
        ts_query = func.plainto_tsquery("russian", query_text)
        stmt = (
            select(LogicalRuleModel)
            .where(
                LogicalRuleModel.knowledge_document_id.in_(allowed_doc_ids),
                ts_vector.op("@@")(ts_query),
            )
            .order_by(func.ts_rank_cd(ts_vector, ts_query).desc())
            .limit(limit)
        )
        rows = (await self._session.scalars(stmt)).all()
        return [
            LogicalRule(
                id=row.id,
                attachment_id=row.attachment_id,
                user_id=row.user_id,
                premise=row.premise,
                conclusion=row.conclusion,
                exceptions=row.exceptions,
                source_chunk_id=row.source_chunk_id,
                collection_id=row.collection_id,
                knowledge_document_id=row.knowledge_document_id,
                source_citation=row.source_citation,
            )
            for row in rows
        ]

    async def get_accessible_style_profiles(
        self,
        *,
        access: AccessContext,
        collection_ids: list[UUID] | None = None,
        limit: int = 3,
    ) -> list[DocumentStyleProfile]:
        stmt = (
            select(KnowledgeDocumentModel)
            .where(
                KnowledgeDocumentModel.status == "active",
                KnowledgeDocumentModel.style_profile.is_not(None),
                KnowledgeDocumentModel.domain_type.in_(["style_exemplar", "tnpa"]),
            )
            .order_by(KnowledgeDocumentModel.updated_at.desc())
        )
        if collection_ids:
            stmt = stmt.where(KnowledgeDocumentModel.collection_id.in_(collection_ids))

        rows = (await self._session.scalars(stmt)).all()
        profiles: list[DocumentStyleProfile] = []
        for row in rows:
            doc = self._to_document_domain(row)
            if doc.acl.is_accessible_by(access) and doc.style_profile is not None:
                profiles.append(doc.style_profile)
            if len(profiles) >= limit:
                break
        return profiles

    async def _resolve_accessible_document_ids(
        self,
        *,
        access: AccessContext,
        domain_types: list[KnowledgeDomainType] | None = None,
        collection_ids: list[UUID] | None = None,
        as_of_date: date | None = None,
    ) -> list[UUID]:
        """Возвращает ID только активных, действующих на дату и разрешённых по ACL документов."""
        target_date = as_of_date or datetime.now(UTC).date()
        stmt = select(KnowledgeDocumentModel).where(
            KnowledgeDocumentModel.status == "active"
        )
        if domain_types:
            stmt = stmt.where(KnowledgeDocumentModel.domain_type.in_(domain_types))
        if collection_ids:
            stmt = stmt.where(KnowledgeDocumentModel.collection_id.in_(collection_ids))

        rows = (await self._session.scalars(stmt)).all()
        allowed_ids: list[UUID] = []
        for row in rows:
            doc = self._to_document_domain(row)
            if doc.is_effective_on(target_date) and doc.acl.is_accessible_by(access):
                allowed_ids.append(doc.id)
        return allowed_ids

    async def delete_collection(self, collection_id: UUID) -> None:
        stmt = delete(KnowledgeCollectionModel).where(
            KnowledgeCollectionModel.id == collection_id
        )
        await self._session.execute(stmt)
        await self._session.commit()

    async def delete_document(self, document_id: UUID) -> None:
        stmt = delete(KnowledgeDocumentModel).where(
            KnowledgeDocumentModel.id == document_id
        )
        await self._session.execute(stmt)
        await self._session.commit()

    @staticmethod
    def _to_collection_domain(
        row: KnowledgeCollectionModel,
    ) -> KnowledgeCollection:
        return KnowledgeCollection(
            id=row.id,
            name=row.name,
            domain_type=row.domain_type,  # type: ignore[arg-type]
            owner_id=row.owner_id,
            description=row.description,
            acl=_deserialize_acl(row.acl_policy),
            default_style=_deserialize_style(row.default_style),
            created_at=row.created_at,
        )

    @staticmethod
    def _to_document_domain(row: KnowledgeDocumentModel) -> KnowledgeDocument:
        return KnowledgeDocument(
            id=row.id,
            collection_id=row.collection_id,
            attachment_id=row.attachment_id,
            title=row.title,
            domain_type=row.domain_type,  # type: ignore[arg-type]
            owner_id=row.owner_id,
            doc_number=row.doc_number,
            version=row.version,
            status=row.status,  # type: ignore[arg-type]
            effective_from=row.effective_from,
            effective_to=row.effective_to,
            supersedes_document_id=row.supersedes_document_id,
            acl=_deserialize_acl(row.acl_policy),
            style_profile=_deserialize_style(row.style_profile),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _to_chunk_domain(row: KnowledgeChunkModel) -> ContextualChunk:
        return ContextualChunk(
            id=row.id,
            attachment_id=row.attachment_id,
            user_id=row.user_id,
            chunk_index=row.chunk_index,
            content=row.content,
            contextual_header=row.contextual_header,
            collection_id=row.collection_id,
            knowledge_document_id=row.knowledge_document_id,
            domain_type=row.domain_type,  # type: ignore[arg-type]
            source_citation=row.source_citation,
            created_at=row.created_at,
        )
