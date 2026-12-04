"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { CountDot, useBadgeCounts } from "./badge";
import { ViewModeProvider, useViewMode } from "./view-mode";
import { ViewSwitcher } from "./view-switcher";

type NavItem = { href: string; label: string; icon: string; badge?: boolean };

const ADMIN_NAV: NavItem[] = [
  { href: "/tasks", label: "Tasks", icon: "✅", badge: true },
  { href: "/projects", label: "Projects", icon: "📁" },
  { href: "/workdays", label: "Work Days", icon: "📅" },
  { href: "/calendar", label: "Calendar", icon: "🗓️" },
  { href: "/pool", label: "Pool", icon: "🎱" },
  { href: "/team", label: "Team", icon: "👥" },
  { href: "/roadmap", label: "Roadmap", icon: "🗳️" },
  { href: "/patterns", label: "Patterns", icon: "📈" },
  // Unlike Patterns (admin/parent-only, see app/(app)/patterns/page.tsx),
  // Matrix is every family member's own prioritization view — it's in both
  // ADMIN_NAV and MEMBER_NAV, not gated.
  { href: "/matrix", label: "Matrix", icon: "🧭" },
  { href: "/settings", label: "Settings", icon: "⚙️" },
];

// Members and captains share this nav; captains additionally get the
// Assistant item (inserted below when aiEnabled). Patterns is deliberately
// NOT here — it's admin/parent-only (see app/(app)/patterns/page.tsx) so
// kids can't see each other's lateness history and turn it into a
// competition. Matrix, by contrast, IS here — every family member benefits
// from prioritizing their own tasks.
const MEMBER_NAV: NavItem[] = [
  { href: "/jobs", label: "Jobs", icon: "🛠️", badge: true },
  { href: "/projects", label: "Projects", icon: "📁" },
  { href: "/calendar", label: "Calendar", icon: "🗓️" },
  { href: "/pool", label: "Pool", icon: "🎱" },
  { href: "/matrix", label: "Matrix", icon: "🧭" },
  { href: "/jobs/earnings", label: "Earnings", icon: "💵" },
  { href: "/roadmap", label: "Roadmap", icon: "🗳️" },
  { href: "/settings", label: "Settings", icon: "⚙️" },
];

function NavLink({
  item,
  layout,
  badgeCount = 0,
}: {
  item: NavItem;
  layout: "bottom" | "side";
  badgeCount?: number;
}) {
  const pathname = usePathname();
  const active = pathname.startsWith(item.href);
  const n = item.badge ? badgeCount : 0;

  if (layout === "bottom") {
    return (
      <Link
        href={item.href}
        className={
          active
            ? "relative flex flex-1 flex-col items-center gap-0.5 py-2 text-xs font-semibold text-brand-700"
            : "relative flex flex-1 flex-col items-center gap-0.5 py-2 text-xs font-medium text-gray-500"
        }
      >
        <span className="relative text-lg leading-none">
          <span aria-hidden="true">{item.icon}</span>
          {n > 0 ? (
            <span className="absolute -right-3 -top-1.5 inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold leading-none text-white">
              {n > 99 ? "99+" : n}
            </span>
          ) : null}
        </span>
        {item.label}
      </Link>
    );
  }

  return (
    <Link
      href={item.href}
      className={
        active
          ? "flex items-center gap-3 rounded-lg bg-brand-50 px-3 py-2 text-sm font-semibold text-brand-700"
          : "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100"
      }
    >
      <span aria-hidden="true">{item.icon}</span>
      {item.label}
      <CountDot n={n} />
    </Link>
  );
}

