import {
  AlertCircle,
  ChevronDown,
  Cpu,
  FileText,
  FolderOpen,
  Image as ImageIcon,
  PanelLeftOpen,
  UploadCloud,
  X,
} from "lucide-react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  fetchAuthState,
  loginWithSed,
  logoutFromSed,
} from "./api/auth";
import { ChatInput } from "./components/ChatInput";
import { KnowledgeStudio } from "./components/KnowledgeStudio";
import { MessageList } from "./components/MessageList";
import { ProfileModal } from "./components/ProfileModal";
import { SettingsModal } from "./components/SettingsModal";
import { type AppTab, Sidebar } from "./components/Sidebar";
import { useChat } from "./hooks/useChat";
import type { AuthState } from "./types/auth";

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} Б`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} КБ`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} МБ`;
}

function formatFilesCountLabel(count: number): string {
  if (count % 10 === 1 && count % 100 !== 11) return `${count} файл`;
  if ([2, 3, 4].includes(count % 10) && ![12, 13, 14].includes(count % 100)) {
    return `${count} файла`;
  }
  return `${count} файлов`;
}

export function App() {
  const {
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
    clearError,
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
  } = useChat();

  const [activeTab, setActiveTab] = useState<AppTab>("chat");
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [isDraggingOver, setIsDraggingOver] = useState(false);
  const [isFilesPopoverOpen, setIsFilesPopoverOpen] = useState(false);

  const [authState, setAuthState] = useState<AuthState>({
    authenticated: false,
    user: null,
    sed_base_url: "http://127.0.0.1:8098",
  });
  const [isProfileModalOpen, setIsProfileModalOpen] = useState(false);
  const [isSettingsModalOpen, setIsSettingsModalOpen] = useState(false);

  const popoverRef = useRef<HTMLDivElement | null>(null);
  const activeSession = sessions.find((s) => s.id === activeSessionId);

  const refreshAuth = useCallback(async () => {
    try {
      const state = await fetchAuthState();
      setAuthState(state);
    } catch {
      // Остаёмся в гостевом режиме, если проверка недоступна
    }
  }, []);

  useEffect(() => {
    void refreshAuth();
  }, [refreshAuth]);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        popoverRef.current &&
        !popoverRef.current.contains(event.target as Node)
      ) {
        setIsFilesPopoverOpen(false);
      }
    };
    if (isFilesPopoverOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [isFilesPopoverOpen]);

  const handleLogin = async (login: string, password: string) => {
    const newState = await loginWithSed(login, password);
    setAuthState(newState);
    startNewChat();
    await loadSessions();
  };

  const handleLogout = async () => {
    await logoutFromSed();
    setAuthState((prev) => ({
      ...prev,
      authenticated: false,
      user: null,
    }));
    startNewChat();
    await loadSessions();
  };

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (activeTab === "chat" && !isDraggingOver) {
      setIsDraggingOver(true);
    }
  };

  const handleDragLeave = (e: React.DragEvent<HTMLDivElement>) => {
    if (e.currentTarget.contains(e.relatedTarget as Node | null)) {
      return;
    }
    setIsDraggingOver(false);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDraggingOver(false);
    if (
      activeTab === "chat" &&
      e.dataTransfer.files &&
      e.dataTransfer.files.length > 0
    ) {
      void attachFiles(e.dataTransfer.files);
    }
  };

  return (
    <MotionConfig reducedMotion="user">
      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className="relative h-full w-full flex overflow-hidden"
      >
        <Sidebar
          activeTab={activeTab}
          onChangeTab={setActiveTab}
          sessions={sessions}
          activeSessionId={activeSessionId}
          isOpen={isSidebarOpen}
          authState={authState}
          onToggle={() => setIsSidebarOpen((prev) => !prev)}
          onSelectSession={(id) => {
            setIsFilesPopoverOpen(false);
            void selectSession(id);
          }}
          onNewChat={() => {
            setIsFilesPopoverOpen(false);
            startNewChat();
          }}
          onDeleteSession={(id) => void removeSession(id)}
          onOpenProfile={() => setIsProfileModalOpen(true)}
          onOpenSettings={() => setIsSettingsModalOpen(true)}
        />

        <main className="flex-1 h-full flex flex-col min-w-0 relative">
          <header className="h-14 px-4 md:px-6 flex items-center justify-between border-b border-black/5 dark:border-white/10 backdrop-blur-md bg-white/40 dark:bg-black/20 shrink-0 z-30">
            <div className="flex items-center gap-2.5 min-w-0">
              {!isSidebarOpen && (
                <button
                  type="button"
                  onClick={() => setIsSidebarOpen(true)}
                  title="Открыть боковую панель"
                  className="p-2 rounded-xl text-neutral-500 hover:text-neutral-800 dark:hover:text-neutral-200 hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer"
                >
                  <PanelLeftOpen className="w-4 h-4" />
                </button>
              )}
              <h2 className="text-sm font-semibold truncate">
                {activeTab === "knowledge"
                  ? "Корпоративная база знаний"
                  : activeSession
                    ? activeSession.title
                    : "GenChat"}
              </h2>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              {activeTab === "chat" && (
                <AnimatePresence>
                  {sessionAttachments.length > 0 && (
                    <div ref={popoverRef} className="relative">
                      <motion.button
                        type="button"
                        initial={{ opacity: 0, scale: 0.92 }}
                        animate={{ opacity: 1, scale: 1 }}
                        exit={{ opacity: 0, scale: 0.92 }}
                        transition={{
                          type: "spring",
                          stiffness: 420,
                          damping: 30,
                        }}
                        onClick={() => setIsFilesPopoverOpen((prev) => !prev)}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-blue-500/12 text-blue-600 dark:text-blue-400 border border-blue-500/20 hover:bg-blue-500/18 transition-colors cursor-pointer"
                      >
                        <FolderOpen className="w-3.5 h-3.5 shrink-0" />
                        <span>
                          В контексте:{" "}
                          {formatFilesCountLabel(sessionAttachments.length)}
                        </span>
                        <ChevronDown
                          className={`w-3 h-3 transition-transform ${
                            isFilesPopoverOpen ? "rotate-180" : ""
                          }`}
                        />
                      </motion.button>

                      <AnimatePresence>
                        {isFilesPopoverOpen && (
                          <motion.div
                            initial={{ opacity: 0, y: 6, scale: 0.96 }}
                            animate={{ opacity: 1, y: 0, scale: 1 }}
                            exit={{ opacity: 0, y: 6, scale: 0.96 }}
                            transition={{
                              type: "spring",
                              stiffness: 420,
                              damping: 32,
                            }}
                            className="absolute right-0 mt-2 w-72 bg-white/95 dark:bg-neutral-900/95 backdrop-blur-xl border border-black/10 dark:border-white/12 shadow-xl rounded-2xl p-3 z-50"
                          >
                            <p className="text-[11px] font-semibold uppercase tracking-wider text-neutral-400 px-1.5 pb-2">
                              Документы в памяти диалога
                            </p>
                            <div className="space-y-1.5 max-h-60 overflow-y-auto">
                              {sessionAttachments.map((att) => (
                                <div
                                  key={att.id}
                                  className="flex items-center gap-2.5 px-2 py-1.5 rounded-xl bg-black/4 dark:bg-white/6 text-xs"
                                >
                                  {att.content_type.startsWith("image/") ? (
                                    <ImageIcon className="w-4 h-4 text-blue-500 shrink-0" />
                                  ) : (
                                    <FileText className="w-4 h-4 text-blue-500 shrink-0" />
                                  )}
                                  <div className="min-w-0 flex-1">
                                  <p className="font-medium truncate">
                                      {att.filename}
                                    </p>
                                    <p className="text-[11px] text-neutral-400">
                                      {formatFileSize(att.size_bytes)}
                                    </p>

                                  </div>
                                </div>
                              ))}
                            </div>
                          </motion.div>
                        )}
                      </AnimatePresence>
                    </div>
                  )}
                </AnimatePresence>
              )}

              <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-black/5 dark:bg-white/10 text-neutral-600 dark:text-neutral-300">
                <Cpu className="w-3.5 h-3.5 text-blue-500" />
                <span>Qwen 3.6 · Vision</span>
              </div>
            </div>
          </header>

          {activeTab === "knowledge" ? (
            <KnowledgeStudio />
          ) : (
            <>
              <AnimatePresence>
                {error && (
                  <motion.div
                    initial={{ opacity: 0, y: -12 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -12 }}
                    transition={{
                      type: "spring",
                      stiffness: 420,
                      damping: 32,
                    }}
                    className="mx-4 md:mx-8 mt-3 px-4 py-2.5 rounded-2xl bg-red-500/12 border border-red-500/25 text-red-700 dark:text-red-300 text-xs flex items-center justify-between gap-3"
                  >
                    <div className="flex items-center gap-2">
                      <AlertCircle className="w-4 h-4 shrink-0" />
                      <span>{error}</span>
                    </div>
                    <button
                      type="button"
                      onClick={clearError}
                      className="p-1 rounded-lg hover:bg-red-500/15 cursor-pointer"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </motion.div>
                )}
              </AnimatePresence>

              <MessageList
                messages={messages}
                isStreaming={isStreaming}
                isLoadingSession={isLoadingSession}
                activeTools={activeTools}
                onRegenerate={() => void regenerateLastResponse()}
                onSelectPrompt={(prompt) => void sendMessage(prompt)}
                onSubmitChoice={(submission) =>
                  void submitChoiceResponse(submission)
                }
              />

              <ChatInput
                pendingAttachments={pendingAttachments}
                isStreaming={isStreaming}
                isUploading={isUploading}
                onAttachFiles={(files) => void attachFiles(files)}
                onRemoveAttachment={removePendingAttachment}
                onSend={(text) => void sendMessage(text)}
                onStop={stopGeneration}
              />
            </>
          )}
        </main>

        <ProfileModal
          isOpen={isProfileModalOpen}
          authState={authState}
          onClose={() => setIsProfileModalOpen(false)}
          onLogin={handleLogin}
          onLogout={handleLogout}
        />

        <SettingsModal
          isOpen={isSettingsModalOpen}
          sedBaseUrl={authState.sed_base_url}
          onClose={() => setIsSettingsModalOpen(false)}
        />

        <AnimatePresence>
          {isDraggingOver && activeTab === "chat" && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="absolute inset-0 z-50 bg-blue-500/10 backdrop-blur-md flex items-center justify-center p-6 pointer-events-none"
            >
              <motion.div
                initial={{ scale: 0.94 }}
                animate={{ scale: 1 }}
                exit={{ scale: 0.94 }}
                transition={{ type: "spring", stiffness: 400, damping: 30 }}
                className="apple-glass px-8 py-7 rounded-3xl flex flex-col items-center text-center max-w-sm"
              >
                <UploadCloud className="w-10 h-10 text-blue-500 mb-3" />
                <p className="text-base font-semibold">
                  Отпустите файл для загрузки
                </p>
                <p className="text-xs text-neutral-500 mt-1">
                  Поддерживаются PDF, DOCX, TXT, CSV, JSON и изображения
                </p>
              </motion.div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </MotionConfig>
  );
}

export default App;
