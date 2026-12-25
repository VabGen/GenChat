import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  deleteSession as apiDeleteSession,
  fetchAttachmentMeta,
  fetchSessionDetail,
  fetchSessions,
  uploadAttachment,
} from "../api/client";
import { streamChatCompletion } from "../api/stream";
import type {
  ActiveToolStatus,
  ChatMessageItem,
  PendingAttachment,
  SessionSummary,
} from "../types/chat";

function mapToolNameToLabel(toolName: string): string {
  switch (toolName) {
    case "read_full_document":
      return "Изучаю полное содержание прикреплённых документов";
    case "search_knowledge_base":
      return "Анализирую факты, связи и правила в документах";
    case "read_file":
    case "grep":
      return "Проверяю детали текста в документах";
    case "ls":
    case "glob":
      return "Проверяю состав вложений";
    case "search_corporate_knowledge":
      return "Ищу нормы и инструкции в Базе Знаний";
    case "prepare_correspondence_reply":
      return "Подбираю нормативную базу и образцы стиля писем";
    case "create_word_document":
      return "Формирую файл Word (.docx) по стандартам оформления";
    case "checkStock":
      return "Проверяю остатки и данные в СЭД";
    default:
      return `Обращаюсь к системе СЭД (${toolName})`;
  }
}

