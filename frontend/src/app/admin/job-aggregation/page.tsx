"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import DashboardShell, { DashboardSkeleton } from "@/components/DashboardShell";
import { Skeleton } from "@/components/ui/skeleton";
import StatChip from "@/components/ui/StatChip";
import { useAuth } from "@/components/AuthProvider";
import { useToast } from "@/components/ToastProvider";
import {
  ApiError,
  getAggregationSchedulerStatus,
  listJobAggregationRuns,
  startJobAggregation,
  type AggregationRun,
  type AggregationSchedulerStatus,
  type AggregationSource,
} from "@/lib/api";
import {
  formatRelativeTime,
  getLastAttemptBySource,
  getSourceBucket,
} from "./helpers";
import ManualRunForm from "./ManualRunForm";
import RecentRunsList from "./RecentRunsList";
import SourceCardList from "./SourceCardList";

export default function JobAggregationPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const { toast } = useToast();
  const [runs, setRuns] = useState<AggregationRun[]>([]);
  const [schedulerStatus, setSchedulerStatus] =
    useState<AggregationSchedulerStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!authLoading && !user) router.replace("/login");
    if (!authLoading && user && user.role !== "admin") router.replace("/dashboard");
  }, [authLoading, router, user]);

  const refreshRuns = useCallback(async () => {
    try {
      const [nextRuns, nextStatus] = await Promise.all([
        listJobAggregationRuns(),
        getAggregationSchedulerStatus(),
      ]);
      setRuns(nextRuns);
      setSchedulerStatus(nextStatus);
      setError(null);
    } catch {
      setError("Could not load aggregation runs.");
    } finally {
      setLoading(false);
    }
  }, []);

useEffect(() => {
  // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetch on mount
  if (user?.role === "admin") void refreshRuns();
}, [refreshRuns, user]);

  async function handleStartRun(source: AggregationSource) {
    setRunning(true);
    setError(null);
    try {
      await startJobAggregation([source]);
      toast.success("Aggregation run started.");
      await refreshRuns();
    } catch (err) {
      const detail =
        err instanceof ApiError && err.message ? err.message : null;
      const toastMsg = detail
        ? `Could not start job aggregation: ${detail}`
        : "Could not start job aggregation.";
      setError(
        detail
          ? `Could not start the aggregation: ${detail}`
          : "Could not start the aggregation. Check the source board details."
      );
      toast.error(toastMsg);
    } finally {
      setRunning(false);
    }
  }

  const summary = useMemo(() => {
    const sources = schedulerStatus?.sources ?? [];
    let enabled = 0;
    let healthy = 0;
    let attention = 0;
    let disabled = 0;
    for (const s of sources) {
      const bucket = getSourceBucket(s);
      if (bucket === "disabled") {
        disabled += 1;
      } else {
        enabled += 1;
        if (bucket === "healthy") healthy += 1;
        else attention += 1;
      }
    }
    const lastRun = runs[0] ?? null;
    return {
      total: sources.length,
      enabled,
      healthy,
      attention,
      disabled,
      lastRun,
    };
  }, [runs, schedulerStatus]);

  const lastAttemptBySource = useMemo(
    () => getLastAttemptBySource(runs),
    [runs]
  );

  if (authLoading || !user) return <DashboardSkeleton />;

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <header className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-sm font-medium text-brand">Admin</p>
            <h1 className="mt-1 text-2xl font-semibold text-foreground">
              Job aggregation
            </h1>
            <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
              Import company careers listings through ordered adapter chains. Public ATS APIs and page-based adapters are handled separately.
            </p>
          </div>
          <Link
            className="text-sm font-medium text-brand hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded"
            href="/jobs/aggregated"
          >
            View aggregated listings
          </Link>
        </header>

        {/* Summary strip */}
        <section
          aria-label="Aggregation summary"
          className="space-y-3 rounded-2xl border border-border bg-card p-4 shadow-sm"
        >
          <div className="flex flex-wrap gap-2">
            <StatChip label="Total sources" value={summary.total} loading={loading} />
            <StatChip label="Enabled" value={summary.enabled} loading={loading} />
            <StatChip label="Healthy" value={summary.healthy} loading={loading} />
            <StatChip label="Needs attention" value={summary.attention} loading={loading} />
            <StatChip label="Disabled" value={summary.disabled} loading={loading} />
            <StatChip
              label="Last run"
              value={
                summary.lastRun
                  ? `${summary.lastRun.status} · ${formatRelativeTime(summary.lastRun.created_at)}`
                  : "None yet"
              }
              loading={loading}
            />
          </div>

          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-border/60 pt-2.5 text-xs text-muted-foreground">
            <span>
              <span className="font-medium text-foreground">Next scheduled run:</span>{" "}
              {schedulerStatus?.next_scheduled_at
                ? new Date(schedulerStatus.next_scheduled_at).toLocaleString()
                : schedulerStatus?.scheduler_enabled
                  ? "Scheduler is starting"
                  : "Scheduler disabled"}
            </span>
            <span aria-hidden>·</span>
            <span>
              Startup aggregation {schedulerStatus?.run_on_startup ? "enabled" : "disabled"}
            </span>
            <span aria-hidden>·</span>
            <span>
              Startup cooldown {schedulerStatus?.startup_cooldown_minutes ?? 10} min
            </span>
          </div>
        </section>

        {error && (
          <p
            role="alert"
            className="rounded-xl border border-destructive/20 bg-destructive/10 p-3 text-sm text-destructive"
          >
            {error}
          </p>
        )}

        <ManualRunForm running={running} onStart={handleStartRun} />

        {loading ? (
          <section className="space-y-3">
            <Skeleton className="h-6 w-56 rounded-full" />
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {Array.from({ length: 6 }).map((_, idx) => (
                <div
                  key={idx}
                  className="rounded-2xl border border-border bg-card p-4 space-y-3"
                >
                  <Skeleton className="h-5 w-36 rounded-full" />
                  <Skeleton className="h-5 w-24 rounded-full" />
                  <Skeleton className="h-4 w-full rounded-full" />
                </div>
              ))}
            </div>
          </section>
        ) : schedulerStatus?.sources.length ? (
          <SourceCardList
            sources={schedulerStatus.sources}
            lastAttemptBySource={lastAttemptBySource}
          />
        ) : (
          <section className="rounded-2xl border border-dashed border-border bg-card/60 p-8 text-center text-sm text-muted-foreground">
            Koi configured company source nahi hai.
          </section>
        )}

        <RecentRunsList
          runs={runs}
          loading={loading}
          onRefresh={() => void refreshRuns()}
        />
      </div>
    </DashboardShell>
  );
}
