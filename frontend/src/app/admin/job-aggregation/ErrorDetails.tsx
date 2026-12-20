"use client";

import { useId, useState } from "react";
import { Check, ChevronDown, ChevronUp, Copy } from "lucide-react";
import { cn } from "@/lib/utils";
import { summarizeAggregationError, truncateError } from "./helpers";

export default function ErrorDetails({
  raw,
  fallbackLabel,
  tone = "amber",
  className,
}: {
  raw?: string | null;
  fallbackLabel?: string;
  tone?: "amber" | "red" | "muted";
  className?: string;
}) {
  const [expanded, setExpanded] = useState(false);
  const [showFull, setShowFull] = useState(false);
  const [copied, setCopied] = useState(false);
  const panelId = useId();

  const text = raw?.trim() ?? "";
  const summary = text
    ? summarizeAggregationError(text)
    : fallbackLabel ?? "Error (show details)";
  const isTruncated = text.length > 120;
  const displayedText = showFull ? text : truncateError(text, 120);

  async function handleCopy() {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard unavailable in insecure context
    }
  }

  return (
    <div className={cn("min-w-0 space-y-1.5", className)}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span
          className={cn(
            "text-xs font-medium",
            tone === "red" && "text-destructive",
            tone === "amber" && "text-amber-800 dark:text-amber-300",
            tone === "muted" && "text-muted-foreground"
          )}
        >
          {summary}
        </span>

        {text && (
          <button
            type="button"
            aria-expanded={expanded}
            aria-controls={panelId}
            onClick={() => setExpanded((v) => !v)}
            className="inline-flex cursor-pointer items-center gap-0.5 rounded px-1 py-0.5 text-xs font-medium text-brand hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <span>{expanded ? "Hide details" : "Show details"}</span>
            {expanded ? (
              <ChevronUp className="size-3.5" aria-hidden />
            ) : (
              <ChevronDown className="size-3.5" aria-hidden />
            )}
          </button>
        )}
      </div>

      {expanded && text && (
        <div
          id={panelId}
          className="min-w-0 rounded-xl border border-border bg-muted/60 p-2.5"
        >
          <div className="mb-1.5 flex items-center justify-between gap-2">
            <span className="text-[11px] font-medium text-muted-foreground">
              {showFull || !isTruncated ? "Raw error" : "Raw error (first 120 chars)"}
            </span>
            <div className="flex items-center gap-2">
              {isTruncated && (
                <button
                  type="button"
                  onClick={() => setShowFull((v) => !v)}
                  className="cursor-pointer rounded px-1 py-0.5 text-[11px] font-medium text-brand hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {showFull ? "Show less" : "Show full"}
                </button>
              )}
              <button
                type="button"
                onClick={() => void handleCopy()}
                className="inline-flex cursor-pointer items-center gap-1 rounded border border-border bg-card px-2 py-0.5 text-[11px] font-medium text-foreground hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {copied ? (
                  <>
                    <Check className="size-3 text-emerald-600 dark:text-emerald-400" aria-hidden />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="size-3" aria-hidden />
                    <span>Copy</span>
                  </>
                )}
              </button>
            </div>
          </div>
          <pre className="max-h-48 overflow-x-auto overflow-y-auto whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed text-foreground">
            {displayedText}
          </pre>
        </div>
      )}
    </div>
  );
}
