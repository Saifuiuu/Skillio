import { cn } from "@/lib/utils";
import type { AggregationRun, AggregationSourceResult } from "@/lib/api";
import type { SourceHealth } from "./helpers";

const BADGE_BASE =
  "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap";

const TONES = {
  green: {
    pill: "border-emerald-500/25 bg-emerald-500/10 text-emerald-800 dark:text-emerald-300",
    dot: "bg-emerald-600 dark:bg-emerald-400",
  },
  amber: {
    pill: "border-amber-500/25 bg-amber-500/10 text-amber-800 dark:text-amber-300",
    dot: "bg-amber-600 dark:bg-amber-400",
  },
  red: {
    pill: "border-destructive/25 bg-destructive/10 text-destructive",
    dot: "bg-destructive",
  },
  neutral: {
    pill: "border-border bg-muted text-muted-foreground",
    dot: "bg-muted-foreground/60",
  },
};

export function EnabledBadge({
  enabled,
  paused,
}: {
  enabled: boolean;
  paused: boolean;
}) {
  const tone = paused ? TONES.neutral : enabled ? TONES.green : TONES.neutral;
  const label = paused ? "Paused" : enabled ? "Enabled" : "Disabled";

  return (
    <span className={cn(BADGE_BASE, tone.pill)}>
      <span>{label}</span>
    </span>
  );
}

export function SourceHealthBadge({ health }: { health: SourceHealth }) {
  const map: Record<SourceHealth, { label: string; tone: typeof TONES.green }> = {
    healthy: { label: "Healthy", tone: TONES.green },
    attention: { label: "Needs attention", tone: TONES.amber },
    failed: { label: "Failed", tone: TONES.red },
    disabled: { label: "Disabled", tone: TONES.neutral },
  };
  const { label, tone } = map[health];

  return (
    <span className={cn(BADGE_BASE, tone.pill)}>
      <span className={cn("size-1.5 shrink-0 rounded-full", tone.dot)} aria-hidden />
      <span>{label}</span>
    </span>
  );
}

export function RunStatusBadge({
  status,
}: {
  status: AggregationRun["status"] | AggregationSourceResult["status"];
}) {
  let label = status.replace(/_/g, " ");
  let tone = TONES.neutral;

  if (status === "completed" || status === "succeeded") {
    tone = TONES.green;
    label = status === "completed" ? "Completed" : "Succeeded";
  } else if (status === "failed" || status === "blocked_by_robots") {
    tone = TONES.red;
    label = status === "blocked_by_robots" ? "Blocked by robots.txt" : "Failed";
  } else if (
    status === "running" ||
    status === "pending" ||
    status === "needs_attention"
  ) {
    tone = TONES.amber;
    label =
      status === "needs_attention"
        ? "Needs attention"
        : status === "running"
          ? "Running"
          : "Pending";
  } else if (status === "paused") {
    label = "Paused";
  } else if (status === "disabled") {
    label = "Disabled";
  }

  return (
    <span className={cn(BADGE_BASE, tone.pill)}>
      <span className={cn("size-1.5 shrink-0 rounded-full", tone.dot)} aria-hidden />
      <span>{label}</span>
    </span>
  );
}
