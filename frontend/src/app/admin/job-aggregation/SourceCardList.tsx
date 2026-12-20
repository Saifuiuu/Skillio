"use client";

import { useMemo, useState } from "react";
import { Tabs, type TabItem } from "@/components/ui/Tabs";
import type { AggregationSourceStatus } from "@/lib/api";
import ErrorDetails from "./ErrorDetails";
import {
  formatRelativeTime,
  getSourceBucket,
  getSourceHealth,
  sortSources,
  type SourceFilter,
} from "./helpers";
import { EnabledBadge, SourceHealthBadge } from "./StatusBadges";

export default function SourceCardList({
  sources,
  lastAttemptBySource,
}: {
  sources: AggregationSourceStatus[];
  lastAttemptBySource: Record<string, string>;
}) {
  const [filter, setFilter] = useState<SourceFilter>("all");

  const { sorted, counts } = useMemo(() => {
    const ordered = sortSources(sources);
    let attention = 0;
    let healthy = 0;
    let disabled = 0;
    for (const s of ordered) {
      const bucket = getSourceBucket(s);
      if (bucket === "attention") attention += 1;
      else if (bucket === "healthy") healthy += 1;
      else disabled += 1;
    }
    return {
      sorted: ordered,
      counts: { all: ordered.length, attention, healthy, disabled },
    };
  }, [sources]);

  const tabItems: TabItem<SourceFilter>[] = [
    { value: "all", label: "All", count: counts.all },
    { value: "attention", label: "Needs attention", count: counts.attention },
    { value: "healthy", label: "Healthy", count: counts.healthy },
    { value: "disabled", label: "Disabled", count: counts.disabled },
  ];

  const visibleSources = useMemo(() => {
    if (filter === "all") return sorted;
    return sorted.filter((s) => getSourceBucket(s) === filter);
  }, [filter, sorted]);

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-foreground">
          Configured company sources
        </h2>
        <div className="overflow-x-auto max-w-full pb-1">
          <Tabs
            items={tabItems}
            value={filter}
            onChange={setFilter}
            aria-label="Filter company sources"
          />
        </div>
      </div>

      {visibleSources.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border bg-card/60 p-8 text-center text-sm text-muted-foreground">
          Is filter mein koi source nahi hai.
        </div>
      ) : (
        <div className="grid grid-cols-1 items-stretch gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {visibleSources.map((configured) => {
            const health = getSourceHealth(configured);
            const lastAttempt = lastAttemptBySource[configured.source_id];
            const showError =
              configured.needs_attention ||
              Boolean(configured.attention_reason) ||
              configured.consecutive_failures > 0;

            return (
              <article
                key={configured.source_id}
                className="flex h-full min-w-0 flex-col rounded-2xl border border-border bg-card p-4 shadow-sm"
              >
                <div className="flex items-start justify-between gap-2">
                  <h3 className="min-w-0 truncate font-semibold text-foreground" title={configured.name}>
                    {configured.name}
                  </h3>
                  <EnabledBadge
                    enabled={configured.enabled}
                    paused={configured.is_paused}
                  />
                </div>

                <div className="mt-2.5 mb-3 flex flex-wrap items-center gap-2">
                  <SourceHealthBadge health={health} />
                </div>

                {showError && (
                  <div className="mt-3 mb-3 min-w-0">
                    <ErrorDetails
                      raw={configured.attention_reason}
                      fallbackLabel={
                        configured.needs_attention
                          ? "Needs configuration"
                          : "Recent source failures"
                      }
                      tone={health === "failed" ? "red" : "amber"}
                    />
                  </div>
                )}

                <div className="mt-auto flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-t border-border/60 pt-3 text-xs text-muted-foreground">
                  <span>
                    Failures:{" "}
                    <span
                      className={
                        configured.consecutive_failures > 0
                          ? "font-semibold text-foreground"
                          : "font-medium"
                      }
                    >
                      {configured.consecutive_failures}
                    </span>
                  </span>
                  <span title={lastAttempt ? new Date(lastAttempt).toLocaleString() : undefined}>
                    {lastAttempt
                      ? `Last attempt: ${formatRelativeTime(lastAttempt)}`
                      : "Last attempt: —"}
                  </span>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
