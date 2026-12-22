"use client";

import { cn } from "@/lib/utils";
import type { CompanyGroup } from "./helpers";

export default function CompanyIndex({
  groups,
  totalCount,
  selectedCompany,
  onSelect,
}: {
  groups: CompanyGroup[];
  totalCount: number;
  selectedCompany: string;
  onSelect: (companyKey: string) => void;
}) {
  if (groups.length === 0) return null;

  return (
    <nav
      aria-label="Filter or jump to company"
      className="sticky top-[calc(var(--nav-height)+0.5rem)] z-30 -mx-1 rounded-2xl border border-border bg-background/95 px-2 py-2 shadow-sm backdrop-blur"
    >
      <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5">
        <button
          type="button"
          aria-pressed={selectedCompany === "all"}
          onClick={() => onSelect("all")}
          className={cn(
            "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
            selectedCompany === "all"
              ? "bg-ink text-ink-foreground shadow-sm"
              : "border border-border bg-card text-muted-foreground hover:bg-muted hover:text-foreground"
          )}
        >
          <span>All</span>
          <span
            className={cn(
              "rounded-full px-1.5 py-0.5 text-[11px] font-semibold leading-none",
              selectedCompany === "all"
                ? "bg-white/20 text-ink-foreground"
                : "bg-muted text-muted-foreground"
            )}
          >
            {totalCount}
          </span>
        </button>

        {groups.map((group) => {
          const active = selectedCompany === group.key;
          return (
            <button
              key={group.key}
              type="button"
              aria-pressed={active}
              onClick={() => onSelect(group.key)}
              className={cn(
                "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                active
                  ? "bg-ink text-ink-foreground shadow-sm"
                  : "border border-border bg-card text-muted-foreground hover:bg-muted hover:text-foreground"
              )}
            >
              <span>{group.name}</span>
              <span
                className={cn(
                  "rounded-full px-1.5 py-0.5 text-[11px] font-semibold leading-none",
                  active
                    ? "bg-white/20 text-ink-foreground"
                    : "bg-muted text-muted-foreground"
                )}
              >
                {group.jobs.length}
              </span>
            </button>
          );
        })}
      </div>
    </nav>
  );
}
