import type {
  AggregationRun,
  AggregationSource,
  AggregationSourceStatus,
} from "@/lib/api";

export type SourceFilter = "all" | "attention" | "healthy" | "disabled";
export type SourceHealth = "healthy" | "attention" | "failed" | "disabled";

export const PROVIDER_HELPERS: Record<
  AggregationSource["provider"],
  { label: string; placeholder: string; helper: string }
> = {
  greenhouse: {
    label: "Greenhouse",
    placeholder: "acme",
    helper: "Enter only the identifier from boards.greenhouse.io/<identifier>",
  },
  lever: {
    label: "Lever",
    placeholder: "acme",
    helper: "Enter only the identifier from jobs.lever.co/<identifier>",
  },
  ashby: {
    label: "Ashby",
    placeholder: "acme",
    helper: "Enter only the identifier from jobs.ashbyhq.com/<identifier>",
  },
  smartrecruiters: {
    label: "SmartRecruiters",
    placeholder: "AcmeCorp",
    helper: "Enter only the identifier from jobs.smartrecruiters.com/<identifier>",
  },
  workable: {
    label: "Workable",
    placeholder: "acme",
    helper: "Enter only the identifier from apply.workable.com/<identifier>",
  },
  recruitee: {
    label: "Recruitee",
    placeholder: "acme",
    helper: "Enter only the identifier from <identifier>.recruitee.com",
  },
};

export function validateManualSource(source: AggregationSource): {
  board?: string;
  company_name?: string;
} {
  const errors: { board?: string; company_name?: string } = {};
  const board = source.board.trim();
  const companyName = source.company_name.trim();

  if (!board) {
    errors.board = "Board identifier is required.";
  } else if (
    /http/i.test(board) ||
    board.includes("/") ||
    board.includes("<") ||
    board.includes(">") ||
    /\s/.test(board)
  ) {
    errors.board = "Enter only the identifier, not the full link";
  } else if (!/^[A-Za-z0-9_-]+$/.test(board)) {
    errors.board = "Use only letters, numbers, underscores (_) or hyphens (-).";
  }

  if (!companyName) {
    errors.company_name = "Company name is required.";
  }

  return errors;
}

export function summarizeAggregationError(raw?: string | null): string {
  if (!raw || !raw.trim()) return "Error (show details)";
  const msg = raw.toLowerCase();

  if (
    msg.includes("playwright is not installed") ||
    msg.includes("executable doesn't exist") ||
    msg.includes("no module named 'playwright'")
  ) {
    return "Playwright not installed";
  }
  if (
    msg.includes("undefinedcolumn") ||
    /column .+ does not exist/.test(msg)
  ) {
    return "Database column missing";
  }
  if (msg.includes("blocked_by_robots") || msg.includes("robots.txt")) {
    return "Blocked by robots.txt";
  }
  if (
    msg.includes("needs configuration") ||
    msg.includes("needs_config") ||
    msg.includes("not configured") ||
    msg.includes("endpoint or field mapping")
  ) {
    return "Needs configuration";
  }
  if (msg.includes("timed out") || msg.includes("timeout")) {
    return "Request timed out";
  }
  if (msg.includes("429") || msg.includes("rate-limit") || msg.includes("rate limit")) {
    return "Rate limited (HTTP 429)";
  }
  if (msg.includes("http 404") || msg.includes("status 404")) {
    return "Endpoint not found (HTTP 404)";
  }
  if (msg.includes("http 403") || msg.includes("http 401")) {
    return "Access denied (HTTP 401/403)";
  }
  if (/http 5\d\d/.test(msg)) {
    return "Source server error (5xx)";
  }
  if (msg.includes("circuit breaker")) {
    return "Paused (circuit breaker)";
  }
  if (
    msg.includes("returned zero jobs") ||
    msg.includes("zero it-domain jobs") ||
    msg.includes("zero valid jobs") ||
    msg.includes("no valid job") ||
    msg.includes("no jobposting") ||
    msg.includes("no jobs matched")
  ) {
    return "No matching jobs found";
  }
  if (msg.includes("unexpected") || msg.includes("json mapping")) {
    return "Unexpected response format";
  }
  if (
    msg.includes("sqlalchemy") ||
    msg.includes("psycopg") ||
    msg.includes("programmingerror") ||
    msg.includes("operationalerror") ||
    msg.includes("integrityerror")
  ) {
    return "Database error";
  }
  if (msg.includes("every configured source failed")) {
    return "All configured sources failed";
  }
  return "Error (show details)";
}

