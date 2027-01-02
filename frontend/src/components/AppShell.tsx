"use client";

import { usePathname } from "next/navigation";
import { Suspense, type ReactNode } from "react";
import TopNav from "@/components/TopNav";
import IconRail from "@/components/IconRail";
import CandidateStatusAlert from "@/components/CandidateStatusAlert";
import { useAuth } from "@/components/AuthProvider";

const AUTH_ROUTES = [
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
  "/verify-email",
  "/select-role",
];

function AppShellInner({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { user, logout } = useAuth();

  const isAuthRoute = AUTH_ROUTES.includes(pathname);

  if (isAuthRoute) {
    return <>{children}</>;
  }

  return (
    <div className="relative min-h-dvh bg-background">
      <TopNav />
      {user && <IconRail role={user.role} onLogout={logout} />}
      {user?.role === "candidate" && <CandidateStatusAlert />}
      {children}
    </div>
  );
}

export default function AppShell({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={<div className="min-h-dvh bg-background" />}>
      <AppShellInner>{children}</AppShellInner>
    </Suspense>
  );
}
