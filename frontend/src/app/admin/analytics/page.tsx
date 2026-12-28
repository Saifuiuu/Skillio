"use client";

import { RefreshCw } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import DashboardShell, { DashboardSkeleton } from "@/components/DashboardShell";
import { useAuth } from "@/components/AuthProvider";
import { Button } from "@/components/ui/button";
import {
  getAdminAnalyticsOverview,
  getAdminApplicationsAnalytics,
  getAdminScraperHealth,
  getAdminSkillsAnalytics,
  type AnalyticsDaysFilter,
  type AnalyticsOverview,
  type ApplicationsAnalytics,
  type ScraperHealth,
  type SkillsAnalytics,
  type SkillsSource,
} from "@/lib/api";
import ApplicationsSection, { type DaysRangeKey } from "./ApplicationsSection";
import OverviewSection from "./OverviewSection";
import ScraperHealthSection from "./ScraperHealthSection";
import SkillsSection from "./SkillsSection";

function toDaysParam(range: DaysRangeKey): AnalyticsDaysFilter | undefined {
  if (range === "7") return 7;
  if (range === "30") return 30;
  if (range === "90") return 90;
  return undefined;
}

export default function AdminAnalyticsPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();

  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [overviewLoading, setOverviewLoading] = useState(true);
  const [overviewError, setOverviewError] = useState<string | null>(null);

  const [range, setRange] = useState<DaysRangeKey>("all");
  const [applications, setApplications] = useState<ApplicationsAnalytics | null>(null);
  const [appsLoading, setAppsLoading] = useState(true);
  const [appsError, setAppsError] = useState<string | null>(null);

  const [skillSource, setSkillSource] = useState<SkillsSource>("platform");
  const [skillLimit, setSkillLimit] = useState(15);
  const [skills, setSkills] = useState<SkillsAnalytics | null>(null);
  const [skillsLoading, setSkillsLoading] = useState(true);
  const [skillsError, setSkillsError] = useState<string | null>(null);

  const [scraper, setScraper] = useState<ScraperHealth | null>(null);
  const [scraperLoading, setScraperLoading] = useState(true);
  const [scraperError, setScraperError] = useState<string | null>(null);

  useEffect(() => {
    if (!authLoading && !user) router.replace("/login");
    if (!authLoading && user && user.role !== "admin") router.replace("/dashboard");
  }, [authLoading, router, user]);

  const loadOverview = useCallback(() => {
    setOverviewLoading(true);
    setOverviewError(null);
    return getAdminAnalyticsOverview()
      .then((res) => setOverview(res))
      .catch(() => setOverviewError("Could not load overview metrics."))
      .finally(() => setOverviewLoading(false));
  }, []);

  const loadApplications = useCallback((nextRange: DaysRangeKey) => {
    setAppsLoading(true);
    setAppsError(null);
    return getAdminApplicationsAnalytics(toDaysParam(nextRange))
      .then((res) => setApplications(res))
      .catch(() => setAppsError("Could not load application analytics."))
      .finally(() => setAppsLoading(false));
  }, []);

  const loadSkills = useCallback((nextLimit: number, nextSource: SkillsSource) => {
    setSkillsLoading(true);
    setSkillsError(null);
    return getAdminSkillsAnalytics(nextLimit, nextSource)
      .then((res) => setSkills(res))
      .catch(() => setSkillsError("Could not load skill supply and demand data."))
      .finally(() => setSkillsLoading(false));
  }, []);

  const loadScraper = useCallback(() => {
    setScraperLoading(true);
    setScraperError(null);
    return getAdminScraperHealth()
      .then((res) => setScraper(res))
      .catch(() => setScraperError("Could not load scraper health metrics."))
      .finally(() => setScraperLoading(false));
  }, []);

  useEffect(() => {
    if (user?.role !== "admin") return;
    let active = true;
    getAdminAnalyticsOverview()
      .then((res) => {
        if (active) setOverview(res);
      })
      .catch(() => {
        if (active) setOverviewError("Could not load overview metrics.");
      })
      .finally(() => {
        if (active) setOverviewLoading(false);
      });
    getAdminScraperHealth()
      .then((res) => {
        if (active) setScraper(res);
      })
      .catch(() => {
        if (active) setScraperError("Could not load scraper health metrics.");
      })
      .finally(() => {
        if (active) setScraperLoading(false);
      });
    return () => {
      active = false;
    };
  }, [user]);

  useEffect(() => {
    if (user?.role !== "admin") return;
    let active = true;
    getAdminApplicationsAnalytics(toDaysParam(range))
      .then((res) => {
        if (active) setApplications(res);
      })
      .catch(() => {
        if (active) setAppsError("Could not load application analytics.");
      })
      .finally(() => {
        if (active) setAppsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [range, user]);

  useEffect(() => {
    if (user?.role !== "admin") return;
    let active = true;
    getAdminSkillsAnalytics(skillLimit, skillSource)
      .then((res) => {
        if (active) setSkills(res);
      })
      .catch(() => {
        if (active) setSkillsError("Could not load skill supply and demand data.");
      })
      .finally(() => {
        if (active) setSkillsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [skillLimit, skillSource, user]);

  function handleRangeChange(next: DaysRangeKey) {
    setRange(next);
    setAppsLoading(true);
    setAppsError(null);
  }

  function handleSkillSourceChange(next: SkillsSource) {
    setSkillSource(next);
    setSkillsLoading(true);
    setSkillsError(null);
  }

  function handleLimitChange(next: number) {
    setSkillLimit(next);
    setSkillsLoading(true);
    setSkillsError(null);
  }

  function handleRefreshAll() {
    void Promise.all([
      loadOverview(),
      loadApplications(range),
      loadSkills(skillLimit, skillSource),
      loadScraper(),
    ]);
  }

  const refreshing = overviewLoading || appsLoading || skillsLoading || scraperLoading;

  if (authLoading || !user || user.role !== "admin") {
    return <DashboardSkeleton />;
  }

  return (
    <DashboardShell>
      <div className="space-y-8">
        <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-sm font-medium text-brand">Admin</p>
            <h1 className="mt-1 text-2xl font-semibold tracking-tight text-foreground sm:text-3xl">
              Analytics
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Aggregate platform metrics for users, applications, skill gaps, and scraper health.
            </p>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleRefreshAll}
            disabled={refreshing}
            className="self-start sm:self-auto"
          >
            <RefreshCw
              className={`mr-1.5 h-4 w-4 ${refreshing ? "animate-spin" : ""}`}
              aria-hidden
            />
            Refresh
          </Button>
        </header>

        <OverviewSection
          data={overview}
          loading={overviewLoading}
          error={overviewError}
          onRetry={() => void loadOverview()}
        />

        <ApplicationsSection
          data={applications}
          range={range}
          onRangeChange={handleRangeChange}
          loading={appsLoading}
          error={appsError}
          onRetry={() => void loadApplications(range)}
        />

        <SkillsSection
          data={skills}
          source={skillSource}
          onSourceChange={handleSkillSourceChange}
          limit={skillLimit}
          onLimitChange={handleLimitChange}
          loading={skillsLoading}
          error={skillsError}
          onRetry={() => void loadSkills(skillLimit, skillSource)}
        />

        <ScraperHealthSection
          data={scraper}
          loading={scraperLoading}
          error={scraperError}
          onRetry={() => void loadScraper()}
        />
      </div>
    </DashboardShell>
  );
}
