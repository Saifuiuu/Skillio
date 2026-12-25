"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import AuthCard, { buttonClass, inputClass } from "@/components/AuthCard";
import { useAuth } from "@/components/AuthProvider";
import { forgotPassword } from "@/lib/api";

export default function ForgotPasswordPage() {
  const { user } = useAuth();
  const isSignedIn = Boolean(user?.email);
  const [emailInput, setEmailInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [loading, setLoading] = useState(false);

  const email = isSignedIn ? (user?.email ?? "") : emailInput;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await forgotPassword(email);
      setDone(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthCard
      title="Forgot password"
      subtitle="Enter your email and we will send a password reset or setup link if an account exists."
    >
      {done ? (
        <div className="space-y-4">
          <p className="text-sm text-foreground/80">
            If that email is registered, a reset link has been sent. Check your inbox
            (and the backend console if SMTP is not configured).
          </p>
          <Link href="/login" className={`${buttonClass} inline-block text-center`}>
            Back to sign in
          </Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-sm font-medium">Email</label>
            <input
              type="email"
              required
              value={email}
              readOnly={isSignedIn}
              onChange={(e) => {
                if (!isSignedIn) setEmailInput(e.target.value);
              }}
              className={`${inputClass}${isSignedIn ? " cursor-not-allowed bg-muted/50 text-muted-foreground hover:border-border focus:border-border focus:ring-0" : ""}`}
              autoComplete="email"
            />
            {isSignedIn && (
              <p className="mt-1 text-xs text-muted-foreground">
                Using your signed-in account email.
              </p>
            )}
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <button type="submit" disabled={loading} className={buttonClass}>
            {loading ? "Sending..." : "Send reset link"}
          </button>
        </form>
      )}
      {!done && (
        <p className="mt-6 text-center text-sm text-muted-foreground">
          <Link href="/login" className="font-medium text-brand underline">
            Back to sign in
          </Link>
        </p>
      )}
    </AuthCard>
  );
}
