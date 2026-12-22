"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Suspense,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { Menu, X } from "lucide-react";
import Logo from "@/components/Logo";
import ThemeToggle from "@/components/ThemeToggle";
import UserMenu from "@/components/UserMenu";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/components/AuthProvider";
import { NAV_BY_ROLE, PUBLIC_NAV } from "@/lib/nav";
import type { Role } from "@/lib/api";
import { cn } from "@/lib/utils";

type TopNavProps = {
  user?: { email: string; role: Role; name?: string; avatarUrl?: string | null } | null;
  onLogout?: () => void;
};

// Module-level cache so route changes or remounts remember the last pill position
let cachedIndicator = { left: 0, top: 0, width: 0, height: 0, opacity: 0 };

const useIsomorphicLayoutEffect =
  typeof window !== "undefined" ? useLayoutEffect : useEffect;

function TopNavInner({ user: propUser, onLogout: propOnLogout }: TopNavProps) {
  const pathname = usePathname();
  const { user: authUser, loading: authLoading, logout: authLogout } = useAuth();

  const user = propUser !== undefined ? propUser : authUser;
  const onLogout = propOnLogout ?? authLogout;
  const isPendingAuth = propUser === undefined && authLoading;

  const navRef = useRef<HTMLElement>(null);
  const linkRefs = useRef<Record<string, HTMLAnchorElement | null>>({});
  const headerRef = useRef<HTMLElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const menuPanelRef = useRef<HTMLElement>(null);
  const menuId = useId();

  const [indicatorStyle, setIndicatorStyle] = useState(cachedIndicator);
  // Pathname-keyed state so the mobile menu closes automatically on navigation without setState-in-effect.
  const [openPath, setOpenPath] = useState<string | null>(null);
  const menuOpen = openPath === pathname;

  const links = user
    ? NAV_BY_ROLE[user.role].filter((i) => i.enabled)
    : PUBLIC_NAV;

  // Candidate has 7 enabled links — collapse inline nav below xl so nothing ever wraps or overflows.
  const useWideBreakpoint = links.length > 5;
  const desktopNavClass = useWideBreakpoint ? "hidden xl:flex" : "hidden lg:flex";
  const mobileToggleClass = useWideBreakpoint ? "xl:hidden" : "lg:hidden";

  // Longest matching prefix so /jobs/[id] matches /jobs, /employer/jobs/new matches /employer/jobs
  const activeItem = links.reduce<(typeof links)[number] | null>(
    (best, item) => {
      const isMatch =
        pathname === item.href ||
        (item.href !== "/" && pathname.startsWith(`${item.href}/`));
      if (!isMatch) return best;
      if (!best || item.href.length > best.href.length) return item;
      return best;
    },
    null
  );

  const activeHref = activeItem?.href;

  const measureAndApply = () => {
    if (!activeHref) {
      setIndicatorStyle((prev) => {
        const next = { ...prev, opacity: 0 };
        cachedIndicator = next;
        return next;
      });
      return;
    }
    const el = linkRefs.current[activeHref];
    if (el && el.offsetWidth > 0) {
      const next = {
        left: el.offsetLeft,
        top: el.offsetTop,
        width: el.offsetWidth,
        height: el.offsetHeight,
        opacity: 1,
      };
      cachedIndicator = next;
      setIndicatorStyle(next);
    }
  };

  useIsomorphicLayoutEffect(() => {
    measureAndApply();
  }, [activeHref, links.length]);

  useEffect(() => {
    const navEl = navRef.current;
    if (!navEl || typeof ResizeObserver === "undefined") return;

    const observer = new ResizeObserver(() => {
      measureAndApply();
    });

    observer.observe(navEl);
    return () => observer.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeHref]);

  // Close mobile menu on Escape and outside click, and focus first link when opened.
  useEffect(() => {
    if (!menuOpen) return;

    const firstFocusable = menuPanelRef.current?.querySelector<HTMLElement>(
      "a[href], button:not(:disabled)"
    );
    firstFocusable?.focus();

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setOpenPath(null);
        menuButtonRef.current?.focus();
      }
    }

    function handleOutsideClick(e: MouseEvent | TouchEvent) {
      if (
        headerRef.current &&
        !headerRef.current.contains(e.target as Node)
      ) {
        setOpenPath(null);
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    document.addEventListener("mousedown", handleOutsideClick);
    document.addEventListener("touchstart", handleOutsideClick);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.removeEventListener("mousedown", handleOutsideClick);
      document.removeEventListener("touchstart", handleOutsideClick);
    };
  }, [menuOpen]);

  return (
    <header
      ref={headerRef}
      className="sticky top-0 z-40 px-3 pt-[calc(0.75rem+env(safe-area-inset-top,0px))] md:px-6 md:pt-[calc(1rem+env(safe-area-inset-top,0px))]"
    >
      <div className="mx-auto flex min-h-[56px] max-w-6xl items-center gap-2 rounded-full border border-border bg-card/95 px-2.5 py-2 shadow-sm backdrop-blur sm:gap-3 sm:px-3 md:px-4">
        <Logo isLoggedIn={Boolean(user)} className="shrink-0" />

        <nav
          ref={navRef}
          aria-label="Primary"
          className={cn(
            "relative min-w-0 flex-1 items-center justify-center gap-0.5 xl:gap-1",
            desktopNavClass
          )}
        >
          {/* Smooth sliding active background pill */}
          <span
            aria-hidden="true"
            className="pointer-events-none absolute rounded-full bg-ink transition-[left,width,top,opacity] duration-200 ease-out"
            style={{
              left: `${indicatorStyle.left}px`,
              top: `${indicatorStyle.top}px`,
              width: `${indicatorStyle.width}px`,
              height: `${indicatorStyle.height}px`,
              opacity: indicatorStyle.opacity,
            }}
          />

          {isPendingAuth ? (
            <div className="flex items-center gap-2">
              <Skeleton className="h-8 w-24 rounded-full" />
              <Skeleton className="h-8 w-28 rounded-full" />
            </div>
          ) : (
            links.map((item) => {
              const active = activeHref === item.href;
              return (
                <Link
                  key={item.href}
                  ref={(el) => {
                    linkRefs.current[item.href] = el;
                  }}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "relative z-10 shrink-0 whitespace-nowrap rounded-full px-2.5 py-1.5 text-[13px] font-medium transition-colors duration-150 active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer select-none xl:px-3.5 xl:text-sm",
                    active
                      ? "text-ink-foreground"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground"
                  )}
                >
                  {item.label}
                </Link>
              );
            })
          )}
        </nav>

        <div className="ml-auto flex shrink-0 items-center gap-1.5 sm:gap-2">
          <ThemeToggle />

          {isPendingAuth ? (
            <Skeleton className="size-10 rounded-full" />
          ) : user ? (
            <UserMenu user={user} onLogout={onLogout} />
          ) : (
            <div className="hidden items-center gap-1.5 sm:flex">
              <Link
                href="/login"
                className="flex min-h-[40px] shrink-0 whitespace-nowrap items-center rounded-full px-3.5 py-1.5 text-sm font-medium text-muted-foreground transition-all duration-150 hover:bg-muted hover:text-foreground active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer"
              >
                Login
              </Link>
              <Link
                href="/register"
                className="flex min-h-[40px] shrink-0 whitespace-nowrap items-center rounded-full bg-brand px-4 py-1.5 text-sm font-medium text-brand-foreground shadow-sm transition-all duration-150 hover:brightness-95 active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer"
              >
                Register
              </Link>
            </div>
          )}

          <button
            ref={menuButtonRef}
            type="button"
            aria-label={menuOpen ? "Close menu" : "Open menu"}
            aria-expanded={menuOpen}
            aria-controls={menuId}
            onClick={() => setOpenPath(menuOpen ? null : pathname)}
            className={cn(
              "inline-flex size-10 min-h-[40px] min-w-[40px] shrink-0 items-center justify-center rounded-full text-foreground transition-colors hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer",
              mobileToggleClass
            )}
          >
            {menuOpen ? (
              <X className="size-5" aria-hidden />
            ) : (
              <Menu className="size-5" aria-hidden />
            )}
          </button>
        </div>
      </div>

      {menuOpen && (
        <nav
          id={menuId}
          ref={menuPanelRef}
          aria-label="Mobile navigation"
          className={cn(
            "menu-animate-in mx-auto mt-2 max-h-[calc(100dvh-var(--nav-height)-1.5rem)] max-w-6xl overflow-y-auto rounded-3xl border border-border bg-card p-3 shadow-xl",
            mobileToggleClass
          )}
        >
          <ul className="space-y-1">
            {links.map((item) => {
              const active = activeHref === item.href;
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    onClick={() => setOpenPath(null)}
                    className={cn(
                      "flex min-h-[44px] items-center rounded-2xl px-4 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      active
                        ? "bg-ink text-ink-foreground"
                        : "text-foreground hover:bg-muted"
                    )}
                  >
                    {item.label}
                  </Link>
                </li>
              );
            })}
          </ul>

          {!user && !isPendingAuth && (
            <div className="mt-3 flex flex-col gap-2 border-t border-border/60 pt-3 sm:hidden">
              <Link
                href="/login"
                onClick={() => setOpenPath(null)}
                className="flex min-h-[44px] items-center justify-center rounded-full border border-border bg-card px-4 text-sm font-medium text-foreground transition-colors hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                Login
              </Link>
              <Link
                href="/register"
                onClick={() => setOpenPath(null)}
                className="flex min-h-[44px] items-center justify-center rounded-full bg-brand px-4 text-sm font-medium text-brand-foreground shadow-sm transition-colors hover:brightness-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                Register
              </Link>
            </div>
          )}
        </nav>
      )}
    </header>
  );
}

export default function TopNav(props: TopNavProps) {
  return (
    <Suspense
      fallback={
        <header
          className="sticky top-0 z-40 h-[var(--nav-height)] px-3 pt-[calc(0.75rem+env(safe-area-inset-top,0px))] md:px-6 md:pt-[calc(1rem+env(safe-area-inset-top,0px))]"
          aria-hidden="true"
        />
      }
    >
      <TopNavInner {...props} />
    </Suspense>
  );
}
