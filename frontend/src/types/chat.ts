export type MessageRole = "system" | "user" | "assistant";

export interface ActiveToolStatus {
  name: string;
  label: string;
  state: "running" | "done";
}

export interface ChoiceOption {
  id: string;
  label: string;
  description?: string;
}

export interface ChoiceQuestion {
  id: string;
  question: string;
  options: ChoiceOption[];
  multiple: boolean;
  required: boolean;
}

export interface ChoiceSubmission {
  card_id: string;
  answers: Record<string, string[]>;
  summary_text: string;
}

export interface ChoiceCardData {
  card_id: string;
  title: string;
  questions: ChoiceQuestion[];
  fallback_text?: string;
  submission?: ChoiceSubmission | null;
}

export interface MessageMetadata {
  choice_card?: ChoiceCardData;
  choice_response?: ChoiceSubmission;
  quick_replies?: string[];
}

export interface AttachmentItem {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  status: "pending" | "processing" | "ready" | "error";
  error_message: string | null;
  created_at: string;
}

export interface PendingAttachment {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  previewUrl?: string;
}

export interface ChatMessageItem {
  id: string;
  role: MessageRole;
  content: string;
  attachment_ids: string[];
  attachments?: PendingAttachment[];
  tokens_used: number | null;
  metadata?: MessageMetadata;
  created_at: string;
  thinking?: string;
  toolSteps?: ActiveToolStatus[];
  isStreaming?: boolean;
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

export type StreamEventType =
  | "status"
  | "thinking"
  | "tool_call"
  | "tool_result"
  | "choice_card"
  | "quick_replies"
  | "token"
  | "done"
  | "error";

export interface StreamEvent {
  type: StreamEventType;
  content: string;
  metadata: Record<string, unknown>;
}

export interface SendMessagePayload {
  content: string;
  session_id?: string | null;
  attachment_ids: string[];
  choice_response?: ChoiceSubmission | null;
}
