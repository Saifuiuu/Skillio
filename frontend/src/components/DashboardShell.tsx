"use client";

import { Suspense, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { Skeleton } from "@/components/ui/skeleton";
import type { Role } from "@/lib/api";

type DashboardShellProps = {
  email?: string;
  role?: Role;
  name?: string;
  avatarUrl?: string | null;
  onLogout?: () => void;
  children: ReactNode;
};

export function DashboardSkeleton() {
  return (
    <div className="min-h-dvh bg-background">
      <div className="mx-auto max-w-6xl space-y-4 px-4 py-8 sm:px-6 md:pl-24">
        <Skeleton className="h-10 w-72 max-w-full rounded-2xl" />
        <div className="flex flex-wrap gap-2">
          <Skeleton className="h-9 w-28 rounded-full" />
          <Skeleton className="h-9 w-28 rounded-full" />
        </div>
        <Skeleton className="h-40 w-full rounded-3xl" />
        <Skeleton className="h-40 w-full rounded-3xl" />
      </div>
    </div>
  );
}

function DashboardShellInner({
  children,
}: DashboardShellProps) {
  const pathname = usePathname();

  return (
    <main
      key={pathname}
      className="page-transition mx-auto max-w-6xl px-4 py-6 pb-16 sm:px-6 md:pl-24"
    >
      {children}
    </main>
  );
}

export default function DashboardShell(props: DashboardShellProps) {
  return (
    <Suspense fallback={<DashboardSkeleton />}>
      <DashboardShellInner {...props} />
    </Suspense>
  );
}