export function truncateError(raw: string, maxLength = 120): string {
  const trimmed = raw.trim();
  if (trimmed.length <= maxLength) return trimmed;
  return `${trimmed.slice(0, maxLength)}…`;
}

export function formatRelativeTime(iso?: string | null): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";

  const diffSeconds = Math.floor((Date.now() - date.getTime()) / 1000);
  if (diffSeconds < 0) return "just now";
  if (diffSeconds < 60) return "just now";

  const diffMinutes = Math.floor(diffSeconds / 60);
  if (diffMinutes < 60) {
    return diffMinutes === 1 ? "1 min ago" : `${diffMinutes} min ago`;
  }

  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) {
    return diffHours === 1 ? "1 hour ago" : `${diffHours} hours ago`;
  }

  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 30) {
    return diffDays === 1 ? "1 day ago" : `${diffDays} days ago`;
  }

  return date.toLocaleDateString();
}

export function formatDuration(ms?: number): string {
  if (ms === undefined || Number.isNaN(ms)) return "—";
  if (ms < 1000) return `${ms} ms`;
  const seconds = ms / 1000;
  if (seconds < 60) return `${seconds.toFixed(1)} s`;
  const mins = Math.floor(seconds / 60);
  const rem = Math.round(seconds % 60);
  return `${mins}m ${rem}s`;
}

export function getSourceBucket(source: AggregationSourceStatus): Exclude<SourceFilter, "all"> {
  if (!source.enabled || source.is_paused) return "disabled";
  if (source.needs_attention || source.consecutive_failures > 0) return "attention";
  return "healthy";
}

export function getSourceHealth(source: AggregationSourceStatus): SourceHealth {
  if (!source.enabled || source.is_paused) return "disabled";
  if (source.consecutive_failures >= 3) return "failed";
  if (source.needs_attention || source.consecutive_failures > 0) return "attention";
  return "healthy";
}

export function sortSources(sources: AggregationSourceStatus[]): AggregationSourceStatus[] {
  const rank: Record<SourceHealth, number> = {
    failed: 0,
    attention: 1,
    healthy: 2,
    disabled: 3,
  };
  return [...sources].sort((a, b) => {
    const diff = rank[getSourceHealth(a)] - rank[getSourceHealth(b)];
    if (diff !== 0) return diff;
    return a.name.localeCompare(b.name);
  });
}

export function getRunSourceCounts(run: AggregationRun): { ok: number; failed: number } {
  let ok = 0;
  let failed = 0;
  for (const result of run.source_results) {
    if (result.status === "succeeded") ok += 1;
    else if (
      result.status === "failed" ||
      result.status === "blocked_by_robots" ||
      result.status === "needs_attention"
    ) {
      failed += 1;
    }
  }
  return { ok, failed };
}

export function getLastAttemptBySource(runs: AggregationRun[]): Record<string, string> {
  const map: Record<string, string> = {};
  for (const run of runs) {
    const stamp = run.completed_at ?? run.started_at ?? run.created_at;
    for (const result of run.source_results) {
      if (!result.source_id) continue;
      const existing = map[result.source_id];
      if (!existing || new Date(stamp).getTime() > new Date(existing).getTime()) {
        map[result.source_id] = stamp;
      }
    }
  }
  return map;
}
