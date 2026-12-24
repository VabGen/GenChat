import { CheckCircle2, Loader2 } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import type { ActiveToolStatus } from "../types/chat";

interface ToolStatusBadgeProps {
  tools: ActiveToolStatus[];
}

export function ToolStatusBadge({ tools }: ToolStatusBadgeProps) {
  if (tools.length === 0) return null;

  return (
    <div className="flex flex-wrap gap-2 mb-3">
      <AnimatePresence initial={false}>
        {tools.map((tool, index) => {
          const isRunning = tool.state === "running";
          return (
            <motion.div
              key={`${tool.name}-${index}`}
              initial={{ opacity: 0, y: 6, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              transition={{ type: "spring", stiffness: 420, damping: 32 }}
              className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium bg-black/5 dark:bg-white/10 text-neutral-700 dark:text-neutral-200 border border-black/5 dark:border-white/10 backdrop-blur-md"
            >
              {isRunning ? (
                <Loader2 className="w-3.5 h-3.5 text-blue-500 animate-spin shrink-0" />
              ) : (
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 shrink-0" />
              )}
              <span>{tool.label}</span>
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
}
