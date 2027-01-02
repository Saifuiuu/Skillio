"use client";

import { Quote } from "lucide-react";
import {
  getDailyQuote,
  getDailyQuoteLabel,
  type QuoteRole,
} from "@/lib/dailyQuotes";

export interface DailyQuoteCardProps {
  role: QuoteRole;
}

export default function DailyQuoteCard({ role }: DailyQuoteCardProps) {
  const today = new Date();
  const quote = getDailyQuote(role, today);
  const label = getDailyQuoteLabel(role);
  const formattedDate = today.toLocaleDateString("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
  });

  return (
    <section
      aria-label={label}
      className="relative mt-5 overflow-hidden rounded-3xl bg-gradient-to-br from-[#e85d3b] via-[#dc4f2d] to-[#bf3f22] px-6 py-6 text-white shadow-lg shadow-[#e85d3b]/20 ring-1 ring-inset ring-white/15 dark:from-[#c4482a] dark:via-[#ad3c22] dark:to-[#8c2d17] dark:shadow-black/40 sm:px-8 sm:py-7"
    >
      {/* Warm depth glow layered cleanly over the brand coral gradient */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0"
        style={{
          backgroundImage:
            "radial-gradient(circle at 92% 15%, rgba(255,255,255,0.22) 0%, transparent 45%), radial-gradient(circle at 8% 100%, rgba(28,25,23,0.24) 0%, transparent 50%)",
        }}
      />
      {/* Subtle architectural rings matching Skillio editorial aesthetic */}
      <div
        aria-hidden
        className="pointer-events-none absolute -right-8 -top-8 size-36 rounded-full border border-white/15"
      />
      <div
        aria-hidden
        className="pointer-events-none absolute -bottom-10 right-16 size-28 rounded-full border border-white/10"
      />

      <div className="relative flex items-start justify-between gap-6">
        <div className="min-w-0 flex-1 space-y-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/20 px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-white backdrop-blur-xs ring-1 ring-inset ring-white/25">
              <Quote className="size-3 fill-white/80" aria-hidden />
              {label}
            </span>
            <span className="text-xs font-medium text-white/80">
              {formattedDate}
            </span>
          </div>

          <blockquote className="max-w-3xl text-lg font-semibold leading-snug tracking-tight text-white sm:text-xl md:text-[22px]">
            &ldquo;{quote}&rdquo;
          </blockquote>
        </div>

        <Quote
          aria-hidden
          className="hidden size-12 shrink-0 self-end text-white/25 sm:block"
        />
      </div>
    </section>
  );
}
