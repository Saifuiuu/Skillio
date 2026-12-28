"use client";

import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import type { ScraperHealth } from "@/lib/api";
import { formatTimestamp, SCRAPER_STATUS_META } from "./helpers";

type Props = {
  data: ScraperHealth | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
};

export default function ScraperHealthSection({
  data,
  loading,
  error,
  onRetry,
}: Props) {
  return (
    <section aria-labelledby="analytics-scraper-heading" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2
            id="analytics-scraper-heading"
            className="text-lg font-semibold tracking-tight text-foreground"
          >
            Scraper health
          </h2>
          <p className="mt-0.5 text-sm text-muted-foreground">
            Per-source status from the job aggregation system.
          </p>
        </div>
        <Link
          href="/admin/job-aggregation"
          className="text-xs font-medium text-brand hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded"
        >
          Manage aggregation
        </Link>
      </div>

      {error ? (
        <SurfaceCard>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
            <Button type="button" variant="outline" size="sm" onClick={onRetry}>
              Retry
            </Button>
          </div>
        </SurfaceCard>
      ) : loading && !data ? (
        <SurfaceCard>
          <div className="space-y-3">
            <Skeleton className="h-5 w-40" />
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-10 w-full" />
            ))}
          </div>
        </SurfaceCard>
      ) : !data || data.sources.length === 0 ? (
        <SurfaceCard>
          <p className="text-sm text-muted-foreground">
            No aggregation sources are configured yet.
          </p>
        </SurfaceCard>
      ) : (
        <SurfaceCard>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-left text-sm">
              <thead>
                <tr className="border-b border-border text-xs font-medium uppercase tracking-wide text-muted-foreground">
                  <th className="py-2.5 pr-4">Source</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5 text-right">Jobs</th>
                  <th className="px-3 py-2.5 text-right">Errors (latest run)</th>
                  <th className="px-3 py-2.5">Last successful run</th>
                  <th className="py-2.5 pl-3 text-right">Filtered out (latest run)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70">
                {data.sources.map((src) => {
                  const meta = SCRAPER_STATUS_META[src.status] ?? {
                    label: src.status,
                    badgeClass: "bg-muted text-muted-foreground ring-1 ring-border",
                  };
                  return (
                    <tr key={src.source_key} className="hover:bg-muted/30">
                      <td className="py-3 pr-4">
                        <p className="font-medium text-foreground">{src.name}</p>
                        {src.attention_reason && src.status !== "healthy" && (
                          <p className="mt-0.5 max-w-xs truncate text-xs text-muted-foreground">
                            {src.attention_reason}
                          </p>
                        )}
                      </td>
                      <td className="px-3 py-3">
                        <span
                          className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${meta.badgeClass}`}
                        >
                          {meta.label}
                        </span>
                      </td>
                      <td className="px-3 py-3 text-right tabular-nums text-foreground">
                        {src.job_count}
                      </td>
                      <td className="px-3 py-3 text-right tabular-nums">
                        <span
                          className={
                            src.error_count > 0
                              ? "font-medium text-destructive"
                              : "text-muted-foreground"
                          }
                        >
                          {src.error_count}
                        </span>
                      </td>
                      <td className="px-3 py-3 whitespace-nowrap text-xs text-muted-foreground">
                        {formatTimestamp(src.last_successful_run_at)}
                      </td>
                      <td className="py-3 pl-3 text-right text-xs text-muted-foreground">
                        {src.filtered_out_count === null
                          ? "Not tracked"
                          : src.filtered_out_count}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {data.missing_fields.includes("filtered_out_count") && (
            <p className="mt-3 text-xs text-muted-foreground">
              Filtered-out counts show &ldquo;Not tracked&rdquo; for sources without a recent run recording this metric.
            </p>
          )}
        </SurfaceCard>
      )}
    </section>
  );
}
