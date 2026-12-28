"use client";

import { useMemo } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { CardHeader, SurfaceCard } from "@/components/ui/SurfaceCard";
import Tabs from "@/components/ui/Tabs";
import type { ApplicationsAnalytics } from "@/lib/api";
import { formatEnumLabel } from "./helpers";

export type DaysRangeKey = "7" | "30" | "90" | "all";

const RANGE_TABS: { value: DaysRangeKey; label: string }[] = [
  { value: "7", label: "7 days" },
  { value: "30", label: "30 days" },
  { value: "90", label: "90 days" },
  { value: "all", label: "All time" },
];

type Props = {
  data: ApplicationsAnalytics | null;
  range: DaysRangeKey;
  onRangeChange: (next: DaysRangeKey) => void;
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

export default function ApplicationsSection({
  data,
  range,
  onRangeChange,
  loading,
  error,
  onRetry,
}: Props) {
  const statusChartData = useMemo(() => {
    if (!data) return [];
    return Object.entries(data.by_status).map(([key, count]) => ({
      name: formatEnumLabel(key),
      count,
    }));
  }, [data]);

  const categoryChartData = useMemo(() => {
    if (!data) return [];
    return data.by_category.map((item) => ({
      name: formatEnumLabel(item.category),
      count: item.count,
    }));
  }, [data]);

  return (
    <section aria-labelledby="analytics-applications-heading" className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2
              id="analytics-applications-heading"
              className="text-lg font-semibold tracking-tight text-foreground"
            >
              Applications
            </h2>
            <span className="rounded-full border border-border bg-card px-2.5 py-0.5 text-xs text-muted-foreground">
              Platform data
            </span>
          </div>
          <p className="mt-0.5 text-sm text-muted-foreground">
            Current application status and demand by job category.
          </p>
        </div>

        <div className="overflow-x-auto pb-1 sm:pb-0">
          <Tabs
            aria-label="Applications time range"
            items={RANGE_TABS}
            value={range}
            onChange={onRangeChange}
          />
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
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <SurfaceCard>
            <Skeleton className="h-5 w-40" />
            <Skeleton className="mt-4 h-72 w-full" />
          </SurfaceCard>
          <SurfaceCard>
            <Skeleton className="h-5 w-40" />
            <Skeleton className="mt-4 h-72 w-full" />
          </SurfaceCard>
        </div>
      ) : !data || data.total_applications === 0 ? (
        <SurfaceCard>
          <p className="text-sm text-muted-foreground">
            No platform applications found for this time range.
          </p>
        </SurfaceCard>
      ) : (
        <div
          className={`grid grid-cols-1 gap-4 lg:grid-cols-2 transition-opacity ${
            loading ? "opacity-60" : "opacity-100"
          }`}
        >
          <SurfaceCard>
            <CardHeader
              title="By status"
              subtitle={`${data.total_applications} total platform applications`}
            />
            <div className="h-72 w-full min-w-0">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={statusChartData}
                  margin={{ top: 8, right: 12, left: -12, bottom: 24 }}
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    vertical={false}
                    stroke="var(--border)"
                  />
                  <XAxis
                    dataKey="name"
                    tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
                    axisLine={{ stroke: "var(--border)" }}
                    tickLine={false}
                    interval={0}
                    angle={-25}
                    textAnchor="end"
                    height={52}
                  />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={TOOLTIP_STYLE}
                    cursor={{ fill: "var(--muted)", opacity: 0.4 }}
                  />
                  <Bar
                    dataKey="count"
                    name="Applications"
                    fill="var(--brand)"
                    radius={[6, 6, 0, 0]}
                    maxBarSize={44}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </SurfaceCard>

          <SurfaceCard>
            <CardHeader
              title="By job category"
              subtitle="Distribution of applications across platform job categories"
            />
            {categoryChartData.length === 0 ? (
              <p className="py-12 text-center text-sm text-muted-foreground">
                No category data for this time range.
              </p>
            ) : (
              <div className="h-72 w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={categoryChartData}
                    layout="vertical"
                    margin={{ top: 8, right: 20, left: 8, bottom: 8 }}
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
                      width={96}
                      tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      contentStyle={TOOLTIP_STYLE}
                      cursor={{ fill: "var(--muted)", opacity: 0.4 }}
                    />
                    <Bar
                      dataKey="count"
                      name="Applications"
                      fill="var(--chart-3)"
                      radius={[0, 6, 6, 0]}
                      maxBarSize={28}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </SurfaceCard>
        </div>
      )}
    </section>
  );
}
