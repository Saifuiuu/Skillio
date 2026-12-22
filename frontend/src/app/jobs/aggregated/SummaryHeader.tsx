import Link from "next/link";
import StatChip from "@/components/ui/StatChip";
import { formatRelativeTime } from "./helpers";

export default function SummaryHeader({
  totalJobs,
  companyCount,
  latestSeenAt,
  loading,
  isAdmin,
}: {
  totalJobs: number;
  companyCount: number;
  latestSeenAt: string | null;
  loading: boolean;
  isAdmin: boolean;
}) {
  return (
    <header className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-sm font-medium text-brand">External job boards</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-foreground sm:text-3xl">
            Aggregated jobs
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
            Browse public IT openings collected from configured company career
            pages. Apply directly on the company&apos;s site.
          </p>
        </div>

        {isAdmin && (
          <Link
            href="/admin/job-aggregation"
            className="rounded text-sm font-medium text-brand hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Configure aggregation sources
          </Link>
        )}
      </div>

      <div className="flex flex-wrap gap-2" aria-label="Aggregated jobs summary">
        <StatChip label="Total jobs" value={totalJobs} loading={loading} />
        <StatChip label="Companies" value={companyCount} loading={loading} />
        {(loading || latestSeenAt) && (
          <StatChip
            label="Updated"
            value={latestSeenAt ? formatRelativeTime(latestSeenAt) : "—"}
            loading={loading}
          />
        )}
      </div>
    </header>
  );
}
