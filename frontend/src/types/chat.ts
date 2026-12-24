export type Role = "system" | "user" | "assistant";

export type AttachmentStatus = "pending" | "ready" | "failed";

export interface AttachmentItem {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  status: AttachmentStatus;
  error_message: string | null;
  created_at: string;
}

export interface PendingAttachment extends AttachmentItem {
  previewUrl?: string;
}

export interface ActiveToolStatus {
  name: string;
  label: string;
  state: "running" | "completed";
}

export interface ChatMessageItem {
  id: string;
  role: Role;
  content: string;
  thinking?: string;
  toolSteps?: ActiveToolStatus[];
  attachment_ids: string[];
  tokens_used: number | null;
  created_at: string;
  attachments?: PendingAttachment[];
}

export interface SessionSummary {
  id: string;
  title: string;
  created_at: string;
}

export interface SessionDetail {
  id: string;
  title: string;
  attachment_ids: string[];
  messages: ChatMessageItem[];
  created_at: string;
}

export interface SendMessagePayload {
  content: string;
  session_id: string | null;
  attachment_ids: string[];
}

export type StreamEvent =
  | {
      type: "status";
      content: string;
      metadata: { session_id?: string; title?: string; [key: string]: unknown };
    }
  | {
      type: "thinking";
      content: string;
      metadata: Record<string, unknown>;
    }
  | {
      type: "token";
      content: string;
      metadata: Record<string, unknown>;
    }
  | {
      type: "tool_call";
      content: string;
      metadata: { input?: unknown; [key: string]: unknown };
    }
  | {
      type: "tool_result";
      content: string;
      metadata: Record<string, unknown>;
    }
  | {
      type: "done";
      content: string;
      metadata: { tokens_used?: number | null; [key: string]: unknown };
    }
  | {
      type: "error";
      content: string;
      metadata: Record<string, unknown>;
    };
