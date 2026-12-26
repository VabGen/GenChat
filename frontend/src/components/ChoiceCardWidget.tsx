import {
  Check,
  CheckCircle2,
  ChevronLeft,
  ListChecks,
  Lock,
  Sparkles,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useState } from "react";
import type { ChoiceCardData, ChoiceSubmission } from "../types/chat";

interface ChoiceCardWidgetProps {
  card: ChoiceCardData;
  disabled?: boolean;
  onSubmit: (submission: ChoiceSubmission) => void;
}

export function ChoiceCardWidget({
  card,
  disabled = false,
  onSubmit,
}: ChoiceCardWidgetProps) {
  const isLocked = Boolean(card.submission) || disabled;
  const questions = card.questions ?? [];
  const totalSteps = questions.length;

  const [stepIndex, setStepIndex] = useState(0);
  const [draftAnswers, setDraftAnswers] = useState<Record<string, string[]>>(
    () => card.submission?.answers ?? {},
  );

  // Синхронизируем состояние, если карточка перешла в Receipt State извне
  useEffect(() => {
    if (card.submission?.answers) {
      setDraftAnswers(card.submission.answers);
    }
  }, [card.submission]);

  const activeAnswers = card.submission?.answers ?? draftAnswers;
  const currentQuestion = questions[stepIndex] ?? questions[0];

  const buildSummaryText = useCallback(
    (answersMap: Record<string, string[]>): string => {
      const lines: string[] = [];
      for (const q of questions) {
        const pickedIds = answersMap[q.id] ?? [];
        const labels = q.options
          .filter((opt) => pickedIds.includes(opt.id))
          .map((opt) => opt.label);
        if (labels.length > 0) {
          if (questions.length === 1) {
            lines.push(labels.join(", "));
          } else {
            lines.push(`${q.question}: ${labels.join(", ")}`);
          }
        }
      }
      return lines.join(" · ") || card.title;
    },
    [questions, card.title],
  );

  const finalizeSelection = useCallback(
    (finalAnswers: Record<string, string[]>) => {
      if (isLocked) return;
      onSubmit({
        card_id: card.card_id,
        answers: finalAnswers,
        summary_text: buildSummaryText(finalAnswers),
      });
    },
    [isLocked, onSubmit, card.card_id, buildSummaryText],
  );

  const handleOptionClick = useCallback(
    (optionId: string) => {
      if (isLocked || !currentQuestion) return;

      const qId = currentQuestion.id;
      const prevSelected = draftAnswers[qId] ?? [];

      if (currentQuestion.multiple) {
        const exists = prevSelected.includes(optionId);
        const updated = exists
          ? prevSelected.filter((id) => id !== optionId)
          : [...prevSelected, optionId];
        setDraftAnswers((prev) => ({ ...prev, [qId]: updated }));
        return;
      }

      // Одиночный выбор: фиксируем ответ в 1 клик
      const nextAnswers = { ...draftAnswers, [qId]: [optionId] };
      setDraftAnswers(nextAnswers);

      if (stepIndex + 1 < totalSteps) {
        setStepIndex((prev) => prev + 1);
      } else {
        finalizeSelection(nextAnswers);
      }
    },
    [
      isLocked,
      currentQuestion,
      draftAnswers,
      stepIndex,
      totalSteps,
      finalizeSelection,
    ],
  );

  const handleConfirmMultipleStep = () => {
    if (isLocked || !currentQuestion) return;
    const picked = draftAnswers[currentQuestion.id] ?? [];
    if (currentQuestion.required && picked.length === 0) return;

    if (stepIndex + 1 < totalSteps) {
      setStepIndex((prev) => prev + 1);
    } else {
      finalizeSelection(draftAnswers);
    }
  };

  // Поддержка клавиш 1-6 для мгновенного выбора, когда фокус не в поле ввода
  useEffect(() => {
    if (isLocked || !currentQuestion) return;

    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "TEXTAREA" ||
          target.tagName === "INPUT" ||
          target.isContentEditable)
      ) {
        return;
      }
      const num = Number.parseInt(e.key, 10);
      if (num >= 1 && num <= currentQuestion.options.length) {
        e.preventDefault();
        handleOptionClick(currentQuestion.options[num - 1].id);
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isLocked, currentQuestion, handleOptionClick]);

  if (!currentQuestion) return null;

  // В Receipt State при многошаговости показываем сводку всех вопросов, а в активном режиме — текущий шаг
  const questionsToRender = card.submission ? questions : [currentQuestion];

  return (
    <motion.div
      initial={{ opacity: 0, y: 8, scale: 0.985 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ type: "spring", stiffness: 380, damping: 32 }}
      className={`mt-3 rounded-2xl border p-4 transition-colors select-none ${
        card.submission
          ? "bg-black/2.5 dark:bg-white/3 border-black/8 dark:border-white/10"
          : "bg-white/75 dark:bg-neutral-900/75 backdrop-blur-xl border-blue-500/25 shadow-sm"
      }`}
    >
      {/* Шапка карточки */}
      <div className="flex items-center justify-between gap-2 pb-2.5 mb-3 border-b border-black/5 dark:border-white/8">
        <div className="flex items-center gap-2 min-w-0">
          <div
            className={`w-6 h-6 rounded-lg flex items-center justify-center shrink-0 ${
              card.submission
                ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
                : "bg-blue-500/15 text-blue-600 dark:text-blue-400"
            }`}
          >
            {card.submission ? (
              <CheckCircle2 className="w-3.5 h-3.5" />
            ) : (
              <Sparkles className="w-3.5 h-3.5" />
            )}
          </div>
          <span className="text-xs font-semibold truncate text-neutral-800 dark:text-neutral-100">
            {card.title}
          </span>
        </div>

        {card.submission ? (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-500/12 text-emerald-600 dark:text-emerald-400 shrink-0">
            <Lock className="w-2.5 h-2.5" />
            <span>Выбор зафиксирован</span>
          </span>
        ) : (
          totalSteps > 1 && (
            <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-blue-500/12 text-blue-600 dark:text-blue-400 shrink-0">
              Шаг {stepIndex + 1} из {totalSteps}
            </span>
          )
        )}
      </div>

      {/* Контент вопросов */}
      <AnimatePresence mode="wait">
        <motion.div
          key={card.submission ? "receipt" : currentQuestion.id}
          initial={{ opacity: 0, x: 8 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: -8 }}
          transition={{ duration: 0.16 }}
          className="space-y-3.5"
        >
          {questionsToRender.map((q) => {
            const selectedIds = activeAnswers[q.id] ?? [];
            return (
              <div key={q.id} className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-medium text-neutral-700 dark:text-neutral-200">
                    {q.question}
                  </p>
                  {!card.submission && q.multiple && (
                    <span className="inline-flex items-center gap-1 text-[10px] text-neutral-400 shrink-0">
                      <ListChecks className="w-3 h-3" />
                      <span>Можно несколько</span>
                    </span>
                  )}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {q.options.map((opt, idx) => {
                    const isSelected = selectedIds.includes(opt.id);
                    const isDimmed = Boolean(card.submission) && !isSelected;

                    return (
                      <button
                        key={opt.id}
                        type="button"
                        disabled={isLocked}
                        onClick={() => handleOptionClick(opt.id)}
                        className={`group relative flex items-start gap-2.5 p-3 rounded-xl text-left border transition-all ${
                          isSelected
                            ? "bg-blue-600/12 dark:bg-blue-500/18 border-blue-500/60 ring-1 ring-blue-500/30"
                            : isDimmed
                              ? "bg-black/1.5 dark:bg-white/2 border-black/5 dark:border-white/5 opacity-50"
                              : "bg-white/60 dark:bg-white/4 border-black/8 dark:border-white/10 hover:border-blue-500/45 hover:bg-blue-500/6 active:scale-[0.99] cursor-pointer"
                        } ${isLocked ? "cursor-default" : ""}`}
                      >
                        <div
                          className={`mt-0.5 w-5 h-5 rounded-lg text-[11px] font-semibold flex items-center justify-center shrink-0 transition-colors ${
                            isSelected
                              ? "bg-blue-600 text-white"
                              : "bg-black/6 dark:bg-white/10 text-neutral-500 group-hover:bg-blue-500/15 group-hover:text-blue-600 dark:group-hover:text-blue-400"
                          }`}
                        >
                          {isSelected ? (
                            <Check className="w-3 h-3" />
                          ) : (
                            <span>{idx + 1}</span>
                          )}
                        </div>

                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between gap-1.5">
                            <p
                              className={`text-xs font-semibold truncate ${
                                isSelected
                                  ? "text-blue-700 dark:text-blue-300"
                                  : "text-neutral-800 dark:text-neutral-100"
                              }`}
                            >
                              {opt.label}
                            </p>
                            {isSelected && card.submission && (
                              <span className="text-[10px] font-medium text-blue-600 dark:text-blue-400 shrink-0">
                                Выбрано
                              </span>
                            )}
                          </div>
                          {opt.description && (
                            <p className="text-[11px] text-neutral-500 dark:text-neutral-400 mt-0.5 line-clamp-2 leading-snug">
                              {opt.description}
                            </p>
                          )}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </motion.div>
      </AnimatePresence>

      {/* Нижняя панель навигации/подтверждения для активной карточки */}
      {!card.submission && (stepIndex > 0 || currentQuestion.multiple) && (
        <div className="flex items-center justify-between gap-2 pt-3 mt-3 border-t border-black/5 dark:border-white/8">
          {stepIndex > 0 ? (
            <button
              type="button"
              disabled={isLocked}
              onClick={() => setStepIndex((prev) => Math.max(0, prev - 1))}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-xs font-medium text-neutral-500 hover:text-neutral-800 dark:hover:text-neutral-200 hover:bg-black/5 dark:hover:bg-white/8 transition-colors cursor-pointer"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
              <span>Назад</span>
            </button>
          ) : (
            <span />
          )}

          {currentQuestion.multiple && (
            <button
              type="button"
              disabled={
                isLocked ||
                (currentQuestion.required &&
                  (draftAnswers[currentQuestion.id]?.length ?? 0) === 0)
              }
              onClick={handleConfirmMultipleStep}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-medium bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-45 disabled:cursor-not-allowed transition-colors cursor-pointer shadow-xs"
            >
              <Check className="w-3.5 h-3.5" />
              <span>
                {stepIndex + 1 < totalSteps ? "Далее" : "Подтвердить выбор"}
              </span>
            </button>
          )}
        </div>
      )}
    </motion.div>
  );
}
