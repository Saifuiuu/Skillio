"use client";

import { useMemo } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { CardHeader, SurfaceCard } from "@/components/ui/SurfaceCard";
import Tabs from "@/components/ui/Tabs";
import type { SkillsAnalytics, SkillsSource } from "@/lib/api";
import { formatSkillLabel } from "./helpers";

const LIMIT_OPTIONS = [15, 30, 50] as const;

const SOURCE_TABS: { value: SkillsSource; label: string }[] = [
  { value: "all", label: "All" },
  { value: "platform", label: "Platform" },
  { value: "scraped", label: "Scraped" },
];

const SOURCE_META: Record<
  SkillsSource,
  { badge: string; gapText: string; demandLabel: string; tableSub: string; emptyText: string }
> = {
  platform: {
    badge: "Platform data",
    gapText: "Gap = open platform jobs minus candidates with the skill.",
    demandLabel: "Open platform jobs (demand)",
    tableSub: "Positive gap means more open platform jobs than available candidates.",
    emptyText: "No parsed candidate resumes or open platform job skills yet.",
  },
  scraped: {
    badge: "Scraped data",
    gapText: "Gap = active scraped jobs minus candidates with the skill.",
    demandLabel: "Active scraped jobs (demand)",
    tableSub: "Positive gap means more active scraped jobs than available candidates.",
    emptyText: "No parsed candidate resumes or active scraped job skills yet.",
  },
  all: {
    badge: "Platform + Scraped data",
    gapText: "Gap = open platform and active scraped jobs minus candidates with the skill.",
    demandLabel: "Platform + scraped jobs (demand)",
    tableSub:
      "Positive gap means more open platform and active scraped jobs than available candidates.",
    emptyText: "No parsed candidate resumes or active job skills yet.",
  },
};

type Props = {
  data: SkillsAnalytics | null;
  source: SkillsSource;
  onSourceChange: (next: SkillsSource) => void;
  limit: number;
  onLimitChange: (next: number) => void;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
};

const TOOLTIP_STYLE = {
  backgroundColor: "var(--popover)",
  borderColor: "var(--border)",
  borderRadius: "0.75rem",
  color: "var(--popover-foreground)",
  fontSize: "0.75rem",
};

function gapBadgeClass(gap: number): string {
  if (gap > 0) {
    return "bg-amber-500/12 text-amber-800 ring-1 ring-amber-500/25 dark:text-amber-300";
  }
  if (gap < 0) {
    return "bg-emerald-500/12 text-emerald-700 ring-1 ring-emerald-500/25 dark:text-emerald-300";
  }
  return "bg-muted text-muted-foreground ring-1 ring-border";
}

export default function SkillsSection({
  data,
  source,
  onSourceChange,
  limit,
  onLimitChange,
  loading,
  error,
  onRetry,
}: Props) {
  const activeSource = data?.source ?? source;
  const meta = SOURCE_META[activeSource];

  const chartData = useMemo(() => {
    if (!data) return [];
    return data.items.map((item) => ({
      name: formatSkillLabel(item.skill),
      supply: item.supply,
      demand: item.demand,
      gap: item.gap,
    }));
  }, [data]);

  const chartHeight = Math.max(280, Math.min(chartData.length * 34 + 60, 760));

  return (
    <section aria-labelledby="analytics-skills-heading" className="space-y-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2
              id="analytics-skills-heading"
              className="text-lg font-semibold tracking-tight text-foreground"
            >
              Skill supply vs demand
            </h2>
            <span className="rounded-full border border-border bg-card px-2.5 py-0.5 text-xs text-muted-foreground">
              {meta.badge}
            </span>
          </div>
          <p className="mt-0.5 text-sm text-muted-foreground">{meta.gapText}</p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="overflow-x-auto pb-1 sm:pb-0">
            <Tabs
              aria-label="Skill demand source"
              items={SOURCE_TABS}
              value={source}
              onChange={onSourceChange}
            />
          </div>

          <label className="inline-flex items-center gap-2 text-xs font-medium text-muted-foreground">
            <span>Show top</span>
            <select
              value={limit}
              onChange={(e) => onLimitChange(Number(e.target.value))}
              aria-label="Number of skills to display"
              className="rounded-full border border-border bg-card px-3 py-1.5 text-xs font-medium text-foreground outline-none focus:border-brand focus:ring-2 focus:ring-brand/30"
            >
              {LIMIT_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>
                  {opt} skills
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {error ? (
        <SurfaceCard>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
            <Button type="button" variant="outline" size="sm" onClick={onRetry}>
              Retry
            </Button>
          </div>
        </SurfaceCard>
      ) : loading && !data ? (
        <SurfaceCard>
          <Skeleton className="h-5 w-48" />
          <Skeleton className="mt-4 h-80 w-full" />
        </SurfaceCard>
      ) : !data || data.items.length === 0 ? (
        <SurfaceCard>
          <p className="text-sm text-muted-foreground">{meta.emptyText}</p>
        </SurfaceCard>
      ) : (
        <div
          className={`space-y-4 transition-opacity ${
            loading ? "opacity-60" : "opacity-100"
          }`}
        >
          <SurfaceCard>
            <CardHeader
              title="Supply vs demand"
              subtitle={`Showing ${data.items.length} of ${data.total_skills} normalized skills`}
            />
            <div className="w-full min-w-0" style={{ height: `${chartHeight}px` }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={chartData}
                  layout="vertical"
                  margin={{ top: 8, right: 20, left: 12, bottom: 8 }}
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    horizontal={false}
                    stroke="var(--border)"
                  />
                  <XAxis
                    type="number"
                    allowDecimals={false}
                    tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
                    axisLine={{ stroke: "var(--border)" }}
                    tickLine={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="name"
                    width={116}
                    tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={TOOLTIP_STYLE}
                    cursor={{ fill: "var(--muted)", opacity: 0.4 }}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  <Bar
                    dataKey="demand"
                    name={meta.demandLabel}
                    fill="var(--brand)"
                    radius={[0, 4, 4, 0]}
                    maxBarSize={14}
                  />
                  <Bar
                    dataKey="supply"
                    name="Candidates (supply)"
                    fill="var(--chart-2)"
                    radius={[0, 4, 4, 0]}
                    maxBarSize={14}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </SurfaceCard>

          <SurfaceCard>
            <CardHeader title="Gap breakdown" subtitle={meta.tableSub} />
            <div className="overflow-x-auto">
              <table className="w-full min-w-[420px] text-left text-sm">
                <thead>
                  <tr className="border-b border-border text-xs font-medium uppercase tracking-wide text-muted-foreground">
                    <th className="py-2.5 pr-4">Skill</th>
                    <th className="px-3 py-2.5 text-right">Supply</th>
                    <th className="px-3 py-2.5 text-right">Demand</th>
                    <th className="py-2.5 pl-3 text-right">Gap</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70">
                  {data.items.map((item) => (
                    <tr key={item.skill} className="hover:bg-muted/30">
                      <td className="py-2.5 pr-4 font-medium text-foreground">
                        {formatSkillLabel(item.skill)}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums text-muted-foreground">
                        {item.supply}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums text-muted-foreground">
                        {item.demand}
                      </td>
                      <td className="py-2.5 pl-3 text-right">
                        <span
                          className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold tabular-nums ${gapBadgeClass(
                            item.gap
                          )}`}
                        >
                          {item.gap > 0 ? `+${item.gap}` : item.gap}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </SurfaceCard>
        </div>
      )}
    </section>
  );
}
