"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import AuthCard, { buttonClass } from "@/components/AuthCard";
import PasswordInput from "@/components/PasswordInput";
import PasswordStrengthPanel, { isPasswordComplete } from "@/components/PasswordStrengthPanel";
import { useAuth } from "@/components/AuthProvider";
import { useToast } from "@/components/ToastProvider";
import {
  ApiError,
  getSetPasswordPending,
  setPasswordAfterGoogle,
} from "@/lib/api";

export default function SetPasswordPage() {
  const router = useRouter();
  const { refreshUser } = useAuth();
  const { toast } = useToast();

  const [checking, setChecking] = useState(true);
  const [sessionValid, setSessionValid] = useState(false);
  const [fullName, setFullName] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let active = true;
    getSetPasswordPending()
      .then((data) => {
        if (!active) return;
        setSessionValid(Boolean(data.pending));
        setFullName(data.full_name);
      })
      .catch(() => {
        if (!active) return;
        setSessionValid(false);
      })
      .finally(() => {
        if (!active) return;
        setChecking(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const passwordValid = isPasswordComplete(password);
  const passwordsMatch = confirm.length > 0 && password === confirm;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (loading || success) return;
    setError(null);

    if (!password) {
      setError("Please enter a new password.");
      return;
    }
    if (!passwordValid) {
      setError("Please meet all password requirements.");
      return;
    }
    if (!confirm) {
      setError("Please confirm your new password.");
      return;
    }
    if (password !== confirm) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);
    try {
      await setPasswordAfterGoogle(password);
      await refreshUser();
      setSuccess(true);
      toast.success("Password saved. You can now sign in with Google or email and password.");
      router.replace("/dashboard");
    } catch (err) {
      if (err instanceof ApiError && (err.status === 400 || err.status === 401)) {
        setSessionValid(false);
        setError("Your password setup session expired. Please sign in with Google again.");
      } else {
        setError(err instanceof Error ? err.message : "Could not save your password.");
      }
    } finally {
      setLoading(false);
    }
  }

  if (checking) {
    return (
      <AuthCard
        title="Set your password"
        subtitle="Checking your Google verification session…"
      >
        <p className="text-center text-sm text-muted-foreground">Please wait a moment.</p>
      </AuthCard>
    );
  }

  if (!sessionValid && !success) {
    return (
      <AuthCard
        title="Session expired"
        subtitle="Your password setup session is missing or has expired."
      >
        <p className="mb-4 text-sm text-foreground/80">
          Your account is already verified with Google. Sign in with Google again, or use
          Forgot password to set a platform password.
        </p>
        <div className="space-y-3">
          <Link href="/login" className={`${buttonClass} inline-block text-center`}>
            Back to sign in
          </Link>
          <p className="text-center text-sm text-muted-foreground">
            <Link href="/forgot-password" className="font-medium text-brand underline">
              Forgot password?
            </Link>
          </p>
        </div>
      </AuthCard>
    );
  }

  if (success) {
    return (
      <AuthCard
        title="Password set"
        subtitle="Your Skillio password has been saved. Google sign-in stays active too."
      >
        <Link href="/dashboard" className={`${buttonClass} inline-block text-center`}>
          Go to dashboard
        </Link>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title="Set your password"
      subtitle={
        fullName
          ? `Hi ${fullName}, your email is verified with Google. Create a new password for Skillio.`
          : "Your email is verified with Google. Create a new password for Skillio."
      }
    >
      <p className="mb-4 rounded-2xl border border-border bg-muted/40 p-3 text-xs text-muted-foreground">
        For security, any previous unverified password was removed. Setting a new password
        keeps your profile, CVs, and Google sign-in active.
      </p>
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <div>
          <label className="mb-1 block text-sm font-medium" htmlFor="new-password">
            New password
          </label>
          <PasswordInput
            id="new-password"
            value={password}
            onChange={setPassword}
            required
            autoComplete="new-password"
            minLength={8}
            placeholder="Enter a new password"
          />
          <PasswordStrengthPanel password={password} />
        </div>
        <div>
          <label className="mb-1 block text-sm font-medium" htmlFor="confirm-password">
            Confirm password
          </label>
          <PasswordInput
            id="confirm-password"
            value={confirm}
            onChange={setConfirm}
            required
            autoComplete="new-password"
            minLength={8}
            placeholder="Re-enter your new password"
          />
          {confirm.length > 0 && (
            <p
              className={`mt-1 text-xs ${
                passwordsMatch
                  ? "text-emerald-600 dark:text-emerald-400"
                  : "text-destructive"
              }`}
            >
              {passwordsMatch ? "Passwords match" : "Passwords do not match"}
            </p>
          )}
        </div>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={loading || !passwordValid || !passwordsMatch}
          className={buttonClass}
        >
          {loading ? "Saving password..." : "Set password"}
        </button>
      </form>
    </AuthCard>
  );
}
