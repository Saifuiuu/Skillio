"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { inputClass } from "@/components/AuthCard";
import DashboardShell, { DashboardSkeleton } from "@/components/DashboardShell";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/AuthProvider";
import { useToast } from "@/components/ToastProvider";
import {
  getEmployerProfile,
  updateEmployerProfile,
  type EmployerProfile,
} from "@/lib/api";

const EMPTY_PROFILE: Omit<EmployerProfile, "user_id"> = {
  company_name: "",
  website: "",
  industry: "",
  company_size: "",
  location: "",
  description: "",
  linkedin_url: "",
};

export default function EmployerCompanyPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const { toast } = useToast();
  const [profile, setProfile] = useState(EMPTY_PROFILE);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!authLoading && !user) router.replace("/login");
    if (!authLoading && user && user.role !== "employer") router.replace("/dashboard");
  }, [authLoading, router, user]);

  useEffect(() => {
    if (user?.role !== "employer") return;
    let cancelled = false;
    getEmployerProfile()
      .then((data) => {
        if (!cancelled) {
          const { user_id: _userId, ...fields } = data;
          setProfile(fields);
        }
      })
      .catch(() => {
        if (!cancelled) setError("Could not load your company profile. Please retry.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [user]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const saved = await updateEmployerProfile(profile);
      const { user_id: _userId, ...fields } = saved;
      setProfile(fields);
      toast.success("Company profile saved.");
    } catch {
      setError("Could not save your company profile. Check the fields and try again.");
      toast.error("Could not save your company profile.");
    } finally {
      setSaving(false);
    }
  }

  if (authLoading || !user) return <DashboardSkeleton />;

  return (
    <DashboardShell>
      <div className="mx-auto max-w-3xl space-y-6">
        <header>
          <p className="text-sm font-medium text-brand">Employer account</p>
          <h1 className="mt-1 text-2xl font-semibold text-foreground">Company profile</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Maintain the company information candidates see when exploring your opportunities.
          </p>
        </header>
        {error && <p role="alert" className="rounded-xl bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}
        {loading ? (
          <p className="text-sm text-muted-foreground">Loading company profile…</p>
        ) : (
          <form onSubmit={save} className="space-y-5 rounded-3xl border border-border bg-card p-6">
            <label className="block space-y-1.5 text-sm font-medium">
              Company name
              <input className={inputClass} value={profile.company_name ?? ""} maxLength={200}
                onChange={(event) => setProfile({ ...profile, company_name: event.target.value })} />
            </label>
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block space-y-1.5 text-sm font-medium">
                Website
                <input type="url" className={inputClass} value={profile.website ?? ""} maxLength={500}
                  onChange={(event) => setProfile({ ...profile, website: event.target.value })} />
              </label>
              <label className="block space-y-1.5 text-sm font-medium">
                LinkedIn
                <input type="url" className={inputClass} value={profile.linkedin_url ?? ""} maxLength={500}
                  onChange={(event) => setProfile({ ...profile, linkedin_url: event.target.value })} />
              </label>
              <label className="block space-y-1.5 text-sm font-medium">
                Industry
                <input className={inputClass} value={profile.industry ?? ""} maxLength={120}
                  onChange={(event) => setProfile({ ...profile, industry: event.target.value })} />
              </label>
              <label className="block space-y-1.5 text-sm font-medium">
                Company size
                <input className={inputClass} value={profile.company_size ?? ""} maxLength={60}
                  placeholder="e.g. 11–50 employees"
                  onChange={(event) => setProfile({ ...profile, company_size: event.target.value })} />
              </label>
              <label className="block space-y-1.5 text-sm font-medium sm:col-span-2">
                Location
                <input className={inputClass} value={profile.location ?? ""} maxLength={200}
                  onChange={(event) => setProfile({ ...profile, location: event.target.value })} />
              </label>
            </div>
            <label className="block space-y-1.5 text-sm font-medium">
              About the company
              <textarea className={`${inputClass} min-h-36`} value={profile.description ?? ""} maxLength={4000}
                onChange={(event) => setProfile({ ...profile, description: event.target.value })} />
            </label>
            <Button type="submit" variant="brand" loading={saving}>Save company profile</Button>
          </form>
        )}
      </div>
    </DashboardShell>
  );
}
