import { ArrowUp, FileText, Loader2, Paperclip, Square, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useRef, useState } from "react";
import type { PendingAttachment } from "../types/chat";

interface ChatInputProps {
  pendingAttachments: PendingAttachment[];
  isStreaming: boolean;
  isUploading: boolean;
  onAttachFiles: (files: FileList | File[]) => void;
  onRemoveAttachment: (id: string) => void;
  onSend: (text: string) => void;
  onStop: () => void;
}

const ACCEPTED_FILE_TYPES =
  ".txt,.md,.csv,.json,.pdf,.docx,.png,.jpg,.jpeg,.webp";

export function ChatInput({
  pendingAttachments,
  isStreaming,
  isUploading,
  onAttachFiles,
  onRemoveAttachment,
  onSend,
  onStop,
}: ChatInputProps) {
  const [text, setText] = useState("");
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const canSend =
    !isUploading && (text.trim().length > 0 || pendingAttachments.length > 0);

  const handleSubmit = () => {
    if (!canSend || isStreaming) return;
    onSend(text);
    setText("");
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleInput = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setText(e.target.value);
    e.target.style.height = "auto";
    e.target.style.height = `${Math.min(e.target.scrollHeight, 180)}px`;
  };

  return (
    <div className="px-4 md:px-8 pb-4 pt-2">
      <div className="max-w-3xl mx-auto">
        <div className="apple-glass rounded-3xl p-2.5 transition-shadow focus-within:ring-2 focus-within:ring-blue-500/30">
          <AnimatePresence initial={false}>
            {pendingAttachments.length > 0 && (
              <motion.div
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={{ opacity: 0, height: 0 }}
                className="flex flex-wrap gap-2 px-2 pt-1 pb-2.5"
              >
                {pendingAttachments.map((att) => (
                  <motion.div
                    key={att.id}
                    initial={{ opacity: 0, scale: 0.9 }}
                    animate={{ opacity: 1, scale: 1 }}
                    exit={{ opacity: 0, scale: 0.85 }}
                    transition={{ type: "spring", stiffness: 420, damping: 30 }}
                    className="relative group inline-flex items-center gap-2 pl-2 pr-7 py-1.5 rounded-2xl bg-black/5 dark:bg-white/10 text-xs"
                  >
                    {att.previewUrl ? (
                      <img
                        src={att.previewUrl}
                        alt={att.filename}
                        className="w-7 h-7 rounded-lg object-cover shrink-0"
                      />
                    ) : (
                      <FileText className="w-4 h-4 text-blue-500 shrink-0" />
                    )}
                    <span className="truncate max-w-40 font-medium">
                      {att.filename}
                    </span>
                    <button
                      type="button"
                      onClick={() => onRemoveAttachment(att.id)}
                      aria-label="Удалить вложение"
                      className="absolute right-1.5 p-1 rounded-full hover:bg-black/10 dark:hover:bg-white/15 transition-colors cursor-pointer"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </motion.div>
                ))}
              </motion.div>
            )}
          </AnimatePresence>

          <div className="flex items-end gap-2">
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept={ACCEPTED_FILE_TYPES}
              onChange={(e) => {
                if (e.target.files) {
                  onAttachFiles(e.target.files);
                  e.target.value = "";
                }
              }}
              className="hidden"
            />

            <button
              type="button"
              disabled={isUploading || isStreaming}
              onClick={() => fileInputRef.current?.click()}
              title="Прикрепить документ или изображение"
              className="p-2.5 rounded-full text-neutral-500 hover:text-neutral-800 dark:hover:text-neutral-200 hover:bg-black/5 dark:hover:bg-white/10 disabled:opacity-40 transition-colors cursor-pointer shrink-0"
            >
              {isUploading ? (
                <Loader2 className="w-5 h-5 animate-spin text-blue-500" />
              ) : (
                <Paperclip className="w-5 h-5" />
              )}
            </button>

            <textarea
              ref={textareaRef}
              rows={1}
              value={text}
              onChange={handleInput}
              onKeyDown={handleKeyDown}
              placeholder="Спросите что-нибудь или прикрепите файл…"
              className="flex-1 resize-none bg-transparent py-2 text-[15px] leading-relaxed outline-none placeholder:text-neutral-400 max-h-45"
            />

            {isStreaming ? (
              <motion.button
                type="button"
                whileTap={{ scale: 0.92 }}
                onClick={onStop}
                title="Остановить генерацию"
                className="p-2.5 rounded-full bg-neutral-900 dark:bg-white text-white dark:text-neutral-900 shadow-sm cursor-pointer shrink-0"
              >
                <Square className="w-4 h-4 fill-current" />
              </motion.button>
            ) : (
              <motion.button
                type="button"
                whileTap={{ scale: 0.92 }}
                disabled={!canSend}
                onClick={handleSubmit}
                title="Отправить сообщение"
                className="p-2.5 rounded-full bg-blue-600 text-white disabled:opacity-35 hover:bg-blue-500 transition-colors shadow-sm cursor-pointer shrink-0"
              >
                <ArrowUp className="w-4 h-4 stroke-[2.5]" />
              </motion.button>
            )}
          </div>
        </div>

        <p className="text-[11px] text-center text-neutral-400 mt-2">
          Ответы формирует Qwen 3.6. Проверяйте важные факты в исходных
          документах.
        </p>
      </div>
    </div>
  );
}
