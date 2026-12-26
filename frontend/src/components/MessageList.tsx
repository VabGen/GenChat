import {
  Check,
  Copy,
  FileDown,
  FileText,
  Image as ImageIcon,
  Loader2,
  RotateCcw,
  Sparkles,
} from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { exportMessageToDocx } from "../api/client";
import type {
  ActiveToolStatus,
  ChatMessageItem,
  ChoiceSubmission,
} from "../types/chat";
import { ChoiceCardWidget } from "./ChoiceCardWidget";
import { ThinkingAccordion } from "./ThinkingAccordion";

interface MessageListProps {
  messages: ChatMessageItem[];
  isStreaming: boolean;
  isLoadingSession: boolean;
  activeTools: ActiveToolStatus[];
  onRegenerate: () => void;
  onSelectPrompt: (prompt: string) => void;
  onSubmitChoice: (submission: ChoiceSubmission) => void;
}

const STARTER_PROMPTS = [
  "Проанализируй прикреплённый документ и выдели ключевые тезисы",
  "Распознай текст и данные со скриншота или фотографии",
  "Сравни условия и составь структурированную таблицу",
];

const MARKDOWN_COMPONENTS: Components = {
  h1: ({ children }) => (
    <h1 className="text-xl font-semibold tracking-tight mt-6 mb-3 first:mt-0 text-neutral-900 dark:text-neutral-50">
      {children}
    </h1>
  ),
  h2: ({ children }) => (
    <h2 className="text-lg font-semibold tracking-tight mt-5 mb-2.5 first:mt-0 text-neutral-900 dark:text-neutral-50">
      {children}
    </h2>
  ),
  h3: ({ children }) => (
    <h3 className="text-base font-semibold mt-4 mb-2 first:mt-0 text-neutral-900 dark:text-neutral-100">
      {children}
    </h3>
  ),
  p: ({ children }) => (
    <p className="text-[15px] leading-7 mb-3.5 last:mb-0 text-neutral-800 dark:text-neutral-200">
      {children}
    </p>
  ),
  ul: ({ children }) => (
    <ul className="list-disc pl-5 mb-4 space-y-1.5 text-[15px] leading-7 text-neutral-800 dark:text-neutral-200">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="list-decimal pl-5 mb-4 space-y-1.5 text-[15px] leading-7 text-neutral-800 dark:text-neutral-200">
      {children}
    </ol>
  ),
  li: ({ children }) => <li className="pl-1">{children}</li>,
  strong: ({ children }) => (
    <strong className="font-semibold text-neutral-950 dark:text-white">
      {children}
    </strong>
  ),
  blockquote: ({ children }) => (
    <blockquote className="border-l-3 border-blue-500/50 pl-4 py-0.5 my-3.5 italic text-neutral-600 dark:text-neutral-300 bg-black/3 dark:bg-white/4 rounded-r-xl">
      {children}
    </blockquote>
  ),
  code: ({ className, children }) => {
    const isBlock = Boolean(className);
    if (!isBlock) {
      return (
        <code className="px-1.5 py-0.5 rounded-md text-[13px] font-mono bg-black/6 dark:bg-white/10 text-neutral-900 dark:text-neutral-100">
          {children}
        </code>
      );
    }
    return (
      <code className="block p-3.5 rounded-2xl text-[13px] font-mono overflow-x-auto bg-neutral-900 text-neutral-100 my-3">
        {children}
      </code>
    );
  },
  table: ({ children }) => (
    <div className="my-4 overflow-x-auto rounded-2xl border border-black/10 dark:border-white/12">
      <table className="w-full text-left border-collapse text-sm">
        {children}
      </table>
    </div>
  ),
  thead: ({ children }) => (
    <thead className="bg-black/4 dark:bg-white/6 font-semibold text-neutral-900 dark:text-neutral-100">
      {children}
    </thead>
  ),
  th: ({ children }) => (
    <th className="px-3.5 py-2.5 border-b border-black/10 dark:border-white/10">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="px-3.5 py-2.5 border-b border-black/5 dark:border-white/5 align-top">
      {children}
    </td>
  ),
  a: ({ href, children }) => (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1.5 px-3 py-1 rounded-xl text-xs font-medium bg-blue-500/12 text-blue-600 dark:text-blue-400 hover:bg-blue-500/20 underline-offset-2 transition-colors"
    >
      {children}
    </a>
  ),
};

