"use client";

import { useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { AggregationRun } from "@/lib/api";
import ErrorDetails from "./ErrorDetails";
import {
  formatDuration,
  formatRelativeTime,
  getRunSourceCounts,
} from "./helpers";
import { RunStatusBadge } from "./StatusBadges";

const INITIAL_VISIBLE = 5;

function triggerLabel(run: AggregationRun): string {
  if (run.trigger === "scheduled") return "Scheduled";
  if (run.trigger === "startup") return "Startup";
  return "Manual";
}

export default function RecentRunsList({
  runs,
  loading,
  onRefresh,
}: {
  runs: AggregationRun[];
  loading: boolean;
  onRefresh: () => void;
}) {
  const [expandedRunIds, setExpandedRunIds] = useState<Record<string, boolean>>({});
  const [showAll, setShowAll] = useState(false);

  const visibleRuns = showAll ? runs : runs.slice(0, INITIAL_VISIBLE);
  const hasMore = runs.length > INITIAL_VISIBLE;

  function toggleRun(id: string) {
    setExpandedRunIds((prev) => ({ ...prev, [id]: !prev[id] }));
  }

  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-foreground">Recent runs</h2>
        <Button variant="outline" size="sm" onClick={onRefresh}>
          Refresh
        </Button>
      </div>

      {loading ? (
        <div className="space-y-2.5">
          {Array.from({ length: 3 }).map((_, idx) => (
            <div
              key={idx}
              className="rounded-2xl border border-border bg-card p-4 space-y-2"
            >
              <Skeleton className="h-5 w-48 rounded-full" />
              <Skeleton className="h-4 w-72 rounded-full" />
            </div>
          ))}
        </div>
      ) : runs.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border bg-card/60 p-8 text-center">
          <p className="text-sm font-medium text-foreground">Koi run nahi hua</p>
          <p className="mt-1 text-xs text-muted-foreground">
            Manual run start karein ya scheduled aggregation ka intezar karein.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          {visibleRuns.map((run) => {
            const expanded = Boolean(expandedRunIds[run.id]);
            const { ok, failed } = getRunSourceCounts(run);
            const panelId = `run-details-${run.id}`;

            return (
              <article
                key={run.id}
                className="min-w-0 rounded-2xl border border-border bg-card shadow-sm"
              >
                <button
                  type="button"
                  aria-expanded={expanded}
                  aria-controls={panelId}
                  onClick={() => toggleRun(run.id)}
                  className="flex w-full cursor-pointer flex-wrap items-center justify-between gap-3 rounded-2xl p-4 text-left transition-colors hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1.5">
                    <RunStatusBadge status={run.status} />
                    <time
                      className="text-xs font-medium text-foreground"
                      title={new Date(run.created_at).toLocaleString()}
                    >
                      {formatRelativeTime(run.created_at)}
                    </time>
                    <span className="rounded-full border border-border bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                      {triggerLabel(run)}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {run.imported_count} listings processed
                    </span>
                  </div>

                  <div className="flex items-center gap-3 text-xs">
                    <span className="text-muted-foreground">
                      <span className="font-semibold text-emerald-700 dark:text-emerald-400">
                        {ok} ok
                      </span>
                      {" · "}
                      <span
                        className={
                          failed > 0
                            ? "font-semibold text-destructive"
                            : "font-medium"
                        }
                      >
                        {failed} failed
                      </span>
                    </span>
                    {expanded ? (
                      <ChevronUp className="size-4 text-muted-foreground" aria-hidden />
                    ) : (
                      <ChevronDown className="size-4 text-muted-foreground" aria-hidden />
                    )}
                  </div>
                </button>

                {expanded && (
                  <div
                    id={panelId}
                    className="space-y-3 border-t border-border/60 px-4 py-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
                      <span className="break-all font-mono">Run ID: {run.id}</span>
                      <span>{new Date(run.created_at).toLocaleString()}</span>
                    </div>

                    {run.error && <ErrorDetails raw={run.error} tone="red" />}

                    {run.source_results.length === 0 ? (
                      <p className="text-muted-foreground">
                        Is run mein koi source result record nahi hua.
                      </p>
                    ) : (
                      <ul className="divide-y divide-border/50">
                        {run.source_results.map((result, index) => {
                          const label =
                            result.name ??
                            `${result.provider ?? "Source"}${result.board ? `/${result.board}` : ""}`;
                          const countsText =
                            result.jobs_found !== undefined
                              ? `${result.jobs_found} found · ${result.jobs_new ?? 0} new · ${result.jobs_updated ?? 0} updated`
                              : result.imported !== undefined
                                ? `${result.imported} processed`
                                : "—";

                          return (
                            <li
                              key={`${result.source_id ?? result.provider}-${result.board}-${index}`}
                              className="space-y-1.5 py-2.5 first:pt-0 last:pb-0"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex flex-wrap items-center gap-2 min-w-0">
                                  <span className="font-semibold text-foreground">
                                    {label}
                                  </span>
                                  <RunStatusBadge status={result.status} />
                                  {result.adapter_used && (
                                    <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-[11px] text-muted-foreground">
                                      {result.adapter_used}
                                    </span>
                                  )}
                                </div>

                                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-muted-foreground">
                                  <span>{countsText}</span>
                                  <span>{formatDuration(result.duration_ms)}</span>
                                </div>
                              </div>

                              {result.error && (
                                <ErrorDetails
                                  raw={result.error}
                                  tone={
                                    result.status === "blocked_by_robots" ||
                                    result.status === "failed"
                                      ? "red"
                                      : "amber"
                                  }
                                  className="pl-1"
                                />
                              )}

                              {result.adapters_failed &&
                                result.adapters_failed.length > 0 && (
                                  <ul className="ml-4 space-y-1.5 border-l-2 border-border pl-3">
                                    {result.adapters_failed.map(
                                      (attempt, attemptIndex) => (
                                        <li
                                          key={`${attempt.adapter}-${attemptIndex}`}
                                          className="space-y-1"
                                        >
                                          <div className="flex flex-wrap items-center gap-2 text-muted-foreground">
                                            <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-[11px] font-medium text-foreground">
                                              {attempt.adapter}
                                            </span>
                                            <span>{attempt.status}</span>
                                            {attempt.duration_ms !== undefined && (
                                              <span>
                                                · {formatDuration(attempt.duration_ms)}
                                              </span>
                                            )}
                                          </div>
                                          {attempt.reason && (
                                            <ErrorDetails
                                              raw={attempt.reason}
                                              tone="muted"
                                            />
                                          )}
                                        </li>
                                      )
                                    )}
                                  </ul>
                                )}

                              {result.warnings && result.warnings.length > 0 && (
                                <ul className="ml-4 space-y-1 border-l-2 border-amber-500/40 pl-3 text-[11px] text-muted-foreground">
                                  {result.warnings.map((warning, warningIndex) => (
                                    <li
                                      key={`${result.source_id ?? result.provider}-w-${warningIndex}`}
                                      className="break-words"
                                    >
                                      {warning}
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>
                )}
              </article>
            );
          })}

          {hasMore && (
            <div className="pt-1 text-center">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setShowAll((v) => !v)}
              >
                {showAll
                  ? "Show less"
                  : `Show more (${runs.length - INITIAL_VISIBLE} more)`}
              </Button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