export function useChat() {
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [sessionAttachments, setSessionAttachments] = useState<
    PendingAttachment[]
  >([]);
  const [pendingAttachments, setPendingAttachments] = useState<
    PendingAttachment[]
  >([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isLoadingSession, setIsLoadingSession] = useState(false);
  const [activeTools, setActiveTools] = useState<ActiveToolStatus[]>([]);
  const [error, setError] = useState<string | null>(null);

  const abortControllerRef = useRef<AbortController | null>(null);

  const loadSessions = useCallback(async () => {
    try {
      const list = await fetchSessions();
      setSessions(list);
    } catch (err) {
      console.error("Не удалось загрузить список диалогов:", err);
    }
  }, []);

  useEffect(() => {
    void loadSessions();
  }, [loadSessions]);

  const selectSession = useCallback(async (sessionId: string) => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }

    setIsLoadingSession(true);
    setError(null);
    setActiveTools([]);

    try {
      const detail = await fetchSessionDetail(sessionId);
      setActiveSessionId(detail.id);

      const allIds = Array.from(
        new Set([
          ...detail.attachment_ids,
          ...detail.messages.flatMap((m) => m.attachment_ids),
        ]),
      );
      const attachmentMap = new Map<string, PendingAttachment>();

      await Promise.all(
        allIds.map(async (attId) => {
          try {
            const meta = await fetchAttachmentMeta(attId);
            attachmentMap.set(attId, meta);
          } catch {
            // Пропускаем удалённый файл
          }
        }),
      );

      setSessionAttachments(
        detail.attachment_ids
          .map((id) => attachmentMap.get(id))
          .filter((item): item is PendingAttachment => Boolean(item)),
      );

      const enrichedMessages: ChatMessageItem[] = detail.messages.map(
        (msg) => ({
          ...msg,
          attachments: msg.attachment_ids
            .map((id) => attachmentMap.get(id))
            .filter((item): item is PendingAttachment => Boolean(item)),
        }),
      );

      setMessages(enrichedMessages);
    } catch (err) {
      const message =
        err instanceof ApiError
          ? err.message
          : "Не удалось загрузить историю диалога.";
      setError(message);
    } finally {
      setIsLoadingSession(false);
    }
  }, []);

  const startNewChat = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setActiveSessionId(null);
    setMessages([]);
    setSessionAttachments([]);
    setActiveTools([]);
    setError(null);
  }, []);

  const removeSession = useCallback(
    async (sessionId: string) => {
      try {
        await apiDeleteSession(sessionId);
        setSessions((prev) => prev.filter((item) => item.id !== sessionId));
        if (activeSessionId === sessionId) {
          startNewChat();
        }
      } catch (err) {
        const message =
          err instanceof ApiError ? err.message : "Не удалось удалить диалог.";
        setError(message);
      }
    },
    [activeSessionId, startNewChat],
  );

  const attachFiles = useCallback(async (files: FileList | File[]) => {
    const fileArray = Array.from(files);
    if (fileArray.length === 0) return;

    setIsUploading(true);
    setError(null);

    try {
      for (const file of fileArray) {
        const previewUrl = file.type.startsWith("image/")
          ? URL.createObjectURL(file)
          : undefined;

        const uploaded = await uploadAttachment(file);
        setPendingAttachments((prev) => [...prev, { ...uploaded, previewUrl }]);
      }
    } catch (err) {
      const message =
        err instanceof ApiError ? err.message : "Не удалось загрузить файл.";
      setError(message);
    } finally {
      setIsUploading(false);
    }
  }, []);

  const removePendingAttachment = useCallback((attachmentId: string) => {
    setPendingAttachments((prev) => {
      const target = prev.find((item) => item.id === attachmentId);
      if (target?.previewUrl) {
        URL.revokeObjectURL(target.previewUrl);
      }
      return prev.filter((item) => item.id !== attachmentId);
    });
  }, []);

  const stopGeneration = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsStreaming(false);
    setActiveTools([]);
  }, []);

  const sendMessage = useCallback(
    async (rawText: string, overrideAttachments?: PendingAttachment[]) => {
      const attachmentsToSend = overrideAttachments ?? pendingAttachments;
      const trimmed = rawText.trim();
      if ((!trimmed && attachmentsToSend.length === 0) || isStreaming) {
        return;
      }

      setError(null);
      setIsStreaming(true);
      setActiveTools([]);

      if (!overrideAttachments) {
        setPendingAttachments([]);
      }

      if (attachmentsToSend.length > 0) {
        setSessionAttachments((prev) => {
          const existingIds = new Set(prev.map((a) => a.id));
          const added = attachmentsToSend.filter((a) => !existingIds.has(a.id));
          return [...prev, ...added];
        });
      }

      const nowIso = new Date().toISOString();
      const userMessageId = `temp-user-${crypto.randomUUID()}`;
      const assistantMessageId = `temp-assistant-${crypto.randomUUID()}`;

      const optimisticUserMessage: ChatMessageItem = {
        id: userMessageId,
        role: "user",
        content: trimmed,
        attachment_ids: attachmentsToSend.map((a) => a.id),
        tokens_used: null,
        created_at: nowIso,
        attachments: attachmentsToSend,
      };

      const optimisticAssistantMessage: ChatMessageItem = {
        id: assistantMessageId,
        role: "assistant",
        content: "",
        attachment_ids: [],
        tokens_used: null,
        created_at: nowIso,
      };

      setMessages((prev) => [
        ...prev,
        optimisticUserMessage,
        optimisticAssistantMessage,
      ]);

      const controller = new AbortController();
      abortControllerRef.current = controller;

      let resolvedSessionId = activeSessionId;

      try {
        const stream = streamChatCompletion({
          payload: {
            content: trimmed,
            session_id: activeSessionId,
            attachment_ids: attachmentsToSend.map((a) => a.id),
          },
          signal: controller.signal,
        });

        for await (const event of stream) {
          if (event.type === "status" && event.content === "session_ready") {
            const newId = event.metadata.session_id;
            const newTitle =
              event.metadata.title ?? (trimmed.slice(0, 60) || "Новый диалог");
            if (typeof newId === "string" && newId !== resolvedSessionId) {
              resolvedSessionId = newId;
              setActiveSessionId(newId);
              setSessions((prev) => {
                if (prev.some((s) => s.id === newId)) return prev;
                return [
                  { id: newId, title: newTitle, created_at: nowIso },
                  ...prev,
                ];
              });
            }
          } else if (event.type === "thinking") {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMessageId
                  ? { ...msg, thinking: (msg.thinking ?? "") + event.content }
                  : msg,
              ),
            );
          } else if (event.type === "token") {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMessageId
                  ? { ...msg, content: msg.content + event.content }
                  : msg,
              ),
            );
          } else if (event.type === "tool_call") {
            const newStep: ActiveToolStatus = {
              name: event.content,
              label: mapToolNameToLabel(event.content),
              state: "running",
            };
            setActiveTools((prev) => [...prev, newStep]);
            setMessages((prev) =>
              prev.map((msg) => {
                if (msg.id !== assistantMessageId) return msg;
                // Если модель написала вводную фразу перед вызовом тула — переносим её в ход рассуждений
                const movedPrelude = msg.content.trim();
                const updatedThinking = movedPrelude
                  ? [msg.thinking, movedPrelude].filter(Boolean).join("\n\n")
                  : msg.thinking;
                return {
                  ...msg,
                  content: "",
                  thinking: updatedThinking,
                  toolSteps: [...(msg.toolSteps ?? []), newStep],
                };
              }),
            );
          } else if (event.type === "tool_result") {
            setActiveTools((prev) =>
              prev.map((t) =>
                t.name === event.content && t.state === "running"
                  ? { ...t, state: "completed" }
                  : t,
              ),
            );
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMessageId
                  ? {
                      ...msg,
                      toolSteps: (msg.toolSteps ?? []).map((t) =>
                        t.name === event.content && t.state === "running"
                          ? { ...t, state: "completed" }
                          : t,
                      ),
                    }
                  : msg,
              ),
            );
          } else if (event.type === "error") {
            setError(event.content);
          }
        }
      } catch (err) {
        if ((err as Error).name === "AbortError") {
          return;
        }
        const message =
          err instanceof ApiError
            ? err.message
            : "Произошла ошибка при получении ответа от модели.";
        setError(message);
      } finally {
        abortControllerRef.current = null;
        setIsStreaming(false);
        setActiveTools([]);
      }
    },
    [activeSessionId, isStreaming, pendingAttachments],
  );
  const regenerateLastResponse = useCallback(async () => {
    if (isStreaming || messages.length === 0) return;
    const lastUserIndex = [...messages].map((m) => m.role).lastIndexOf("user");
    if (lastUserIndex === -1) return;
    const lastUserMessage = messages[lastUserIndex];
    setMessages((prev) => prev.slice(0, lastUserIndex));
    await sendMessage(lastUserMessage.content, lastUserMessage.attachments);
  }, [isStreaming, messages, sendMessage]);
  return {
    sessions,
    activeSessionId,
    messages,
    sessionAttachments,
    pendingAttachments,
    isStreaming,
    isUploading,
    isLoadingSession,
    activeTools,
    error,
    clearError: () => setError(null),
    loadSessions,
    selectSession,
    startNewChat,
    removeSession,
    attachFiles,
    removePendingAttachment,
    sendMessage,
    stopGeneration,
    regenerateLastResponse,
  };
}
