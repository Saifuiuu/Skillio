"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { inputClass } from "@/components/AuthCard";
import PublicShell from "@/components/PublicShell";
import { Button, LinkButton } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Loader2, Search, Sparkles } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { useMatchResume } from "@/components/matching/useMatchResume";
import {
  formatPostedDate,
  formatSalary,
  JOB_CATEGORIES,
  JOB_TYPES,
  labelJobType,
  labelWorkMode,
  WORK_MODES,
} from "@/lib/jobs";
import {
  listAggregatedJobs,
  listJobs,
  type AggregatedJob,
  type Job,
  type JobCategory,
  type JobType,
  type WorkMode,
} from "@/lib/api";

const PAGE_SIZE = 10;

export default function JobsPage() {
  const { user } = useAuth();
  const { hasParsedCV } = useMatchResume();
  const [q, setQ] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [location, setLocation] = useState("");
  const [category, setCategory] = useState<JobCategory | "">("");
  const [jobType, setJobType] = useState<JobType | "">("");
  const [workMode, setWorkMode] = useState<WorkMode | "">("");
  const [skills, setSkills] = useState("");
  const [experience, setExperience] = useState("");
  const [salaryMin, setSalaryMin] = useState("");
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<Job[]>([]);
  const [aggregatedItems, setAggregatedItems] = useState<AggregatedJob[]>([]);
  const [aggregatedLoading, setAggregatedLoading] = useState(true);
  const [aggregatedError, setAggregatedError] = useState<string | null>(null);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function loadAggregatedJobs() {
      try {
        const result = await listAggregatedJobs({ page_size: 5 });
        if (!cancelled) setAggregatedItems(result.items);
      } catch {
        if (!cancelled) setAggregatedError("Could not load external company listings.");
      } finally {
        if (!cancelled) setAggregatedLoading(false);
      }
    }

    void loadAggregatedJobs();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedQ(q.trim());
      setPage(1);
    }, 400);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      await Promise.resolve();
      if (cancelled) return;
      setLoading(true);
      setError(null);
      try {
        const res = await listJobs({
          q: debouncedQ || undefined,
          location: location.trim() || undefined,
          category: category || undefined,
          job_type: jobType || undefined,
          work_mode: workMode || undefined,
          skills: skills.trim() || undefined,
          experience: experience === "" ? undefined : Number(experience),
          salary_min: salaryMin === "" ? undefined : Number(salaryMin),
          page,
          page_size: PAGE_SIZE,
        });
        if (cancelled) return;
        setItems(res.items);
        setTotal(res.total);
      } catch {
        if (cancelled) return;
        setError("Something went wrong. Please try again.");
        setItems([]);
        setTotal(0);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, [
    debouncedQ,
    location,
    category,
    jobType,
    workMode,
    skills,
    experience,
    salaryMin,
    page,
  ]);

  function resetPage() {
    setPage(1);
  }

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <PublicShell>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-3xl font-semibold tracking-tight text-foreground">
              Browse jobs
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Search IT roles across Pakistan and remote teams.
            </p>
          </div>
          <LinkButton href="/dashboard" variant="secondary">
            Dashboard
          </LinkButton>
        </div>

        {user?.role === "candidate" && hasParsedCV && (
          <div className="mt-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-2xl border border-brand/20 bg-brand/5 px-4 py-2.5 text-xs sm:text-sm">
            <div className="flex items-center gap-2 text-foreground font-medium">
              <Sparkles className="size-4 text-brand shrink-0" aria-hidden />
              <span>Looking for roles tailored to your background?</span>
            </div>
            <Link
              href="/candidate/recommendations"
              className="font-medium text-brand hover:underline underline-offset-2 shrink-0"
            >
              See jobs matched to your CV →
            </Link>
          </div>
        )}

        <div className="mt-6 grid gap-3 rounded-3xl border border-border bg-card p-4 md:grid-cols-2 lg:grid-cols-3">
          <input
            className={inputClass}
            placeholder="Search title or description"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <input
            className={inputClass}
            placeholder="Location"
            value={location}
            onChange={(e) => {
              setLocation(e.target.value);
              resetPage();
            }}
          />
          <input
            className={inputClass}
            placeholder="Skills (comma separated)"
            value={skills}
            onChange={(e) => {
              setSkills(e.target.value);
              resetPage();
            }}
          />
          <select
            className={inputClass}
            value={category}
            onChange={(e) => {
              setCategory(e.target.value as JobCategory | "");
              resetPage();
            }}
          >
            <option value="">All categories</option>
            {JOB_CATEGORIES.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <select
            className={inputClass}
            value={jobType}
            onChange={(e) => {
              setJobType(e.target.value as JobType | "");
              resetPage();
            }}
          >
            <option value="">All job types</option>
            {JOB_TYPES.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <select
            className={inputClass}
            value={workMode}
            onChange={(e) => {
              setWorkMode(e.target.value as WorkMode | "");
              resetPage();
            }}
          >
            <option value="">All work modes</option>
            {WORK_MODES.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <input
            type="number"
            min={0}
            className={inputClass}
            placeholder="Experience (years)"
            value={experience}
            onChange={(e) => {
              setExperience(e.target.value);
              resetPage();
            }}
          />
          <input
            type="number"
            min={0}
            className={inputClass}
            placeholder="Min salary"
            value={salaryMin}
            onChange={(e) => {
              setSalaryMin(e.target.value);
              resetPage();
            }}
          />
        </div>

        <section className="mt-8 space-y-3" aria-labelledby="external-jobs-heading">
          <div className="flex flex-wrap items-end justify-between gap-2">
            <div>
              <h2 id="external-jobs-heading" className="text-xl font-semibold text-foreground">
                Jobs from company career sites
              </h2>
              <p className="text-sm text-muted-foreground">
                External listings are applied to on the original company site.
              </p>
            </div>
            <Link href="/jobs/aggregated" className="text-sm font-medium text-brand hover:underline">
              View all external jobs
            </Link>
          </div>
          {aggregatedError && (
            <p role="alert" className="rounded-2xl border border-destructive/20 bg-destructive/10 p-4 text-sm text-destructive">
              {aggregatedError}
            </p>
          )}
          {aggregatedLoading ? (
            <p className="text-sm text-muted-foreground">Loading external listings…</p>
          ) : aggregatedError ? null : aggregatedItems.length === 0 ? (
            <p className="rounded-2xl border border-border bg-card p-4 text-sm text-muted-foreground">
              No external listings are available yet.
            </p>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {aggregatedItems.map((job) => (
                <article key={job.id} className="rounded-2xl border border-border bg-card p-4">
                  <h3 className="font-semibold text-foreground">{job.title}</h3>
                  <p className="mt-1 text-sm text-muted-foreground">
                    {job.company_name} · {job.location}
                  </p>
                  <a
                    href={job.apply_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="mt-3 inline-block text-sm font-medium text-brand hover:underline"
                  >
                    Apply on company site
                  </a>
                </article>
              ))}
            </div>
          )}
        </section>

        <div className="mt-6 space-y-3">
          {loading && items.length === 0 && (
            <div className="space-y-3">
              {Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="rounded-3xl border border-border bg-card p-5 space-y-3">
                  <div className="flex items-start justify-between gap-3">
                    <div className="space-y-2">
                      <Skeleton className="h-5 w-56" />
                      <Skeleton className="h-4 w-36" />
                    </div>
                    <Skeleton className="h-7 w-20 rounded-full" />
                  </div>
                  <div className="flex gap-2 pt-1">
                    <Skeleton className="h-6 w-20 rounded-full" />
                    <Skeleton className="h-6 w-24 rounded-full" />
                  </div>
                </div>
              ))}
            </div>
          )}

          {loading && items.length > 0 && (
            <div className="flex items-center gap-2 px-1 text-xs text-muted-foreground">
              <Loader2 className="size-3.5 animate-spin text-brand" />
              <span>Updating results…</span>
            </div>
          )}

          {!loading && error && (
            <p className="rounded-2xl border border-destructive/20 bg-destructive/10 p-4 text-sm text-destructive">
              {error}
            </p>
          )}

          {!loading && !error && items.length === 0 && (
            <div className="rounded-3xl border border-border bg-card p-10 text-center space-y-3">
              <div className="mx-auto flex size-10 items-center justify-center rounded-full bg-muted text-muted-foreground">
                <Search className="size-5" />
              </div>
              <h3 className="text-base font-semibold text-foreground">No open roles found</h3>
              <p className="text-sm text-muted-foreground max-w-sm mx-auto">
                Try clearing your search terms or relaxing category filters.
              </p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setQ("");
                  setLocation("");
                  setCategory("");
                  setJobType("");
                  setWorkMode("");
                  setSkills("");
                  setExperience("");
                  setSalaryMin("");
                }}
                className="rounded-full"
              >
                Clear all filters
              </Button>
            </div>
          )}

          {!error &&
            items.length > 0 &&
            items.map((job) => (
              <Link
                key={job.id}
                href={`/jobs/${job.id}`}
                className="card-interactive block rounded-3xl border border-border bg-card p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h2 className="text-lg font-semibold text-foreground">{job.title}</h2>
                    <p className="text-sm text-muted-foreground">
                      {job.company_name} · {job.location}
                    </p>
                  </div>
                  <p className="text-xs text-muted-foreground">{formatPostedDate(job.created_at)}</p>
                </div>
                <p className="mt-2 text-sm text-foreground/80">
                  {labelJobType(job.job_type)} · {labelWorkMode(job.work_mode)} ·{" "}
                  {formatSalary(job)}
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {job.skills.slice(0, 8).map((skill) => (
                    <span
                      key={skill}
                      className="rounded-full bg-muted px-2.5 py-0.5 text-xs text-foreground/80"
                    >
                      {skill}
                    </span>
                  ))}
                </div>
              </Link>
            ))}
        </div>

        {!loading && total > PAGE_SIZE && (
          <div className="mt-6 flex items-center justify-between">
            <button
              type="button"
              disabled={page <= 1}
              className="rounded-full border border-border px-3.5 py-1.5 text-sm font-medium transition-all duration-150 hover:bg-muted active:scale-95 cursor-pointer disabled:cursor-not-allowed disabled:opacity-50"
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Previous
            </button>
            <p className="text-sm text-muted-foreground">
              Page {page} of {totalPages}
            </p>
            <button
              type="button"
              disabled={page >= totalPages}
              className="rounded-full border border-border px-3.5 py-1.5 text-sm font-medium transition-all duration-150 hover:bg-muted active:scale-95 cursor-pointer disabled:cursor-not-allowed disabled:opacity-50"
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </button>
          </div>
        )}
    </PublicShell>
  );
}
