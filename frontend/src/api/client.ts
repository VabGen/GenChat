import type {
  AttachmentItem,
  SessionDetail,
  SessionSummary,
} from "../types/chat";

export const API_BASE_URL = "/api/v1";

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function parseJsonResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = `Ошибка сервера (${response.status})`;
    let code: string | undefined;

    try {
      const errorBody = (await response.json()) as {
        detail?: string;
        code?: string;
      };
      if (typeof errorBody.detail === "string") {
        detail = errorBody.detail;
      }
      if (typeof errorBody.code === "string") {
        code = errorBody.code;
      }
    } catch {
      // Игнорируем ошибку парсинга, если сервер вернул не JSON
    }

    throw new ApiError(detail, response.status, code);
  }

  return (await response.json()) as T;
}

export async function uploadAttachment(file: File): Promise<AttachmentItem> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(`${API_BASE_URL}/attachments`, {
    method: "POST",
    credentials: "include",
    body: formData,
  });

  return parseJsonResponse<AttachmentItem>(response);
}

export async function fetchAttachmentMeta(
  attachmentId: string,
): Promise<AttachmentItem> {
  const response = await fetch(`${API_BASE_URL}/attachments/${attachmentId}`, {
    credentials: "include",
  });
  return parseJsonResponse<AttachmentItem>(response);
}

export async function fetchSessions(
  limit = 50,
  offset = 0,
): Promise<SessionSummary[]> {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  const response = await fetch(`${API_BASE_URL}/chat/sessions?${params}`, {
    credentials: "include",
  });
  return parseJsonResponse<SessionSummary[]>(response);
}

export async function fetchSessionDetail(
  sessionId: string,
): Promise<SessionDetail> {
  const response = await fetch(`${API_BASE_URL}/chat/sessions/${sessionId}`, {
    credentials: "include",
  });
  return parseJsonResponse<SessionDetail>(response);
}

export async function deleteSession(sessionId: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/chat/sessions/${sessionId}`, {
    method: "DELETE",
    credentials: "include",
  });

  if (!response.ok && response.status !== 204) {
    await parseJsonResponse<unknown>(response);
  }
}

export async function exportMessageToDocx(
  content: string,
  filename = "Ответ_на_обращение.docx",
): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/chat/export/docx`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content, filename }),
  });

  if (!response.ok) {
    throw new ApiError(
      "Не удалось сформировать файл Word (.docx).",
      response.status,
    );
  }

  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