function Shell({
  children,
  nav,
}: {
  children: React.ReactNode;
  nav: NavItem[];
}) {
  const { effective } = useViewMode();
  const NAV = nav;
  const { count } = useBadgeCounts();
  const pathname = usePathname();
  const [moreOpen, setMoreOpen] = useState(false);

  // Phone bottom bar fits 5 slots. When there are more destinations than that,
  // show the first 4 + a "More" sheet holding the rest (so nothing is
  // unreachable on a phone).
  const hasOverflow = NAV.length > 5;
  const primaryNav = hasOverflow ? NAV.slice(0, 4) : NAV;
  const overflowNav = hasOverflow ? NAV.slice(4) : [];
  const overflowActive = overflowNav.some((i) => pathname.startsWith(i.href));

  if (effective === "phone") {
    return (
      <div className="mx-auto flex min-h-screen w-full max-w-md flex-col bg-gray-50">
        <header className="flex items-center justify-between border-b border-gray-200 bg-white px-4 py-2 print:hidden">
          <span className="font-bold text-brand-700">Stax</span>
          <ViewSwitcher />
        </header>
        <div className="flex-1 px-4 py-4 pb-20 print:pb-0">{children}</div>

        {moreOpen ? (
          <div
            className="fixed inset-0 z-40 bg-black/30 print:hidden"
            onClick={() => setMoreOpen(false)}
          >
            <div
              className="absolute inset-x-0 bottom-0 mx-auto w-full max-w-md rounded-t-2xl bg-white p-2 pb-[env(safe-area-inset-bottom)] shadow-lg"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="mx-auto mb-1 h-1 w-10 rounded-full bg-gray-200" />
              {overflowNav.map((item) => {
                const active = pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMoreOpen(false)}
                    className={
                      active
                        ? "flex items-center gap-3 rounded-xl bg-brand-50 px-4 py-3 text-sm font-semibold text-brand-700"
                        : "flex items-center gap-3 rounded-xl px-4 py-3 text-sm font-medium text-gray-700 hover:bg-gray-100"
                    }
                  >
                    <span className="text-lg leading-none" aria-hidden="true">
                      {item.icon}
                    </span>
                    {item.label}
                  </Link>
                );
              })}
            </div>
          </div>
        ) : null}

        <nav className="fixed inset-x-0 bottom-0 z-30 mx-auto flex w-full max-w-md border-t border-gray-200 bg-white pb-[env(safe-area-inset-bottom)] print:hidden">
          {primaryNav.map((item) => (
            <NavLink key={item.href} item={item} layout="bottom" badgeCount={count} />
          ))}
          {hasOverflow ? (
            <button
              type="button"
              onClick={() => setMoreOpen((v) => !v)}
              aria-label="More"
              aria-expanded={moreOpen}
              className={
                overflowActive || moreOpen
                  ? "flex flex-1 flex-col items-center gap-0.5 py-2 text-xs font-semibold text-brand-700"
                  : "flex flex-1 flex-col items-center gap-0.5 py-2 text-xs font-medium text-gray-500"
              }
            >
              <span className="text-lg leading-none" aria-hidden="true">
                ⋯
              </span>
              More
            </button>
          ) : null}
        </nav>
      </div>
    );
  }

  if (effective === "tablet") {
    return (
      <div className="mx-auto flex min-h-screen w-full max-w-4xl bg-gray-50">
        <aside className="flex w-48 flex-col gap-1 border-r border-gray-200 bg-white p-3 print:hidden">
          <span className="mb-4 px-3 text-lg font-bold text-brand-700">
            Stax
          </span>
          {NAV.map((item) => (
            <NavLink key={item.href} item={item} layout="side" badgeCount={count} />
          ))}
          <div className="mt-auto px-1">
            <ViewSwitcher />
          </div>
        </aside>
        <div className="flex-1 px-6 py-6">{children}</div>
      </div>
    );
  }

  // desktop
  return (
    <div className="flex min-h-screen bg-gray-50">
      <aside className="flex w-60 flex-col gap-1 border-r border-gray-200 bg-white p-4 print:hidden">
        <span className="mb-5 px-3 text-xl font-bold text-brand-700">Stax</span>
        {NAV.map((item) => (
          <NavLink key={item.href} item={item} layout="side" badgeCount={count} />
        ))}
        <div className="mt-auto px-1">
          <ViewSwitcher />
        </div>
      </aside>
      <div className="flex-1 px-10 py-8">
        <div className="mx-auto max-w-5xl">{children}</div>
      </div>
    </div>
  );
}

const CHORES_ITEM: NavItem = { href: "/chores", label: "Chores", icon: "🧹" };
const ASSISTANT_ITEM: NavItem = {
  href: "/assistant",
  label: "Assistant",
  icon: "✨",
};

export function AppShell({
  children,
  role = "member",
  family = false,
  aiEnabled = false,
}: {
  children: React.ReactNode;
  role?: "admin" | "captain" | "member";
  family?: boolean;
  aiEnabled?: boolean;
}) {
  // The AI Assistant (when enabled for this user) sits right after the first
  // primary item — Tasks for admins, Jobs for captains/members.
  const base =
    role === "admin"
      ? aiEnabled
        ? [...ADMIN_NAV.slice(0, 1), ASSISTANT_ITEM, ...ADMIN_NAV.slice(1)]
        : ADMIN_NAV
      : aiEnabled
        ? [MEMBER_NAV[0], ASSISTANT_ITEM, ...MEMBER_NAV.slice(1)]
        : MEMBER_NAV;
  // Family members get Chores right after the first item.
  const nav = family
    ? [base[0], CHORES_ITEM, ...base.slice(1)]
    : base;
  return (
    <ViewModeProvider>
      <Shell nav={nav}>{children}</Shell>
    </ViewModeProvider>
  );
}
