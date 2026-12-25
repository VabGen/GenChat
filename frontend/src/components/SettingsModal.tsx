import { Cpu, Globe, Moon, Settings, Sun, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";

interface SettingsModalProps {
  isOpen: boolean;
  sedBaseUrl: string;
  onClose: () => void;
}

export function SettingsModal({
  isOpen,
  sedBaseUrl,
  onClose,
}: SettingsModalProps) {
  const [isDark, setIsDark] = useState(() =>
    document.documentElement.classList.contains("dark"),
  );

  useEffect(() => {
    if (isDark) {
      document.documentElement.classList.add("dark");
      localStorage.setItem("genchat_theme", "dark");
    } else {
      document.documentElement.classList.remove("dark");
      localStorage.setItem("genchat_theme", "light");
    }
  }, [isDark]);

  return (
    <AnimatePresence>
      {isOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/40 backdrop-blur-xs"
          />

          <motion.div
            initial={{ opacity: 0, scale: 0.95, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, y: 12 }}
            transition={{ type: "spring", stiffness: 400, damping: 32 }}
            className="relative w-full max-w-md bg-white/95 dark:bg-neutral-900/95 backdrop-blur-2xl border border-black/10 dark:border-white/12 shadow-2xl rounded-3xl p-6 z-10 space-y-5"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <div className="w-9 h-9 rounded-2xl bg-blue-500/12 text-blue-600 dark:text-blue-400 flex items-center justify-center">
                  <Settings className="w-5 h-5" />
                </div>
                <h3 className="text-base font-semibold">Настройки</h3>
              </div>

              <button
                type="button"
                onClick={onClose}
                className="p-1.5 rounded-xl text-neutral-400 hover:text-neutral-700 dark:hover:text-neutral-200 hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between p-3.5 rounded-2xl bg-black/4 dark:bg-white/6">
                <div>
                  <p className="text-sm font-medium">Тема оформления</p>
                  <p className="text-neutral-500 mt-0.5">
                    Переключение светлого и тёмного режима
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => setIsDark((prev) => !prev)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white dark:bg-neutral-800 border border-black/10 dark:border-white/12 font-medium cursor-pointer shadow-xs"
                >
                  {isDark ? (
                    <>
                      <Moon className="w-3.5 h-3.5 text-blue-400" />
                      <span>Тёмная</span>
                    </>
                  ) : (
                    <>
                      <Sun className="w-3.5 h-3.5 text-amber-500" />
                      <span>Светлая</span>
                    </>
                  )}
                </button>
              </div>

              <div className="p-3.5 rounded-2xl bg-black/4 dark:bg-white/6 space-y-2 text-neutral-600 dark:text-neutral-300">
                <div className="flex items-center gap-2">
                  <Globe className="w-4 h-4 text-blue-500 shrink-0" />
                  <span className="truncate">
                    Контур СЭД: <strong>{sedBaseUrl}</strong>
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <Cpu className="w-4 h-4 text-blue-500 shrink-0" />
                  <span>
                    Ядро ИИ: <strong>Qwen 3.6 · Hybrid RAG/KAG</strong>
                  </span>
                </div>
              </div>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
