import { Clock, ExternalLink, MapPin } from "lucide-react";
import { Button, LinkButton } from "@/components/ui/button";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import type { AggregatedJob } from "@/lib/api";
import { formatRelativeTime, isSafeHttpUrl } from "./helpers";

export default function JobCard({ job }: { job: AggregatedJob }) {
  const safeUrl = isSafeHttpUrl(job.apply_url);
  const lastSeenLabel = job.last_seen_at
    ? formatRelativeTime(job.last_seen_at)
    : null;
  const hasDescription = Boolean(job.description && job.description.trim());

  return (
    <SurfaceCard className="flex h-full min-w-0 flex-col rounded-2xl p-4 md:p-5">
      <div className="min-w-0 space-y-1.5">
        <h3 className="text-base font-semibold leading-snug text-foreground break-words">
          {job.title}
        </h3>
        <p className="truncate text-xs font-medium text-muted-foreground">
          {job.company_name}
        </p>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-muted-foreground">
        <span className="inline-flex min-w-0 items-center gap-1">
          <MapPin className="size-3.5 shrink-0 text-brand" aria-hidden />
          <span className="truncate">{job.location || "Not specified"}</span>
        </span>

        {lastSeenLabel && (
          <span
            className="inline-flex items-center gap-1 whitespace-nowrap"
            title={`Last seen ${new Date(job.last_seen_at).toLocaleString()}`}
          >
            <Clock className="size-3.5 shrink-0" aria-hidden />
            <span>{lastSeenLabel}</span>
          </span>
        )}
      </div>

      {hasDescription && (
        <p className="mt-3 line-clamp-3 text-xs leading-relaxed text-muted-foreground">
          {job.description}
        </p>
      )}

      <div className="mt-auto pt-4">
        {safeUrl ? (
          <LinkButton
            href={job.apply_url}
            target="_blank"
            rel="noopener noreferrer"
            variant="brand"
            size="sm"
            className="w-full sm:w-auto"
          >
            <span>Apply</span>
            <ExternalLink className="size-3.5" aria-hidden />
          </LinkButton>
        ) : (
          <div className="space-y-1">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled
              className="w-full sm:w-auto"
            >
              Apply
            </Button>
            <p className="text-[11px] text-muted-foreground">
              External link unavailable
            </p>
          </div>
        )}
      </div>
    </SurfaceCard>
  );
}
