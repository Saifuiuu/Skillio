"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { useToast } from "@/components/ToastProvider";
import {
  listApplicationUpdates,
  markApplicationSeen,
  type Application,
} from "@/lib/api";
import { labelApplicationStatus, statusBadgeClass } from "@/lib/applications";
import { cn } from "@/lib/utils";

const POLL_INTERVAL_MS = 60_000;

export default function CandidateStatusAlert() {
  const { user } = useAuth();
  const { toast } = useToast();
  const pathname = usePathname();

  const [updates, setUpdates] = useState<Application[]>([]);
  const [dismissingId, setDismissingId] = useState<string | null>(null);
  const toastedKeysRef = useRef<Set<string>>(new Set());

  const isCandidate = user?.role === "candidate" && user.status === "active";

  useEffect(() => {
    if (!isCandidate) return;
    let active = true;

    async function loadUpdates() {
      await Promise.resolve();
      if (!active || document.visibilityState !== "visible") return;
      try {
        const items = await listApplicationUpdates();
        if (!active) return;
        setUpdates(items);
        for (const item of items) {
          const key = `${item.id}:${item.status}:${item.status_updated_at}`;
          if (!toastedKeysRef.current.has(key)) {
            toastedKeysRef.current.add(key);
            toast.info(
              `Application update: ${item.job_title} (${item.resume_title}) is now ${labelApplicationStatus(item.status)}.`
            );
          }
        }
      } catch {
        // Quiet fail: avoid interrupting navigation if alert polling fails.
      }
    }

    void loadUpdates();
    const timer = window.setInterval(() => {
      void loadUpdates();
    }, POLL_INTERVAL_MS);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [isCandidate, pathname, toast]);

  async function handleDismiss(appId: string) {
    setDismissingId(appId);
    try {
      await markApplicationSeen(appId);
      setUpdates((prev) => prev.filter((item) => item.id !== appId));
      window.dispatchEvent(
        new CustomEvent("skillio:application-seen", { detail: { id: appId } })
      );
    } catch {
      toast.error("Could not dismiss update. Please try again.");
    } finally {
      setDismissingId(null);
    }
  }

  if (!isCandidate || updates.length === 0) return null;

  const isOnApplicationsPage = pathname === "/candidate/applications";
  const visible = updates.slice(0, 3);
  const remaining = updates.length - visible.length;

  return (
    <div
      role="status"
      aria-live="polite"
      className="mx-auto max-w-6xl px-4 pt-3 sm:px-6 md:pl-20"
    >
      <div className="space-y-2">
        {visible.map((app) => (
          <div
            key={app.id}
            className="flex flex-col gap-2 rounded-xl border border-border bg-card px-4 py-3 text-sm shadow-xs sm:flex-row sm:items-start sm:justify-between"
          >
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium text-foreground">
                  {app.job_title}
                </span>
                <span
                  className={cn(
                    "rounded-full px-2.5 py-0.5 text-xs font-medium",
                    statusBadgeClass(app.status)
                  )}
                >
                  {labelApplicationStatus(app.status)}
                </span>
                <span className="text-xs text-muted-foreground">
                  CV: {app.resume_title}
                </span>
              </div>
              {app.employer_note && (
                <p className="text-xs text-muted-foreground">
                  Feedback: {app.employer_note}
                </p>
              )}
            </div>

            <div className="flex shrink-0 items-center gap-2">
              <Link
                href={
                  isOnApplicationsPage
                    ? `/jobs/${app.job_id}`
                    : "/candidate/applications"
                }
                className="text-xs font-medium text-brand hover:underline"
              >
                {isOnApplicationsPage ? "View job" : "View"}
              </Link>
              <button
                type="button"
                disabled={dismissingId === app.id}
                onClick={() => void handleDismiss(app.id)}
                aria-label={`Mark update read for ${app.job_title}`}
                className="inline-flex items-center gap-1 rounded-full border border-border px-2.5 py-1 text-xs text-muted-foreground hover:bg-muted hover:text-foreground disabled:opacity-50 cursor-pointer"
              >
                <X className="size-3" aria-hidden />
                <span>{dismissingId === app.id ? "Saving…" : "Mark read"}</span>
              </button>
            </div>
          </div>
        ))}
        {remaining > 0 && (
          <p className="px-1 text-xs text-muted-foreground">
            +{remaining} more application update{remaining === 1 ? "" : "s"} in{" "}
            <Link
              href="/candidate/applications"
              className="font-medium text-brand hover:underline"
            >
              My Applications
            </Link>
            .
          </p>
        )}
      </div>
    </div>
  );
}
