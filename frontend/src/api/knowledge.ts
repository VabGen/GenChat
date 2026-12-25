import type {
  CreateCollectionPayload,
  KnowledgeCollection,
  KnowledgeDocument,
  KnowledgeDomainType,
} from "../types/knowledge";
import { ApiError } from "./client";

const API_BASE = "/api/v1/knowledge";

async function parseError(response: Response): Promise<never> {
  let detail = `Ошибка сервера (${response.status})`;
  try {
    const body = (await response.json()) as { detail?: string };
    if (body?.detail) {
      detail = body.detail;
    }
  } catch {
    // Игнорируем не-JSON тело ошибки
  }
  throw new ApiError(detail, response.status);
}

export async function fetchKnowledgeCollections(): Promise<
  KnowledgeCollection[]
> {
  const response = await fetch(`${API_BASE}/collections`, {
    credentials: "include",
  });
  if (!response.ok) return parseError(response);
  return (await response.json()) as KnowledgeCollection[];
}

export async function createKnowledgeCollection(
  payload: CreateCollectionPayload,
): Promise<KnowledgeCollection> {
  const response = await fetch(`${API_BASE}/collections`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) return parseError(response);
  return (await response.json()) as KnowledgeCollection;
}

export async function fetchKnowledgeDocuments(params?: {
  collectionId?: string;
  domainType?: KnowledgeDomainType;
}): Promise<KnowledgeDocument[]> {
  const query = new URLSearchParams();
  if (params?.collectionId) query.set("collection_id", params.collectionId);
  if (params?.domainType) query.set("domain_type", params.domainType);

  const suffix = query.toString() ? `?${query.toString()}` : "";
  const response = await fetch(`${API_BASE}/documents${suffix}`, {
    credentials: "include",
  });
  if (!response.ok) return parseError(response);
  return (await response.json()) as KnowledgeDocument[];
}

export async function uploadKnowledgeDocument(params: {
  collectionId: string;
  file: File;
  title?: string;
  docNumber?: string;
  effectiveFrom?: string;
  isPublic?: boolean;
  allowedDepartments?: string;
}): Promise<KnowledgeDocument> {
  const formData = new FormData();
  formData.append("collection_id", params.collectionId);
  formData.append("file", params.file);
  if (params.title) formData.append("title", params.title);
  if (params.docNumber) formData.append("doc_number", params.docNumber);
  if (params.effectiveFrom) {
    formData.append("effective_from", params.effectiveFrom);
  }
  formData.append("is_public", String(params.isPublic ?? true));
  if (params.allowedDepartments) {
    formData.append("allowed_departments", params.allowedDepartments);
  }

  const response = await fetch(`${API_BASE}/documents`, {
    method: "POST",
    credentials: "include",
    body: formData,
  });
  if (!response.ok) return parseError(response);
  return (await response.json()) as KnowledgeDocument;
}

export async function archiveKnowledgeDocument(
  documentId: string,
): Promise<KnowledgeDocument> {
  const response = await fetch(`${API_BASE}/documents/${documentId}/archive`, {
    method: "PATCH",
    credentials: "include",
  });
  if (!response.ok) return parseError(response);
  return (await response.json()) as KnowledgeDocument;
}

export async function deleteKnowledgeCollection(
  collectionId: string,
): Promise<void> {
  const response = await fetch(`${API_BASE}/collections/${collectionId}`, {
    method: "DELETE",
    credentials: "include",
  });
  if (!response.ok && response.status !== 204) {
    return parseError(response);
  }
}

export async function deleteKnowledgeDocument(
  documentId: string,
): Promise<void> {
  const response = await fetch(`${API_BASE}/documents/${documentId}`, {
    method: "DELETE",
    credentials: "include",
  });
  if (!response.ok && response.status !== 204) {
    return parseError(response);
  }
}
