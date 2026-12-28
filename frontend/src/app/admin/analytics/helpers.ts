import type { ScraperSourceHealthStatus } from "@/lib/api";

const STATUS_LABELS: Record<string, string> = {
  applied: "Applied",
  under_review: "Under review",
  shortlisted: "Shortlisted",
  interview: "Interview",
  selected: "Selected",
  rejected: "Rejected",
  withdrawn: "Withdrawn",
  active: "Active",
  pending_verification: "Pending",
  suspended: "Suspended",
  closed_filled: "Closed / filled",
  inactive: "Inactive",
};

const ROLE_LABELS: Record<string, string> = {
  candidate: "Candidates",
  employer: "Employers",
  admin: "Admins",
  interviewer: "Interviewers",
};

const CATEGORY_LABELS: Record<string, string> = {
  frontend: "Frontend",
  backend: "Backend",
  fullstack: "Full stack",
  mobile: "Mobile",
  data_science: "Data science",
  devops: "DevOps",
  qa: "QA",
  security: "Security",
  other: "Other",
  Uncategorized: "Uncategorized",
};

export function formatEnumLabel(value: string): string {
  return (
    STATUS_LABELS[value] ??
    ROLE_LABELS[value] ??
    CATEGORY_LABELS[value] ??
    value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())
  );
}

export function formatSkillLabel(skill: string): string {
  if (!skill) return skill;
  return skill
    .split(/\s+/)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

export function formatTimestamp(iso: string | null): string {
  if (!iso) return "Never";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "Unknown";
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export const SCRAPER_STATUS_META: Record<
  ScraperSourceHealthStatus,
  { label: string; badgeClass: string }
> = {
  healthy: {
    label: "Healthy",
    badgeClass:
      "bg-emerald-500/12 text-emerald-700 ring-1 ring-emerald-500/25 dark:text-emerald-300",
  },
  needs_attention: {
    label: "Needs attention",
    badgeClass:
      "bg-amber-500/12 text-amber-800 ring-1 ring-amber-500/25 dark:text-amber-300",
  },
  needs_config: {
    label: "Needs setup",
    badgeClass:
      "bg-sky-500/12 text-sky-700 ring-1 ring-sky-500/25 dark:text-sky-300",
  },
  paused: {
    label: "Paused",
    badgeClass:
      "bg-rose-500/12 text-rose-700 ring-1 ring-rose-500/25 dark:text-rose-300",
  },
  disabled: {
    label: "Disabled",
    badgeClass: "bg-muted text-muted-foreground ring-1 ring-border",
  },
};
