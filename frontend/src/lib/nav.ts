import type { LucideIcon } from "lucide-react";
import {
  BarChart3,
  Briefcase,
  Building2,
  CalendarDays,
  ClipboardList,
  FileText,
  LayoutDashboard,
  Rss,
  Search,
  ShieldCheck,
  Sparkles,
  UserCircle2,
  Users,
} from "lucide-react";
import type { Role } from "@/lib/api";

export type NavItem = {
  href: string;
  label: string;
  /** When false, item is visible but not navigable. */
  enabled: boolean;
  icon: LucideIcon;
};

/** Role-specific sidebar / rail / top-nav items. */
export const NAV_BY_ROLE: Record<Role, NavItem[]> = {
  candidate: [
    { href: "/dashboard", label: "Dashboard", enabled: true, icon: LayoutDashboard },
    { href: "/jobs", label: "Browse jobs", enabled: true, icon: Search },
    { href: "/candidate/recommendations", label: "Recommended", enabled: true, icon: Sparkles },
    { href: "/candidate/resumes", label: "My CVs", enabled: true, icon: FileText },
    {
      href: "/candidate/applications",
      label: "My Applications",
      enabled: true,
      icon: ClipboardList,
    },
    { href: "/profile", label: "Profile", enabled: true, icon: UserCircle2 },
    { href: "/jobs/aggregated", label: "Aggregated jobs", enabled: true, icon: Rss },
  ],
  employer: [
    { href: "/dashboard", label: "Dashboard", enabled: true, icon: LayoutDashboard },
    { href: "/employer/jobs", label: "My Jobs", enabled: true, icon: Briefcase },
    { href: "/jobs", label: "Browse jobs", enabled: true, icon: Search },
    { href: "/candidates", label: "Candidates", enabled: false, icon: Users },
    { href: "/employer/company", label: "Company", enabled: true, icon: Building2 },
  ],
  interviewer: [
    { href: "/dashboard", label: "Dashboard", enabled: true, icon: LayoutDashboard },
    {
      href: "/interviews",
      label: "Interviews",
      enabled: false,
      icon: ClipboardList,
    },
    {
      href: "/availability",
      label: "Availability",
      enabled: false,
      icon: CalendarDays,
    },
    { href: "/profile", label: "Profile", enabled: false, icon: UserCircle2 },
  ],
  admin: [
    { href: "/dashboard", label: "Dashboard", enabled: true, icon: LayoutDashboard },
    { href: "/admin/users", label: "Users", enabled: true, icon: Users },
    {
      href: "/admin/verifications",
      label: "Verifications",
      enabled: true,
      icon: ShieldCheck,
    },
    { href: "/admin/job-aggregation", label: "Job aggregation", enabled: true, icon: Rss },
    { href: "/admin/analytics", label: "Analytics", enabled: true, icon: BarChart3 },
    { href: "/jobs", label: "Jobs", enabled: false, icon: Briefcase },
  ],
};

export const PUBLIC_NAV: { href: string; label: string }[] = [
  { href: "/jobs", label: "Browse jobs" },
];

export function displayNameFromEmail(email: string, name?: string): string {
  if (name?.trim()) return name.trim().split(/\s+/)[0] ?? name.trim();
  const local = email.split("@")[0] ?? "there";
  const part = local.split(/[._-]/)[0] ?? local;
  return part.charAt(0).toUpperCase() + part.slice(1);
}

export function greetingForNow(date = new Date()): string {
  const h = date.getHours();
  if (h < 12) return "Good morning";
  if (h < 18) return "Good afternoon";
  return "Good evening";
}

/** Returns the best display name for a user: full_name if set, else email local-part. */
export function getDisplayName(user: { full_name: string | null; email: string }): string {
  if (user.full_name) return user.full_name;
  const local = user.email.split("@")[0] ?? "there";
  const part = local.split(/[._-]/)[0] ?? local;
  return part.charAt(0).toUpperCase() + part.slice(1);
}

/** Returns the first word of getDisplayName (for greetings). */
export function getFirstName(user: { full_name: string | null; email: string }): string {
  return getDisplayName(user).split(/\s+/)[0] ?? getDisplayName(user);
}

/** Returns up to 2 initials from full_name, or first 2 chars of email local-part. */
export function getInitials(user: { full_name: string | null; email: string }): string {
  if (user.full_name) {
    const parts = user.full_name.trim().split(/\s+/).filter(Boolean);
    if (parts.length >= 2) {
      return ((parts[0]![0] ?? "") + (parts[parts.length - 1]![0] ?? "")).toUpperCase();
    }
    return (parts[0] ?? "").slice(0, 2).toUpperCase() || "??";
  }
  const local = user.email.split("@")[0] ?? "??";
  const letters = local.replace(/[^a-zA-Z0-9]/g, "");
  return (letters.slice(0, 2) || "??").toUpperCase();
}
