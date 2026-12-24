import {
  BrainCircuit,
  CheckCircle2,
  ChevronRight,
  Loader2,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import type { ActiveToolStatus } from "../types/chat";

interface ThinkingAccordionProps {
  thinking?: string;
  toolSteps?: ActiveToolStatus[];
  isStreaming: boolean;
  hasFinalContent: boolean;
}

export function ThinkingAccordion({
  toolSteps = [],
  isStreaming,
  hasFinalContent,
}: ThinkingAccordionProps) {
  const hasTools = toolSteps.length > 0;
  const isActivelyThinking = isStreaming && !hasFinalContent;

  const [isExpanded, setIsExpanded] = useState(isActivelyThinking);

  useEffect(() => {
    if (isActivelyThinking) {
      setIsExpanded(true);
    } else if (hasFinalContent) {
      setIsExpanded(false);
    }
  }, [isActivelyThinking, hasFinalContent]);

  if (!hasTools && !isActivelyThinking) {
    return null;
  }

  const runningTool = toolSteps.find((t) => t.state === "running");
  const headerLabel = isActivelyThinking
    ? `${runningTool?.label ?? "Анализирую запрос и документы"}…`
    : `Этапы анализа · выполнено: ${toolSteps.length}`;

  return (
    <div className="mb-3.5">
      <button
        type="button"
        onClick={() => setIsExpanded((prev) => !prev)}
        className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium bg-black/4 dark:bg-white/6 hover:bg-black/8 dark:hover:bg-white/10 text-neutral-600 dark:text-neutral-300 border border-black/5 dark:border-white/10 transition-colors cursor-pointer select-none"
      >
        {isActivelyThinking ? (
          <Loader2 className="w-3.5 h-3.5 text-blue-500 animate-spin shrink-0" />
        ) : (
          <BrainCircuit className="w-3.5 h-3.5 text-blue-500 shrink-0" />
        )}
        <span>{headerLabel}</span>
        {hasTools && (
          <ChevronRight
            className={`w-3.5 h-3.5 text-neutral-400 transition-transform duration-200 ${
              isExpanded ? "rotate-90" : ""
            }`}
          />
        )}
      </button>

      <AnimatePresence initial={false}>
        {isExpanded && hasTools && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ type: "spring", stiffness: 380, damping: 32 }}
            className="overflow-hidden"
          >
            <div className="mt-2 pl-3.5 border-l-2 border-blue-500/30 space-y-1.5 text-xs text-neutral-500 dark:text-neutral-400">
              {toolSteps.map((step, idx) => (
                <div
                  key={`${step.name}-${idx}`}
                  className="flex items-center gap-2"
                >
                  {step.state === "running" ? (
                    <Loader2 className="w-3.5 h-3.5 text-blue-500 animate-spin shrink-0" />
                  ) : (
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 shrink-0" />
                  )}
                  <span>{step.label}</span>
                </div>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
