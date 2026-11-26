"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { inputClass } from "@/components/AuthCard";
import DashboardShell, { DashboardSkeleton } from "@/components/DashboardShell";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/AuthProvider";
import { useToast } from "@/components/ToastProvider";
import {
  listJobAggregationRuns,
  startJobAggregation,
  type AggregationRun,
  type AggregationSource,
} from "@/lib/api";

const EMPTY_SOURCE: AggregationSource = {
  provider: "greenhouse",
  board: "",
  company_name: "",
};

export default function JobAggregationPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const { toast } = useToast();
  const [source, setSource] = useState(EMPTY_SOURCE);
  const [runs, setRuns] = useState<AggregationRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!authLoading && !user) router.replace("/login");
    if (!authLoading && user && user.role !== "admin") router.replace("/dashboard");
  }, [authLoading, router, user]);

  const refreshRuns = useCallback(async () => {
    try {
      setRuns(await listJobAggregationRuns());
      setError(null);
    } catch {
      setError("Could not load aggregation runs.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user?.role === "admin") void refreshRuns();
  }, [refreshRuns, user]);

  async function startRun(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setRunning(true);
    setError(null);
    try {
      await startJobAggregation([source]);
      toast.success("Aggregation run started.");
      await refreshRuns();
    } catch {
      setError("Could not start the aggregation. Check the source board details.");
      toast.error("Could not start job aggregation.");
    } finally {
      setRunning(false);
    }
  }

  if (authLoading || !user) return <DashboardSkeleton />;

  return (
    <DashboardShell>
      <div className="mx-auto max-w-4xl space-y-6">
        <header className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-sm font-medium text-brand">Admin</p>
            <h1 className="mt-1 text-2xl font-semibold text-foreground">Job aggregation</h1>
            <p className="mt-2 text-sm text-muted-foreground">
              Import public board listings. Requests are restricted to Greenhouse and Lever APIs and obey each host&apos;s robots.txt.
            </p>
          </div>
          <Link className="text-sm font-medium text-brand underline" href="/jobs/aggregated">
            View aggregated listings
          </Link>
        </header>

        <form onSubmit={startRun} className="space-y-4 rounded-3xl border border-border bg-card p-6">
          <h2 className="font-semibold text-foreground">Run a source adapter</h2>
          <div className="grid gap-4 sm:grid-cols-3">
            <label className="space-y-1.5 text-sm font-medium">
              Provider
              <select className={inputClass} value={source.provider}
                onChange={(event) => setSource({ ...source, provider: event.target.value as AggregationSource["provider"] })}>
                <option value="greenhouse">Greenhouse</option>
                <option value="lever">Lever</option>
              </select>
            </label>
            <label className="space-y-1.5 text-sm font-medium">
              Board/site identifier
              <input required className={inputClass} value={source.board} maxLength={100}
                pattern="[A-Za-z0-9_-]+"
                onChange={(event) => setSource({ ...source, board: event.target.value })} />
            </label>
            <label className="space-y-1.5 text-sm font-medium">
              Company name
              <input required className={inputClass} value={source.company_name} maxLength={200}
                onChange={(event) => setSource({ ...source, company_name: event.target.value })} />
            </label>
          </div>
          <Button type="submit" variant="brand" loading={running}>Start aggregation</Button>
        </form>

        {error && <p role="alert" className="rounded-xl bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold text-foreground">Recent runs</h2>
            <Button variant="outline" size="sm" onClick={() => void refreshRuns()}>Refresh</Button>
          </div>
          {loading ? <p className="text-sm text-muted-foreground">Loading runs…</p> : runs.length === 0 ? (
            <p className="rounded-2xl border border-border bg-card p-5 text-sm text-muted-foreground">No aggregation runs yet.</p>
          ) : runs.map((run) => (
            <article key={run.id} className="space-y-2 rounded-2xl border border-border bg-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-medium text-foreground">{run.status} · {run.imported_count} listing(s) processed</p>
                <time className="text-xs text-muted-foreground">{new Date(run.created_at).toLocaleString()}</time>
              </div>
              <p className="break-all text-xs text-muted-foreground">Run {run.id}</p>
              {run.error && <p className="text-sm text-destructive">{run.error}</p>}
              {run.source_results.map((result, index) => (
                <p key={`${result.provider}-${result.board}-${index}`} className="text-sm text-muted-foreground">
                  {result.provider}/{result.board}: {result.status}
                  {result.imported !== undefined ? ` (${result.imported} processed)` : ""}
                  {result.error ? ` — ${result.error}` : ""}
                </p>
              ))}
            </article>
          ))}
        </section>
      </div>
    </DashboardShell>
  );
}
