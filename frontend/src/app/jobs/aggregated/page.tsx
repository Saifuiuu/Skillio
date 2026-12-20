"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import DashboardShell, { DashboardSkeleton } from "@/components/DashboardShell";
import { LinkButton } from "@/components/ui/button";
import { useAuth } from "@/components/AuthProvider";
import { listAggregatedJobs, type AggregatedJob } from "@/lib/api";

export default function AggregatedJobsPage() {
  const { user, loading: authLoading } = useAuth();
  const [jobs, setJobs] = useState<AggregatedJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const result = await listAggregatedJobs({ page_size: 50 });
      setJobs(result.items);
    } catch {
      setError("Could not load aggregated jobs.");
    } finally {
      setLoading(false);
    }
  }, []);

  // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetch on mount
useEffect(() => { void load(); }, [load]);

  if (authLoading) return <DashboardSkeleton />;

  return (
    <DashboardShell>
      <div className="mx-auto max-w-5xl space-y-6">
        <header>
          <p className="text-sm font-medium text-brand">External job boards</p>
          <h1 className="mt-1 text-2xl font-semibold text-foreground">Aggregated jobs</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Public listings from configured Greenhouse and Lever boards. Apply on the source site.
          </p>
        </header>
        {error && <p role="alert" className="rounded-xl bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}
        {loading ? <p className="text-sm text-muted-foreground">Loading jobs…</p> : jobs.length === 0 ? (
          <p className="rounded-2xl border border-border bg-card p-6 text-sm text-muted-foreground">
            No aggregated listings are available yet.
          </p>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {jobs.map((job) => (
              <article key={job.id} className="space-y-3 rounded-3xl border border-border bg-card p-5">
                <div>
                  <h2 className="text-lg font-semibold text-foreground">{job.title}</h2>
                  <p className="text-sm text-muted-foreground">{job.company_name} · {job.location}</p>
                </div>
                <p className="line-clamp-4 whitespace-pre-wrap text-sm text-muted-foreground">
                  {job.description || "No description provided."}
                </p>
                <LinkButton
                  href={job.apply_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  variant="brand"
                  size="sm"
                >
                  Apply on source site
                </LinkButton>
              </article>
            ))}
          </div>
        )}
        {user?.role === "admin" && (
          <Link className="text-sm font-medium text-brand underline" href="/admin/job-aggregation">
            Configure aggregation sources
          </Link>
        )}
      </div>
    </DashboardShell>
  );
}
