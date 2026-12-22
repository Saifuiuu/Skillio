"use client";

import { useState } from "react";
import { Building2, ChevronDown, ChevronUp } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { CompanyGroup } from "./helpers";
import JobCard from "./JobCard";

const INITIAL_JOBS_PER_COMPANY = 6;

export default function CompanySection({
  group,
  defaultExpanded,
  forceExpanded = false,
}: {
  group: CompanyGroup;
  defaultExpanded: boolean;
  forceExpanded?: boolean;
}) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const [showAllJobs, setShowAllJobs] = useState(false);

  const isOpen = forceExpanded || expanded;
  const panelId = `${group.anchorId}-panel`;
  const hasMore = group.jobs.length > INITIAL_JOBS_PER_COMPANY;
  const visibleJobs = showAllJobs
    ? group.jobs
    : group.jobs.slice(0, INITIAL_JOBS_PER_COMPANY);

  return (
    <section
      id={group.anchorId}
      className="scroll-mt-[calc(var(--nav-height)+5.5rem)] space-y-3"
      aria-labelledby={`${group.anchorId}-heading`}
    >
      <div className="flex items-center justify-between gap-3 rounded-2xl border border-border bg-card px-4 py-3 shadow-sm">
        <button
          type="button"
          aria-expanded={isOpen}
          aria-controls={panelId}
          disabled={forceExpanded}
          onClick={() => setExpanded((v) => !v)}
          className="flex min-w-0 flex-1 cursor-pointer items-center justify-between gap-3 rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-default"
        >
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="flex size-8 shrink-0 items-center justify-center rounded-xl bg-brand/10 text-brand">
              <Building2 className="size-4" aria-hidden />
            </span>
            <h2
              id={`${group.anchorId}-heading`}
              className="truncate text-lg font-semibold text-foreground"
            >
              {group.name}
            </h2>
            <span className="shrink-0 rounded-full border border-border bg-muted px-2.5 py-0.5 text-xs font-semibold text-muted-foreground">
              {group.jobs.length} {group.jobs.length === 1 ? "job" : "jobs"}
            </span>
          </div>

          {!forceExpanded && (
            <span className="shrink-0 text-muted-foreground">
              {isOpen ? (
                <ChevronUp className="size-4" aria-hidden />
              ) : (
                <ChevronDown className="size-4" aria-hidden />
              )}
            </span>
          )}
        </button>
      </div>

      {isOpen && (
        <div id={panelId} className="space-y-3">
          <div className="grid grid-cols-1 items-stretch gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {visibleJobs.map((job) => (
              <JobCard key={job.id} job={job} />
            ))}
          </div>

          {hasMore && (
            <div className="pt-1">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setShowAllJobs((v) => !v)}
              >
                {showAllJobs
                  ? "Show fewer"
                  : `Show all ${group.jobs.length} jobs`}
              </Button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
