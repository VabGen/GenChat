import {
  AlertCircle,
  Briefcase,
  Building2,
  Loader2,
  LogIn,
  LogOut,
  Mail,
  ShieldCheck,
  User,
  X,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import type { AuthState } from "../types/auth";

interface ProfileModalProps {
  isOpen: boolean;
  authState: AuthState;
  onClose: () => void;
  onLogin: (login: string, password: string) => Promise<void>;
  onLogout: () => Promise<void>;
}

export function ProfileModal({
  isOpen,
  authState,
  onClose,
  onLogin,
  onLogout,
}: ProfileModalProps) {
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!login.trim() || !password) return;

    setIsSubmitting(true);
    setError(null);
    try {
      await onLogin(login.trim(), password);
      setLogin("");
      setPassword("");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Не удалось выполнить вход в СЭД.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleLogoutClick = async () => {
    setIsSubmitting(true);
    setError(null);
    try {
      await onLogout();
      onClose();
    } finally {
      setIsSubmitting(false);
    }
  };

  const user = authState.user;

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
            className="relative w-full max-w-md bg-white/95 dark:bg-neutral-900/95 backdrop-blur-2xl border border-black/10 dark:border-white/12 shadow-2xl rounded-3xl p-6 z-10"
          >
            <div className="flex items-center justify-between mb-5">
              <div className="flex items-center gap-2.5">
                <div className="w-9 h-9 rounded-2xl bg-blue-500/12 text-blue-600 dark:text-blue-400 flex items-center justify-center">
                  <User className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-semibold">
                    {user ? "Профиль сотрудника" : "Вход через СЭД"}
                  </h3>
                  <p className="text-[11px] text-neutral-500 truncate max-w-64">
                    {authState.sed_base_url}
                  </p>
                </div>
              </div>

              <button
                type="button"
                onClick={onClose}
                className="p-1.5 rounded-xl text-neutral-400 hover:text-neutral-700 dark:hover:text-neutral-200 hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {error && (
              <div className="mb-4 px-3.5 py-2.5 rounded-2xl bg-red-500/12 border border-red-500/25 text-red-700 dark:text-red-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            {!user ? (
              <form
                onSubmit={(e) => void handleSubmit(e)}
                className="space-y-4"
              >
                <div>
                  <label className="block text-xs font-medium text-neutral-500 mb-1.5">
                    Логин СЭД
                  </label>
                  <input
                    type="text"
                    required
                    autoFocus
                    autoComplete="username"
                    value={login}
                    onChange={(e) => setLogin(e.target.value)}
                    placeholder="Введите логин"
                    className="w-full px-3.5 py-2.5 rounded-2xl text-sm bg-black/4 dark:bg-white/6 border border-black/10 dark:border-white/10 focus:outline-none focus:border-blue-500"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-500 mb-1.5">
                    Пароль
                  </label>
                  <input
                    type="password"
                    required
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Введите пароль"
                    className="w-full px-3.5 py-2.5 rounded-2xl text-sm bg-black/4 dark:bg-white/6 border border-black/10 dark:border-white/10 focus:outline-none focus:border-blue-500"
                  />
                </div>

                <button
                  type="submit"
                  disabled={isSubmitting || !login.trim() || !password}
                  className="w-full py-2.5 rounded-2xl text-sm font-medium bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 inline-flex items-center justify-center gap-2 transition-colors cursor-pointer shadow-sm"
                >
                  {isSubmitting ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <LogIn className="w-4 h-4" />
                  )}
                  <span>Войти</span>
                </button>
              </form>
            ) : (
              <div className="space-y-4">
                <div className="flex items-center gap-3.5 p-3.5 rounded-2xl bg-black/4 dark:bg-white/6">
                  <div className="w-12 h-12 rounded-full bg-blue-600 text-white font-semibold text-base flex items-center justify-center shrink-0">
                    {user.initials}
                  </div>
                  <div className="min-w-0">
                    <p className="text-sm font-semibold truncate">
                      {user.full_name}
                    </p>
                    <p className="text-xs text-neutral-500 truncate">
                      @{user.login}
                    </p>
                  </div>
                </div>

                <div className="space-y-2.5 text-xs text-neutral-600 dark:text-neutral-300 px-1">
                  {user.post_name && (
                    <div className="flex items-center gap-2.5">
                      <Briefcase className="w-4 h-4 text-blue-500 shrink-0" />
                      <span>{user.post_name}</span>
                    </div>
                  )}
                  {user.department_name && (
                    <div className="flex items-center gap-2.5">
                      <Building2 className="w-4 h-4 text-blue-500 shrink-0" />
                      <span>{user.department_name}</span>
                    </div>
                  )}
                  {user.email && (
                    <div className="flex items-center gap-2.5">
                      <Mail className="w-4 h-4 text-blue-500 shrink-0" />
                      <span>{user.email}</span>
                    </div>
                  )}
                  <div className="flex items-center gap-2.5 text-emerald-600 dark:text-emerald-400">
                    <ShieldCheck className="w-4 h-4 shrink-0" />
                    <span>Сессия СЭД активна (HttpOnly)</span>
                  </div>
                </div>

                <div className="pt-2 border-t border-black/5 dark:border-white/10">
                  <button
                    type="button"
                    disabled={isSubmitting}
                    onClick={() => void handleLogoutClick()}
                    className="w-full py-2.5 rounded-2xl text-sm font-medium bg-red-500/12 text-red-600 dark:text-red-400 hover:bg-red-500/20 disabled:opacity-50 inline-flex items-center justify-center gap-2 transition-colors cursor-pointer"
                  >
                    {isSubmitting ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <LogOut className="w-4 h-4" />
                    )}
                    <span>Выйти из аккаунта</span>
                  </button>
                </div>
              </div>
            )}
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
