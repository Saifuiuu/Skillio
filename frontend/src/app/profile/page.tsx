"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { inputClass } from "@/components/AuthCard";
import DashboardShell, { DashboardSkeleton } from "@/components/DashboardShell";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/AuthProvider";
import { useToast } from "@/components/ToastProvider";
import {
  getCandidateProfile,
  updateCandidateProfile,
  type CandidateProfile,
} from "@/lib/api";

const EMPTY_PROFILE: Omit<CandidateProfile, "user_id" | "email"> = {
  full_name: "",
  headline: "",
  phone: "",
  location: "",
  summary: "",
  skills: [],
  linkedin_url: "",
  github_url: "",
  portfolio_url: "",
};

export default function CandidateProfilePage() {
  const router = useRouter();
  const { user, loading: authLoading, refreshUser } = useAuth();
  const { toast } = useToast();
  const [profile, setProfile] = useState(EMPTY_PROFILE);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!authLoading && !user) router.replace("/login");
    if (!authLoading && user && user.role !== "candidate") router.replace("/dashboard");
  }, [authLoading, router, user]);

  useEffect(() => {
    if (user?.role !== "candidate") return;
    let cancelled = false;
    getCandidateProfile()
      .then((data) => {
        if (cancelled) return;
        const { user_id: _userId, email: _email, ...fields } = data;
        setProfile(fields);
      })
      .catch(() => {
        if (!cancelled) setError("Could not load your profile. Please retry.");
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
      const saved = await updateCandidateProfile(profile);
      const { user_id: _userId, email: _email, ...fields } = saved;
      setProfile(fields);
      await refreshUser();
      toast.success("Candidate profile saved.");
    } catch {
      setError("Could not save your profile. Check the fields and try again.");
      toast.error("Could not save your profile.");
    } finally {
      setSaving(false);
    }
  }

  if (authLoading || !user) return <DashboardSkeleton />;

  return (
    <DashboardShell>
      <div className="mx-auto max-w-3xl space-y-6">
        <header>
          <p className="text-sm font-medium text-brand">Candidate account</p>
          <h1 className="mt-1 text-2xl font-semibold text-foreground">Your profile</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Add the details employers need to understand your background.
          </p>
        </header>
        {error && <p role="alert" className="rounded-xl bg-destructive/10 p-3 text-sm text-destructive">{error}</p>}
        {loading ? (
          <p className="text-sm text-muted-foreground">Loading profile…</p>
        ) : (
          <form onSubmit={save} className="space-y-5 rounded-3xl border border-border bg-card p-6">
            <label className="block space-y-1.5 text-sm font-medium">
              Full name
              <input className={inputClass} value={profile.full_name ?? ""} maxLength={80}
                onChange={(event) => setProfile({ ...profile, full_name: event.target.value })} />
            </label>
            <label className="block space-y-1.5 text-sm font-medium">
              Professional headline
              <input className={inputClass} value={profile.headline ?? ""} maxLength={160}
                placeholder="e.g. Full-stack software engineer"
                onChange={(event) => setProfile({ ...profile, headline: event.target.value })} />
            </label>
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block space-y-1.5 text-sm font-medium">
                Phone
                <input className={inputClass} value={profile.phone ?? ""} maxLength={40}
                  onChange={(event) => setProfile({ ...profile, phone: event.target.value })} />
              </label>
              <label className="block space-y-1.5 text-sm font-medium">
                Location
                <input className={inputClass} value={profile.location ?? ""} maxLength={200}
                  onChange={(event) => setProfile({ ...profile, location: event.target.value })} />
              </label>
            </div>
            <label className="block space-y-1.5 text-sm font-medium">
              About
              <textarea className={`${inputClass} min-h-32`} value={profile.summary ?? ""} maxLength={4000}
                onChange={(event) => setProfile({ ...profile, summary: event.target.value })} />
            </label>
            <label className="block space-y-1.5 text-sm font-medium">
              Skills (one per line)
              <textarea className={`${inputClass} min-h-24`} value={profile.skills.join("\n")}
                onChange={(event) => setProfile({ ...profile, skills: event.target.value.split("\n") })} />
            </label>
            <div className="grid gap-4 sm:grid-cols-2">
              {([
                ["linkedin_url", "LinkedIn URL"],
                ["github_url", "GitHub URL"],
                ["portfolio_url", "Portfolio URL"],
              ] as const).map(([field, label]) => (
                <label key={field} className="block space-y-1.5 text-sm font-medium">
                  {label}
                  <input type="url" className={inputClass} value={profile[field] ?? ""} maxLength={500}
                    onChange={(event) => setProfile({ ...profile, [field]: event.target.value })} />
                </label>
              ))}
            </div>
            <Button type="submit" variant="brand" loading={saving}>Save profile</Button>
          </form>
        )}
        {user.has_password === false && (
          <section className="rounded-3xl border border-border bg-card p-6">
            <h2 className="text-base font-semibold text-foreground">Set a Skillio password</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Your account currently signs in with Google. You can optionally create a password
              to sign in with email and password as well. Your Google sign-in stays active.
            </p>
            <div className="mt-4">
              <Link
                href="/forgot-password"
                className="inline-flex rounded-full border border-border px-4 py-2 text-sm font-medium text-foreground transition-colors hover:border-foreground/40"
              >
                Send password setup link
              </Link>
            </div>
          </section>
        )}
      </div>
    </DashboardShell>
  );
}
