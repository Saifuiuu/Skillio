"use client";

import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { Loader2, Search, X } from "lucide-react";
import { inputClass } from "@/components/AuthCard";
import DashboardShell, { DashboardSkeleton } from "@/components/DashboardShell";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/components/AuthProvider";
import { listAggregatedJobs, type AggregatedJob } from "@/lib/api";
import CompanyIndex from "./CompanyIndex";
import CompanySection from "./CompanySection";
import {
  collectLocations,
  filterJobs,
  getLatestSeenAt,
  groupJobsByCompany,
} from "./helpers";
import SummaryHeader from "./SummaryHeader";

const PAGE_SIZE = 50;
const MAX_PAGES = 20;

export default function AggregatedJobsPage() {
  const { user, loading: authLoading } = useAuth();
  const [jobs, setJobs] = useState<AggregatedJob[]>([]);
  const [apiTotal, setApiTotal] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadedPages, setLoadedPages] = useState(0);
  const [hitCap, setHitCap] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState("");
  const [locationFilter, setLocationFilter] = useState("");
  const [selectedCompany, setSelectedCompany] = useState("all");

  const loadRunRef = useRef(0);
  const searchId = useId();
  const locationId = useId();

  const load = useCallback(async () => {
    const runId = ++loadRunRef.current;
    setError(null);
    setHitCap(false);
    setLoading(true);
    setLoadingMore(false);

    try {
      const seenIds = new Set<string>();
      const collected: AggregatedJob[] = [];
      let totalFromApi = 0;

      for (let page = 1; page <= MAX_PAGES; page += 1) {
        const result = await listAggregatedJobs({ page, page_size: PAGE_SIZE });
        if (loadRunRef.current !== runId) return;

        totalFromApi = result.total;
        for (const item of result.items) {
          if (!seenIds.has(item.id)) {
            seenIds.add(item.id);
            collected.push(item);
          }
        }

        setJobs([...collected]);
        setApiTotal(totalFromApi);
        setLoadedPages(page);

        if (page === 1) {
          setLoading(false);
        }

        const hasMore =
          result.items.length > 0 &&
          collected.length < totalFromApi &&
          result.items.length === PAGE_SIZE;

        if (!hasMore) {
          setLoadingMore(false);
          setHitCap(false);
          return;
        }

        if (page === MAX_PAGES) {
          setLoadingMore(false);
          setHitCap(collected.length < totalFromApi);
          return;
        }

        setLoadingMore(true);
      }
    } catch {
      if (loadRunRef.current !== runId) return;
      setError("Could not load aggregated jobs.");
    } finally {
      if (loadRunRef.current === runId) {
        setLoading(false);
        setLoadingMore(false);
      }
    }
  }, []);

  // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetch on mount
useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    return () => {
      loadRunRef.current += 1;
    };
  }, []);

  const locations = useMemo(() => collectLocations(jobs), [jobs]);
  const latestSeenAt = useMemo(() => getLatestSeenAt(jobs), [jobs]);
  const allGroups = useMemo(() => groupJobsByCompany(jobs), [jobs]);

  const filteredJobs = useMemo(
    () => filterJobs(jobs, query, locationFilter),
    [jobs, query, locationFilter]
  );

  const filteredGroups = useMemo(
    () => groupJobsByCompany(filteredJobs),
    [filteredJobs]
  );

  const visibleGroups = useMemo(() => {
    if (selectedCompany === "all") return filteredGroups;
    return filteredGroups.filter((group) => group.key === selectedCompany);
  }, [filteredGroups, selectedCompany]);

  const hasFilters = Boolean(
    query.trim() || locationFilter || selectedCompany !== "all"
  );

  const totalDisplay = apiTotal ?? jobs.length;

  function handleSelectCompany(companyKey: string) {
    setSelectedCompany(companyKey);
    if (companyKey !== "all") {
      const target = filteredGroups.find((g) => g.key === companyKey);
      if (target) {
        requestAnimationFrame(() => {
          document
            .getElementById(target.anchorId)
            ?.scrollIntoView({ behavior: "smooth", block: "start" });
        });
      }
    }
  }

  function clearFilters() {
    setQuery("");
    setLocationFilter("");
    setSelectedCompany("all");
  }

  if (authLoading) return <DashboardSkeleton />;

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <SummaryHeader
          totalJobs={totalDisplay}
          companyCount={allGroups.length}
          latestSeenAt={latestSeenAt}
          loading={loading}
          isAdmin={user?.role === "admin"}
        />

        {error && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-destructive/20 bg-destructive/10 p-4 text-sm text-destructive"
          >
            <span>{error}</span>
            <Button variant="outline" size="sm" onClick={() => void load()}>
              Retry
            </Button>
          </div>
        )}

        {loadingMore && (
          <div
            role="status"
            className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3.5 py-1.5 text-xs font-medium text-muted-foreground shadow-sm"
          >
            <Loader2 className="size-3.5 animate-spin text-brand" aria-hidden />
            <span>
              Loading more jobs… ({jobs.length} of {totalDisplay}, page{" "}
              {loadedPages}/{MAX_PAGES})
            </span>
          </div>
        )}

        {hitCap && !loadingMore && (
          <p
            role="status"
            className="rounded-xl border border-amber-500/25 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-900 dark:text-amber-200"
          >
            Showing the first {jobs.length} of {totalDisplay} jobs (maximum{" "}
            {MAX_PAGES} pages loaded). Use more specific searches once server-side
            filtering is available.
          </p>
        )}

        {/* Search & Location Filter Bar */}
        {!loading && jobs.length > 0 && (
          <section
            aria-label="Filter aggregated jobs"
            className="flex flex-col gap-3 rounded-2xl border border-border bg-card p-4 shadow-sm sm:flex-row sm:items-end"
          >
            <div className="flex-1 space-y-1.5">
              <label
                htmlFor={searchId}
                className="text-xs font-medium text-muted-foreground"
              >
                Search jobs
              </label>
              <div className="relative">
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
                  aria-hidden
                />
                <input
                  id={searchId}
                  type="search"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="Title, company, or location…"
                  className={`${inputClass} pl-9`}
                />
              </div>
            </div>

            <div className="w-full space-y-1.5 sm:w-56">
              <label
                htmlFor={locationId}
                className="text-xs font-medium text-muted-foreground"
              >
                Location
              </label>
              <select
                id={locationId}
                value={locationFilter}
                onChange={(event) => setLocationFilter(event.target.value)}
                className={inputClass}
              >
                <option value="">All locations</option>
                {locations.map((loc) => (
                  <option key={loc} value={loc}>
                    {loc}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-center justify-between gap-3 sm:justify-end sm:pb-1">
              <span className="whitespace-nowrap text-xs font-medium text-muted-foreground">
                {selectedCompany === "all"
                  ? filteredJobs.length
                  : visibleGroups.reduce((sum, g) => sum + g.jobs.length, 0)}{" "}
                jobs match
              </span>
              {hasFilters && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={clearFilters}
                  className="gap-1"
                >
                  <X className="size-3.5" aria-hidden />
                  <span>Clear filters</span>
                </Button>
              )}
            </div>
          </section>
        )}

        {/* Sticky company index */}
        {!loading && filteredGroups.length > 0 && (
          <CompanyIndex
            groups={filteredGroups}
            totalCount={filteredJobs.length}
            selectedCompany={selectedCompany}
            onSelect={handleSelectCompany}
          />
        )}

        {/* Loading skeletons */}
        {loading && (
          <div className="space-y-6" aria-busy="true" aria-label="Loading jobs">
            {Array.from({ length: 2 }).map((_, sectionIdx) => (
              <div key={sectionIdx} className="space-y-3">
                <Skeleton className="h-14 w-full rounded-2xl" />
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {Array.from({ length: 3 }).map((_, cardIdx) => (
                    <div
                      key={cardIdx}
                      className="space-y-3 rounded-2xl border border-border bg-card p-5"
                    >
                      <Skeleton className="h-5 w-4/5 rounded-full" />
                      <Skeleton className="h-3.5 w-1/2 rounded-full" />
                      <Skeleton className="h-3.5 w-2/3 rounded-full" />
                      <Skeleton className="mt-4 h-8 w-24 rounded-full" />
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Empty state: no jobs at all */}
        {!loading && !error && jobs.length === 0 && (
          <div className="rounded-2xl border border-dashed border-border bg-card/60 p-10 text-center">
            <h2 className="text-base font-semibold text-foreground">
              No aggregated jobs yet
            </h2>
            <p className="mt-1.5 text-sm text-muted-foreground">
              Public listings from configured company career pages will appear
              here once aggregation runs.
            </p>
          </div>
        )}

        {/* Empty state: filters returned nothing */}
        {!loading && jobs.length > 0 && visibleGroups.length === 0 && (
          <div className="rounded-2xl border border-dashed border-border bg-card/60 p-10 text-center space-y-3">
            <h2 className="text-base font-semibold text-foreground">
              No jobs match your filters
            </h2>
            <p className="text-sm text-muted-foreground">
              Try a different search term, location, or company filter.
            </p>
            <Button type="button" variant="outline" size="sm" onClick={clearFilters}>
              Clear filters
            </Button>
          </div>
        )}

        {/* Grouped company sections */}
        {!loading && visibleGroups.length > 0 && (
          <div className="space-y-6">
            {visibleGroups.map((group, idx) => (
              <CompanySection
                key={group.key}
                group={group}
                defaultExpanded={filteredGroups.length <= 6 || idx < 3}
                forceExpanded={selectedCompany !== "all"}
              />
            ))}
          </div>
        )}
      </div>
    </DashboardShell>
  );
}
