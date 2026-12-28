"use client";

import { Briefcase, FileText, Inbox, Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import type { AnalyticsOverview } from "@/lib/api";
import { formatEnumLabel } from "./helpers";

type Props = {
  data: AnalyticsOverview | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
};

function BreakdownList({ items }: { items: Record<string, number> }) {
  const entries = Object.entries(items);
  return (
    <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1.5 text-xs">
      {entries.map(([key, value]) => (
        <div key={key} className="flex items-center justify-between gap-2">
          <dt className="truncate text-muted-foreground">{formatEnumLabel(key)}</dt>
          <dd className="font-medium tabular-nums text-foreground">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export default function OverviewSection({ data, loading, error, onRetry }: Props) {
  if (error) {
    return (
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
    );
  }

  if (loading && !data) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <SurfaceCard key={i}>
            <Skeleton className="h-4 w-24" />
            <Skeleton className="mt-3 h-8 w-20" />
            <Skeleton className="mt-4 h-12 w-full" />
          </SurfaceCard>
        ))}
      </div>
    );
  }

  if (!data) {
    return (
      <SurfaceCard>
        <p className="text-sm text-muted-foreground">No overview data available yet.</p>
      </SurfaceCard>
    );
  }

  return (
    <section aria-labelledby="analytics-overview-heading" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2
          id="analytics-overview-heading"
          className="text-lg font-semibold tracking-tight text-foreground"
        >
          Overview
        </h2>
        <span className="rounded-full border border-border bg-card px-2.5 py-0.5 text-xs text-muted-foreground">
          Platform data
        </span>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SurfaceCard className="flex flex-col">
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-medium text-muted-foreground">Total users</span>
            <Users className="h-4 w-4 text-brand" aria-hidden />
          </div>
          <p className="mt-2 text-3xl font-semibold tabular-nums text-foreground">
            {data.total_users}
          </p>
          <BreakdownList items={data.users_by_role} />
        </SurfaceCard>

        <SurfaceCard className="flex flex-col">
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-medium text-muted-foreground">User status</span>
            <Users className="h-4 w-4 text-muted-foreground" aria-hidden />
          </div>
          <p className="mt-2 text-3xl font-semibold tabular-nums text-foreground">
            {data.users_by_status.active ?? 0}
            <span className="ml-1.5 text-sm font-normal text-muted-foreground">active</span>
          </p>
          <BreakdownList items={data.users_by_status} />
        </SurfaceCard>

        <SurfaceCard className="flex flex-col">
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-medium text-muted-foreground">Platform jobs</span>
            <Briefcase className="h-4 w-4 text-brand" aria-hidden />
          </div>
          <p className="mt-2 text-3xl font-semibold tabular-nums text-foreground">
            {data.total_platform_jobs}
          </p>
          <BreakdownList items={data.jobs_by_status} />
        </SurfaceCard>

        <SurfaceCard className="flex flex-col">
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-medium text-muted-foreground">Applications</span>
            <Inbox className="h-4 w-4 text-brand" aria-hidden />
          </div>
          <p className="mt-2 text-3xl font-semibold tabular-nums text-foreground">
            {data.total_applications}
          </p>
          <div className="mt-auto border-t border-border/70 pt-3">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                <FileText className="h-3.5 w-3.5" aria-hidden />
                Active resumes
              </span>
              <span className="font-semibold tabular-nums text-foreground">
                {data.active_resumes}
              </span>
            </div>
          </div>
        </SurfaceCard>
      </div>
    </section>
  );
}