export function MessageList({
  messages,
  isStreaming,
  isLoadingSession,
  activeTools,
  onRegenerate,
  onSelectPrompt,
  onSubmitChoice,
}: MessageListProps) {
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [exportingId, setExportingId] = useState<string | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, activeTools]);

  const handleCopy = async (id: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1800);
  };

  const handleExportDocx = async (id: string, content: string) => {
    if (exportingId) return;
    setExportingId(id);
    try {
      await exportMessageToDocx(content, "Документ_GenChat.docx");
    } catch (err) {
      console.error("Ошибка при экспорте в Word (.docx):", err);
    } finally {
      setExportingId(null);
    }
  };

  if (isLoadingSession) {
    return (
      <div className="flex-1 flex items-center justify-center text-sm text-neutral-500">
        Загружаю историю диалога…
      </div>
    );
  }

  if (messages.length === 0) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center px-6 text-center">
        <motion.div
          initial={{ opacity: 0, scale: 0.94 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ type: "spring", stiffness: 360, damping: 28 }}
          className="max-w-xl w-full"
        >
          <div className="w-12 h-12 mx-auto mb-4 rounded-2xl apple-glass flex items-center justify-center text-blue-500">
            <Sparkles className="w-6 h-6" />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight mb-2">
            Чем помочь сегодня?
          </h1>
          <p className="text-sm text-neutral-500 dark:text-neutral-400 mb-6">
            Задайте вопрос или прикрепите PDF, DOCX, таблицу или изображение для
            анализа.
          </p>
          <div className="grid gap-2.5 text-left">
            {STARTER_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => onSelectPrompt(prompt)}
                className="apple-glass px-4 py-3 rounded-2xl text-sm text-neutral-700 dark:text-neutral-200 hover:scale-[1.01] active:scale-[0.99] transition-transform cursor-pointer"
              >
                {prompt}
              </button>
            ))}
          </div>
        </motion.div>
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto px-4 md:px-8 py-6">
      <div className="max-w-3xl mx-auto space-y-7">
        {messages.map((msg, index) => {
          const isUser = msg.role === "user";
          const isLastAssistant = !isUser && index === messages.length - 1;
          const isMsgStreaming = isLastAssistant && isStreaming;
          const choiceCard = msg.metadata?.choice_card;
          const quickReplies = msg.metadata?.quick_replies ?? [];

          if (isUser) {
            return (
              <motion.div
                key={msg.id}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ type: "spring", stiffness: 380, damping: 32 }}
                className="flex justify-end"
              >
                <div className="max-w-[82%] rounded-3xl rounded-br-lg px-4 py-3 bg-blue-600 text-white shadow-sm">
                  {msg.attachments && msg.attachments.length > 0 && (
                    <div className="flex flex-wrap gap-2 mb-2">
                      {msg.attachments.map((att) => (
                        <div
                          key={att.id}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl text-xs bg-white/15 text-white"
                        >
                          {att.content_type.startsWith("image/") ? (
                            <ImageIcon className="w-3.5 h-3.5 shrink-0" />
                          ) : (
                            <FileText className="w-3.5 h-3.5 shrink-0" />
                          )}
                          <span className="truncate max-w-45">
                            {att.filename}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                  <p className="text-[15px] leading-relaxed whitespace-pre-wrap">
                    {msg.content}
                  </p>
                </div>
              </motion.div>
            );
          }

          return (
            <motion.div
              key={msg.id}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ type: "spring", stiffness: 380, damping: 32 }}
              className="w-full"
            >
              <ThinkingAccordion
                thinking={msg.thinking}
                toolSteps={
                  msg.toolSteps && msg.toolSteps.length > 0
                    ? msg.toolSteps
                    : isMsgStreaming
                      ? activeTools
                      : undefined
                }
                isStreaming={isMsgStreaming}
                hasFinalContent={
                  msg.content.trim().length > 0 || Boolean(choiceCard)
                }
              />

              <div>
                {msg.content ? (
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={MARKDOWN_COMPONENTS}
                  >
                    {msg.content}
                  </ReactMarkdown>
                ) : (
                  isMsgStreaming &&
                  !choiceCard && (
                    <span className="inline-block w-2 h-4 bg-blue-500 rounded-full animate-pulse" />
                  )
                )}
              </div>

              {choiceCard && (
                <ChoiceCardWidget
                  card={choiceCard}
                  disabled={isStreaming}
                  onSubmit={onSubmitChoice}
                />
              )}

              {isLastAssistant &&
                !isMsgStreaming &&
                quickReplies.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {quickReplies.slice(0, 5).map((chip) => (
                      <button
                        key={chip}
                        type="button"
                        disabled={isStreaming}
                        onClick={() => onSelectPrompt(chip)}
                        className="h-9 px-3.5 rounded-full text-xs font-medium bg-black/4 dark:bg-white/7 text-neutral-700 dark:text-neutral-200 border border-black/8 dark:border-white/10 hover:border-blue-500/45 hover:bg-blue-500/10 hover:text-blue-600 dark:hover:text-blue-400 active:scale-[0.98] transition-all cursor-pointer"
                      >
                        {chip}
                      </button>
                    ))}
                  </div>
                )}

              {msg.content && !isMsgStreaming && (
                <div className="mt-3 pt-2 border-t border-black/5 dark:border-white/8 flex items-center justify-between text-xs text-neutral-400">
                  <div className="flex items-center gap-3">
                    <button
                      type="button"
                      onClick={() => void handleCopy(msg.id, msg.content)}
                      className="inline-flex items-center gap-1 hover:text-neutral-700 dark:hover:text-neutral-200 transition-colors cursor-pointer"
                    >
                      {copiedId === msg.id ? (
                        <>
                          <Check className="w-3.5 h-3.5 text-emerald-500" />
                          <span>Скопировано</span>
                        </>
                      ) : (
                        <>
                          <Copy className="w-3.5 h-3.5" />
                          <span>Копировать</span>
                        </>
                      )}
                    </button>

                    <button
                      type="button"
                      disabled={exportingId === msg.id}
                      onClick={() => void handleExportDocx(msg.id, msg.content)}
                      title="Скачать чистовой документ Word (.docx) по правилам стиля из Базы Знаний"
                      className="inline-flex items-center gap-1 hover:text-blue-600 dark:hover:text-blue-400 disabled:opacity-50 transition-colors cursor-pointer"
                    >
                      {exportingId === msg.id ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <FileDown className="w-3.5 h-3.5" />
                      )}
                      <span>Word (.docx)</span>
                    </button>

                    {isLastAssistant && (
                      <button
                        type="button"
                        onClick={onRegenerate}
                        className="inline-flex items-center gap-1 hover:text-neutral-700 dark:hover:text-neutral-200 transition-colors cursor-pointer"
                      >
                        <RotateCcw className="w-3.5 h-3.5" />
                        <span>Повторить</span>
                      </button>
                    )}
                  </div>
                  {msg.tokens_used !== null && (
                    <span>{msg.tokens_used} токенов</span>
                  )}
                </div>
              )}
            </motion.div>
          );
        })}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
