import type { AggregatedJob } from "@/lib/api";

export interface CompanyGroup {
  key: string;
  name: string;
  anchorId: string;
  jobs: AggregatedJob[];
}

export function normalizeCompanyKey(name: string): string {
  return name.trim().toLowerCase();
}

export function companyAnchorId(key: string): string {
  const slug = key.replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  return `company-${slug || "unknown"}`;
}

export function isSafeHttpUrl(raw?: string | null): boolean {
  if (!raw || !raw.trim()) return false;
  try {
    const parsed = new URL(raw.trim());
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

export function formatRelativeTime(iso?: string | null): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";

  const diffSeconds = Math.floor((Date.now() - date.getTime()) / 1000);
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

export function getLatestSeenAt(jobs: AggregatedJob[]): string | null {
  let latest: string | null = null;
  let latestMs = -Infinity;
  for (const job of jobs) {
    if (!job.last_seen_at) continue;
    const ms = new Date(job.last_seen_at).getTime();
    if (!Number.isNaN(ms) && ms > latestMs) {
      latestMs = ms;
      latest = job.last_seen_at;
    }
  }
  return latest;
}

export function groupJobsByCompany(jobs: AggregatedJob[]): CompanyGroup[] {
  const map = new Map<string, CompanyGroup>();
  for (const job of jobs) {
    const displayName = job.company_name.trim() || "Unknown company";
    const key = normalizeCompanyKey(displayName);
    let group = map.get(key);
    if (!group) {
      group = {
        key,
        name: displayName,
        anchorId: companyAnchorId(key),
        jobs: [],
      };
      map.set(key, group);
    }
    group.jobs.push(job);
  }
  return Array.from(map.values()).sort((a, b) => {
    const diff = b.jobs.length - a.jobs.length;
    if (diff !== 0) return diff;
    return a.name.localeCompare(b.name);
  });
}

export function collectLocations(jobs: AggregatedJob[]): string[] {
  const map = new Map<string, string>();
  for (const job of jobs) {
    const trimmed = job.location.trim();
    if (!trimmed) continue;
    const key = trimmed.toLowerCase();
    if (!map.has(key)) map.set(key, trimmed);
  }
  return Array.from(map.values()).sort((a, b) => a.localeCompare(b));
}

export function filterJobs(
  jobs: AggregatedJob[],
  query: string,
  location: string
): AggregatedJob[] {
  const q = query.trim().toLowerCase();
  const loc = location.trim().toLowerCase();

  return jobs.filter((job) => {
    if (loc && job.location.trim().toLowerCase() !== loc) {
      return false;
    }
    if (!q) return true;
    return (
      job.title.toLowerCase().includes(q) ||
      job.location.toLowerCase().includes(q) ||
      job.company_name.toLowerCase().includes(q)
    );
  });
}
