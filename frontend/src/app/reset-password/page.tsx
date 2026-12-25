"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useState } from "react";
import AuthCard, { buttonClass } from "@/components/AuthCard";
import PasswordInput from "@/components/PasswordInput";
import PasswordStrengthPanel, { isPasswordComplete } from "@/components/PasswordStrengthPanel";
import { useToast } from "@/components/ToastProvider";
import { resetPassword } from "@/lib/api";

function ResetPasswordForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { toast } = useToast();
  const token = searchParams.get("token") ?? "";

  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const passwordValid = isPasswordComplete(password);
  const passwordsMatch = confirm.length > 0 && password === confirm;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);

    if (!token) {
      setError("Reset link is missing or invalid.");
      return;
    }
    if (!passwordValid) {
      setError("Please meet all password requirements.");
      return;
    }
    if (password !== confirm) {
      setError("Passwords do not match");
      return;
    }

    setLoading(true);
    try {
      await resetPassword(token, password);
      toast.success("Password updated. You can now sign in.");
      router.replace("/login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reset failed");
    } finally {
      setLoading(false);
    }
  }

  if (!token) {
    return (
      <AuthCard title="Reset password" subtitle="This reset link is invalid.">
        <Link href="/forgot-password" className={`${buttonClass} inline-block text-center`}>
          Request a new link
        </Link>
      </AuthCard>
    );
  }

  return (
    <AuthCard title="Reset password" subtitle="Choose a new password for your account.">
      <form onSubmit={onSubmit} className="space-y-4">
        <div>
          <label className="mb-1 block text-sm font-medium">New password</label>
          <PasswordInput
            value={password}
            onChange={setPassword}
            required
            autoComplete="new-password"
            minLength={8}
          />
          <PasswordStrengthPanel password={password} />
        </div>
        <div>
          <label className="mb-1 block text-sm font-medium">Confirm password</label>
          <PasswordInput
            value={confirm}
            onChange={setConfirm}
            required
            autoComplete="new-password"
            minLength={8}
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
        {error && <p className="text-sm text-destructive">{error}</p>}
        <button
          type="submit"
          disabled={loading || !passwordValid || !passwordsMatch}
          className={buttonClass}
        >
          {loading ? "Updating..." : "Update password"}
        </button>
      </form>
      <p className="mt-6 text-center text-sm text-muted-foreground">
        <Link href="/login" className="font-medium text-brand underline">
          Back to sign in
        </Link>
      </p>
    </AuthCard>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense
      fallback={
        <main className="flex min-h-dvh items-center justify-center text-sm text-muted-foreground">
          Loading...
        </main>
      }
    >
      <ResetPasswordForm />
    </Suspense>
  );
}
