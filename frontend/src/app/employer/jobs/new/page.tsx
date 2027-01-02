"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import DashboardShell, { DashboardSkeleton } from "@/components/DashboardShell";
import JobForm from "@/components/JobForm";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { LinkButton } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiError,
  createJob,
  getEmployerProfile,
  type JobWritePayload,
} from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { useToast } from "@/components/ToastProvider";

const FORBIDDEN_MSG =
  "Your account must have a verified email and admin approval before you can post jobs.";

export default function NewJobPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const { toast } = useToast();
  const [forbidden, setForbidden] = useState<string | null>(null);
  const [companyName, setCompanyName] = useState<string | null>(null);
  const [profileLoading, setProfileLoading] = useState(true);
  const [profileError, setProfileError] = useState<string | null>(null);

  useEffect(() => {
    if (!authLoading && !user) router.replace("/login");
  }, [user, authLoading, router]);

  useEffect(() => {
    if (!authLoading && user && user.role !== "employer") {
      router.replace("/dashboard");
    }
  }, [user, authLoading, router]);

  useEffect(() => {
    if (!user || user.role !== "employer") return;
    let cancelled = false;

    async function loadProfile() {
      setProfileLoading(true);
      setProfileError(null);
      try {
        const profile = await getEmployerProfile();
        if (!cancelled) {
          setCompanyName(profile.company_name?.trim() || null);
        }
      } catch {
        if (!cancelled) {
          setProfileError("Could not load your company profile. Please try again.");
        }
      } finally {
        if (!cancelled) {
          setProfileLoading(false);
        }
      }
    }

    void loadProfile();
    return () => {
      cancelled = true;
    };
  }, [user]);

  async function onSubmit(payload: JobWritePayload) {
    setForbidden(null);
    try {
      await createJob(payload);
      toast.success("Job posted successfully");
      router.push("/employer/jobs");
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setForbidden(FORBIDDEN_MSG);
        throw new Error(FORBIDDEN_MSG);
      }
      throw err;
    }
  }

  if (authLoading || !user) return <DashboardSkeleton />;

  return (
    <DashboardShell>
      <div className="mb-6 flex items-center justify-between gap-3">
        <h2 className="text-2xl font-semibold text-foreground">Post a job</h2>
        <LinkButton href="/employer/jobs" variant="ghost" size="sm">
          ← Back to My Jobs
        </LinkButton>
      </div>
      {forbidden && (
        <p className="mb-4 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
          {forbidden}
        </p>
      )}
      {profileError && (
        <p className="mb-4 rounded-md border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
          {profileError}
        </p>
      )}
      {profileLoading ? (
        <div className="mx-auto max-w-2xl space-y-4">
          <Skeleton className="h-10 w-full rounded-xl" />
          <Skeleton className="h-10 w-full rounded-xl" />
          <Skeleton className="h-32 w-full rounded-xl" />
        </div>
      ) : !companyName ? (
        <SurfaceCard className="mx-auto max-w-2xl p-6 space-y-3">
          <h3 className="text-base font-semibold text-foreground">
            Set your company name first
          </h3>
          <p className="text-sm text-muted-foreground">
            Your company name is linked directly from your Company Profile and cannot be edited per job. Add it once to start posting jobs.
          </p>
          <div className="pt-1">
            <LinkButton href="/employer/company" variant="brand" size="sm" className="rounded-full">
              Go to Company Profile →
            </LinkButton>
          </div>
        </SurfaceCard>
      ) : (
        <JobForm
          lockedCompanyName={companyName}
          submitLabel="Publish job"
          onSubmit={onSubmit}
        />
      )}
    </DashboardShell>
  );
}
