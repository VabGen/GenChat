import {
  Database,
  MessageSquare,
  PanelLeftClose,
  Plus,
  Trash2,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import type { SessionSummary } from "../types/chat";

export type AppTab = "chat" | "knowledge";

interface SidebarProps {
  activeTab: AppTab;
  onChangeTab: (tab: AppTab) => void;
  sessions: SessionSummary[];
  activeSessionId: string | null;
  isOpen: boolean;
  onToggle: () => void;
  onSelectSession: (sessionId: string) => void;
  onNewChat: () => void;
  onDeleteSession: (sessionId: string) => void;
}

export function Sidebar({
  activeTab,
  onChangeTab,
  sessions,
  activeSessionId,
  isOpen,
  onToggle,
  onSelectSession,
  onNewChat,
  onDeleteSession,
}: SidebarProps) {
  return (
    <AnimatePresence initial={false}>
      {isOpen && (
        <motion.aside
          initial={{ width: 0, opacity: 0 }}
          animate={{ width: 280, opacity: 1 }}
          exit={{ width: 0, opacity: 0 }}
          transition={{ type: "spring", stiffness: 360, damping: 34 }}
          className="h-full shrink-0 overflow-hidden border-r border-black/5 dark:border-white/10 apple-glass flex flex-col select-none"
        >
          <div className="p-3.5 space-y-2.5 border-b border-black/5 dark:border-white/10">
            <div className="flex items-center justify-between gap-2">
              <button
                type="button"
                onClick={() => {
                  onChangeTab("chat");
                  onNewChat();
                }}
                className="flex-1 flex items-center justify-center gap-2 px-3 py-2 rounded-xl bg-blue-600 text-white text-sm font-medium shadow-sm hover:bg-blue-700 active:scale-[0.98] transition-all cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                <span>Новый диалог</span>
              </button>

              <button
                type="button"
                onClick={onToggle}
                title="Свернуть боковую панель"
                className="p-2 rounded-xl text-neutral-500 hover:text-neutral-800 dark:hover:text-neutral-200 hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer"
              >
                <PanelLeftClose className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-black/5 dark:bg-white/8 text-xs font-medium">
              <button
                type="button"
                onClick={() => onChangeTab("chat")}
                className={`flex items-center justify-center gap-1.5 py-1.5 rounded-lg transition-all cursor-pointer ${
                  activeTab === "chat"
                    ? "bg-white dark:bg-neutral-800 text-neutral-900 dark:text-white shadow-xs"
                    : "text-neutral-500 hover:text-neutral-800 dark:hover:text-neutral-200"
                }`}
              >
                <MessageSquare className="w-3.5 h-3.5" />
                <span>Диалоги</span>
              </button>

              <button
                type="button"
                onClick={() => onChangeTab("knowledge")}
                className={`flex items-center justify-center gap-1.5 py-1.5 rounded-lg transition-all cursor-pointer ${
                  activeTab === "knowledge"
                    ? "bg-white dark:bg-neutral-800 text-neutral-900 dark:text-white shadow-xs"
                    : "text-neutral-500 hover:text-neutral-800 dark:hover:text-neutral-200"
                }`}
              >
                <Database className="w-3.5 h-3.5" />
                <span>База знаний</span>
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2.5 space-y-1">
            <p className="px-2.5 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-neutral-400">
              История диалогов
            </p>

            {sessions.length === 0 ? (
              <p className="px-2.5 py-6 text-xs text-neutral-400 text-center">
                Здесь появятся ваши диалоги
              </p>
            ) : (
              sessions.map((session) => {
                const isActive =
                  activeTab === "chat" && session.id === activeSessionId;
                return (
                  <div
                    key={session.id}
                    onClick={() => {
                      onChangeTab("chat");
                      onSelectSession(session.id);
                    }}
                    className={`group flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-sm cursor-pointer transition-colors ${
                      isActive
                        ? "bg-blue-500/15 text-blue-600 dark:text-blue-400 font-medium"
                        : "text-neutral-700 dark:text-neutral-300 hover:bg-black/5 dark:hover:bg-white/5"
                    }`}
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <MessageSquare className="w-4 h-4 shrink-0 opacity-70" />
                      <span className="truncate">{session.title}</span>
                    </div>

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onDeleteSession(session.id);
                      }}
                      title="Удалить диалог"
                      className="opacity-0 group-hover:opacity-100 p-1 rounded-lg text-neutral-400 hover:text-red-500 hover:bg-red-500/10 transition-all cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </motion.aside>
      )}
    </AnimatePresence>
  );
}
