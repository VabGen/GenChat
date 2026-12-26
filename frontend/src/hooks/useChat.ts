import { useCallback, useEffect, useRef, useState } from "react";
import {
  deleteSession,
  fetchSessionDetail,
  fetchSessions,
  uploadAttachment,
} from "../api/client";
import { streamChatCompletion } from "../api/stream";
import type {
  ActiveToolStatus,
  ChatMessageItem,
  ChoiceCardData,
  ChoiceSubmission,
  PendingAttachment,
  SessionSummary,
} from "../types/chat";

const TOOL_LABELS: Record<string, string> = {
  search_knowledge_base: "Поиск по файлам диалога",
  read_full_document: "Чтение документа целиком",
  search_corporate_knowledge: "Поиск по корпоративной Базе Знаний",
  prepare_correspondence_reply: "Подбор норм и образцов оформления",
  create_word_document: "Формирование файла Word (.docx)",
  present_choice_card: "Формирование карточки выбора",
  suggest_quick_replies: "Подготовка быстрых подсказок",
};

function formatToolLabel(name: string): string {
  return TOOL_LABELS[name] ?? `Инструмент СЭД: ${name}`;
}

function createTempId(prefix: string): string {
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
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
  const loadedAttachmentsCacheRef = useRef<Map<string, PendingAttachment>>(
    new Map(),
  );

  const loadSessions = useCallback(async () => {
    try {
      const list = await fetchSessions();
      setSessions(list);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Не удалось загрузить историю диалогов.",
      );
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
      setMessages(detail.messages);
      setPendingAttachments([]);

      const hydrated: PendingAttachment[] = detail.attachment_ids.map(
        (attId, index) =>
          loadedAttachmentsCacheRef.current.get(attId) ?? {
            id: attId,
            filename: `Документ сессии #${index + 1}`,
            content_type: "application/octet-stream",
            size_bytes: 0,
          },
      );
      setSessionAttachments(hydrated);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Не удалось загрузить выбранную сессию.",
      );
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
    setPendingAttachments([]);
    setActiveTools([]);
    setError(null);
  }, []);

  const removeSession = useCallback(
    async (sessionId: string) => {
      try {
        await deleteSession(sessionId);
        setSessions((prev) => prev.filter((item) => item.id !== sessionId));
        if (activeSessionId === sessionId) {
          startNewChat();
        }
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Не удалось удалить диалог.",
        );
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
        const item: PendingAttachment = {
          id: uploaded.id,
          filename: uploaded.filename,
          content_type: uploaded.content_type,
          size_bytes: uploaded.size_bytes,
          previewUrl,
        };
        loadedAttachmentsCacheRef.current.set(item.id, item);

        setPendingAttachments((prev) => [...prev, item]);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Ошибка при загрузке файла.",
      );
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

  const executeStreamTurn = useCallback(
    async (params: {
      text: string;
      choiceResponse?: ChoiceSubmission | null;
      overrideSessionId?: string | null;
      overrideAttachments?: PendingAttachment[];
    }) => {
      const trimmed = params.text.trim();
      const choiceResponse = params.choiceResponse ?? null;
      const attachmentsToUse = params.overrideAttachments ?? pendingAttachments;

      if (
        (!trimmed && attachmentsToUse.length === 0 && !choiceResponse) ||
        isStreaming
      ) {
        return;
      }

      setError(null);
      setIsStreaming(true);
      setActiveTools([]);

      const targetSessionId =
        params.overrideSessionId !== undefined
          ? params.overrideSessionId
          : activeSessionId;

      const userDisplayContent = choiceResponse
        ? choiceResponse.summary_text || trimmed || "Выбор подтверждён"
        : trimmed;

      const userMessage: ChatMessageItem = {
        id: createTempId("user"),
        role: "user",
        content: userDisplayContent,
        attachment_ids: attachmentsToUse.map((a) => a.id),
        tokens_used: null,
        metadata: choiceResponse ? { choice_response: choiceResponse } : {},
        created_at: new Date().toISOString(),
      };

      const assistantTempId = createTempId("assistant");
      const assistantPlaceholder: ChatMessageItem = {
        id: assistantTempId,
        role: "assistant",
        content: "",
        attachment_ids: [],
        tokens_used: null,
        metadata: {},
        created_at: new Date().toISOString(),
        thinking: "",
        toolSteps: [],
        isStreaming: true,
      };

      setMessages((prev) => [...prev, userMessage, assistantPlaceholder]);

      if (attachmentsToUse.length > 0) {
        setSessionAttachments((prev) => {
          const existingIds = new Set(prev.map((a) => a.id));
          const uniqueNew = attachmentsToUse.filter(
            (a) => !existingIds.has(a.id),
          );
          return [...prev, ...uniqueNew];
        });
      }

      if (!params.overrideAttachments) {
        setPendingAttachments([]);
      }

      const controller = new AbortController();
      abortControllerRef.current = controller;

      let resolvedSessionId = targetSessionId;

      try {
        const stream = streamChatCompletion({
          payload: {
            content: trimmed,
            session_id: targetSessionId,
            attachment_ids: attachmentsToUse.map((a) => a.id),
            choice_response: choiceResponse,
          },
          signal: controller.signal,
        });

        for await (const event of stream) {
          if (event.type === "status" && event.content === "session_ready") {
            const newId = event.metadata.session_id;
            const newTitle = event.metadata.title;
            if (typeof newId === "string") {
              resolvedSessionId = newId;
              setActiveSessionId(newId);
              if (!targetSessionId) {
                setSessions((prev) => [
                  {
                    id: newId,
                    title:
                      typeof newTitle === "string" ? newTitle : "Новый диалог",
                    created_at: new Date().toISOString(),
                  },
                  ...prev,
                ]);
              }
            }
          } else if (event.type === "thinking") {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantTempId
                  ? { ...msg, thinking: (msg.thinking ?? "") + event.content }
                  : msg,
              ),
            );
          } else if (event.type === "tool_call") {
            const toolName = event.content;
            const stepItem: ActiveToolStatus = {
              name: toolName,
              label: formatToolLabel(toolName),
              state: "running",
            };
            setActiveTools((prev) =>
              prev.some((t) => t.name === toolName && t.state === "running")
                ? prev
                : [...prev, stepItem],
            );
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantTempId
                  ? {
                      ...msg,
                      toolSteps: [...(msg.toolSteps ?? []), stepItem],
                    }
                  : msg,
              ),
            );
          } else if (event.type === "tool_result") {
            const toolName = event.content;
            setActiveTools((prev) =>
              prev.map((t) =>
                t.name === toolName ? { ...t, state: "done" } : t,
              ),
            );
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantTempId
                  ? {
                      ...msg,
                      toolSteps: (msg.toolSteps ?? []).map((t) =>
                        t.name === toolName ? { ...t, state: "done" } : t,
                      ),
                    }
                  : msg,
              ),
            );
          } else if (event.type === "choice_card") {
            const rawCard = event.metadata.card as ChoiceCardData | undefined;
            if (rawCard && typeof rawCard === "object") {
              setMessages((prev) =>
                prev.map((msg) =>
                  msg.id === assistantTempId
                    ? {
                        ...msg,
                        metadata: {
                          ...(msg.metadata ?? {}),
                          choice_card: rawCard,
                        },
                      }
                    : msg,
                ),
              );
            }
          } else if (event.type === "quick_replies") {
            const rawChips = event.metadata.chips;
            if (Array.isArray(rawChips)) {
              const chips = rawChips.filter(
                (item): item is string => typeof item === "string",
              );
              setMessages((prev) =>
                prev.map((msg) =>
                  msg.id === assistantTempId
                    ? {
                        ...msg,
                        metadata: {
                          ...(msg.metadata ?? {}),
                          quick_replies: chips,
                        },
                      }
                    : msg,
                ),
              );
            }
          } else if (event.type === "token") {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantTempId
                  ? { ...msg, content: msg.content + event.content }
                  : msg,
              ),
            );
          } else if (event.type === "done") {
            const rawTokens = event.metadata.tokens_used;
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantTempId
                  ? {
                      ...msg,
                      isStreaming: false,
                      tokens_used:
                        typeof rawTokens === "number" ? rawTokens : null,
                    }
                  : msg,
              ),
            );
          } else if (event.type === "error") {
            setError(event.content || "Ошибка генерации ответа.");
          }
        }
      } catch (err) {
        if ((err as Error).name !== "AbortError") {
          setError(
            err instanceof Error
              ? err.message
              : "Потеряно соединение с сервером при генерации ответа.",
          );
        }
      } finally {
        setIsStreaming(false);
        setActiveTools([]);
        abortControllerRef.current = null;
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantTempId ? { ...msg, isStreaming: false } : msg,
          ),
        );
        if (resolvedSessionId) {
          void loadSessions();
        }
      }
    },
    [activeSessionId, isStreaming, loadSessions, pendingAttachments],
  );

  const sendMessage = useCallback(
    async (text: string) => {
      await executeStreamTurn({ text });
    },
    [executeStreamTurn],
  );

  const submitChoiceResponse = useCallback(
    async (submission: ChoiceSubmission) => {
      if (isStreaming) return;

      // Мгновенно переводим карточку в Receipt State в интерфейсе
      setMessages((prev) =>
        prev.map((msg) => {
          const card = msg.metadata?.choice_card;
          if (!card || card.card_id !== submission.card_id) {
            return msg;
          }
          return {
            ...msg,
            metadata: {
              ...(msg.metadata ?? {}),
              choice_card: {
                ...card,
                submission,
              },
            },
          };
        }),
      );

      await executeStreamTurn({
        text: submission.summary_text,
        choiceResponse: submission,
      });
    },
    [executeStreamTurn, isStreaming],
  );

  const stopGeneration = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
      setIsStreaming(false);
      setActiveTools([]);
    }
  }, []);

  const regenerateLastResponse = useCallback(async () => {
    if (isStreaming || messages.length === 0) return;

    const lastUserIndex = [...messages].map((m) => m.role).lastIndexOf("user");
    if (lastUserIndex === -1) return;

    const lastUserMessage = messages[lastUserIndex];
    setMessages((prev) => prev.slice(0, lastUserIndex));

    const restoredAttachments: PendingAttachment[] =
      lastUserMessage.attachment_ids.map(
        (id, idx) =>
          loadedAttachmentsCacheRef.current.get(id) ?? {
            id,
            filename: `Файл #${idx + 1}`,
            content_type: "application/octet-stream",
            size_bytes: 0,
          },
      );

    await executeStreamTurn({
      text: lastUserMessage.content,
      choiceResponse: lastUserMessage.metadata?.choice_response ?? null,
      overrideAttachments: restoredAttachments,
    });
  }, [executeStreamTurn, isStreaming, messages]);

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
    submitChoiceResponse,
    stopGeneration,
    regenerateLastResponse,
  };
}
