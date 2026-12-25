"use client";

import { Check, Circle, Shield, ShieldAlert, ShieldCheck, Sparkles } from "lucide-react";

type Props = {
  password: string;
  /** Keep the tips panel visible even before typing (e.g. on signup/setup). */
  alwaysShowTips?: boolean;
};

type StrengthLevel = {
  score: 0 | 1 | 2 | 3 | 4;
  label: string;
  badgeClass: string;
  barClass: string;
  textClass: string;
};

const MAX_PASSWORD_BYTES = 72;

function utf8ByteLength(value: string): number {
  return new TextEncoder().encode(value).length;
}

export function evaluatePasswordStrength(password: string) {
  const hasMinLength = password.length >= 8;
  const hasUpper = /[A-Z]/.test(password);
  const hasLower = /[a-z]/.test(password);
  const hasNumber = /\d/.test(password);
  const hasSymbol = /[^A-Za-z0-9]/.test(password);
  const withinMaxBytes = utf8ByteLength(password) <= MAX_PASSWORD_BYTES;

  const passedCount =
    Number(hasMinLength) +
    Number(hasUpper) +
    Number(hasLower) +
    Number(hasNumber) +
    Number(hasSymbol);

  let score: 0 | 1 | 2 | 3 | 4 = 0;
  if (password.length > 0) {
    if (!hasMinLength || passedCount <= 2) {
      score = 1;
    } else if (passedCount === 3) {
      score = 2;
    } else if (passedCount === 4) {
      score = 3;
    } else {
      score = 4;
    }
  }

  return {
    score,
    hasMinLength,
    hasUpper,
    hasLower,
    hasNumber,
    hasSymbol,
    withinMaxBytes,
    checks: [
      { key: "length", label: "8+ characters", passed: hasMinLength, required: true },
      { key: "upper", label: "Uppercase (A–Z)", passed: hasUpper, required: true },
      { key: "lower", label: "Lowercase (a–z)", passed: hasLower, required: true },
      { key: "number", label: "Number (0–9)", passed: hasNumber, required: true },
      { key: "symbol", label: "Symbol (!@#$)", passed: hasSymbol, required: true },
    ],
  };
}

export function isPasswordComplete(password: string): boolean {
  const result = evaluatePasswordStrength(password);
  return (
    result.hasMinLength &&
    result.hasUpper &&
    result.hasLower &&
    result.hasNumber &&
    result.hasSymbol &&
    result.withinMaxBytes
  );
}

const LEVELS: Record<0 | 1 | 2 | 3 | 4, StrengthLevel> = {
  0: {
    score: 0,
    label: "Not set",
    badgeClass: "bg-muted text-muted-foreground",
    barClass: "bg-muted",
    textClass: "text-muted-foreground",
  },
  1: {
    score: 1,
    label: "Weak",
    badgeClass:
      "bg-rose-500/12 text-rose-700 ring-1 ring-rose-500/25 dark:text-rose-300",
    barClass: "bg-rose-500",
    textClass: "text-rose-600 dark:text-rose-400",
  },
  2: {
    score: 2,
    label: "Fair",
    badgeClass:
      "bg-amber-500/12 text-amber-800 ring-1 ring-amber-500/25 dark:text-amber-300",
    barClass: "bg-amber-500",
    textClass: "text-amber-700 dark:text-amber-400",
  },
  3: {
    score: 3,
    label: "Good",
    badgeClass:
      "bg-sky-500/12 text-sky-700 ring-1 ring-sky-500/25 dark:text-sky-300",
    barClass: "bg-sky-500",
    textClass: "text-sky-700 dark:text-sky-400",
  },
  4: {
    score: 4,
    label: "Strong",
    badgeClass:
      "bg-emerald-500/12 text-emerald-700 ring-1 ring-emerald-500/25 dark:text-emerald-300",
    barClass: "bg-emerald-500",
    textClass: "text-emerald-700 dark:text-emerald-400",
  },
};

export default function PasswordStrengthPanel({
  password,
  alwaysShowTips = true,
}: Props) {
  const result = evaluatePasswordStrength(password);
  const level = LEVELS[result.score];
  const hasInput = password.length > 0;

  if (!hasInput && !alwaysShowTips) return null;

  const ShieldIcon =
    result.score === 4
      ? ShieldCheck
      : result.score === 1
        ? ShieldAlert
        : Shield;

  return (
    <div
      className="mt-2.5 rounded-2xl border border-border/80 bg-muted/30 p-3.5 transition-colors duration-200 dark:bg-muted/20"
      role="status"
      aria-live="polite"
    >
      {/* Header + Strength Pill */}
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-foreground/90">
          <ShieldIcon className={`h-3.5 w-3.5 ${level.textClass}`} aria-hidden />
          Password strength
        </span>
        <span
          className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold tracking-wide transition-all duration-200 ${level.badgeClass}`}
        >
          {level.label}
        </span>
      </div>

      {/* 4-segment meter */}
      <div className="mt-2 grid grid-cols-4 gap-1.5" aria-hidden>
        {[1, 2, 3, 4].map((segment) => {
          const active = result.score >= segment;
          return (
            <div
              key={segment}
              className="h-1.5 overflow-hidden rounded-full bg-border/70 dark:bg-border/60"
            >
              <div
                className={`h-full rounded-full transition-all duration-300 motion-reduce:transition-none ${
                  active ? `${level.barClass} w-full` : "w-0 bg-transparent"
                }`}
              />
            </div>
          );
        })}
      </div>

      {/* Exceeds bcrypt 72-byte limit warning */}
      {!result.withinMaxBytes && (
        <p className="mt-2 text-xs font-medium text-destructive">
          Too long — password must be at most 72 bytes.
        </p>
      )}

      {/* Checklist */}
      <div className="mt-3 border-t border-border/60 pt-2.5">
        <p className="mb-2 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
          All requirements must be met
        </p>
        <ul className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
          {result.checks.map((item) => (
            <li
              key={item.key}
              className={`flex items-center gap-1.5 text-xs transition-colors duration-150 ${
                item.passed
                  ? "font-medium text-emerald-700 dark:text-emerald-400"
                  : "text-muted-foreground"
              }`}
            >
              <span
                className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full transition-all duration-200 ${
                  item.passed
                    ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
                    : "text-muted-foreground/60"
                }`}
                aria-hidden
              >
                {item.passed ? (
                  <Check className="h-3 w-3 stroke-[2.5]" />
                ) : (
                  <Circle className="h-2.5 w-2.5" />
                )}
              </span>
              <span>{item.label}</span>
            </li>
          ))}
        </ul>

        <p className="mt-2.5 flex items-start gap-1.5 rounded-xl bg-card/70 px-2.5 py-1.5 text-[11px] leading-relaxed text-muted-foreground ring-1 ring-border/50">
          <Sparkles className="mt-0.5 h-3 w-3 shrink-0 text-brand" aria-hidden />
          <span>
            Tip: Mix 3–4 random words with numbers and symbols. Avoid using your
            name, email, or common words like &ldquo;123456&rdquo;.
          </span>
        </p>
      </div>
    </div>
  );
}
