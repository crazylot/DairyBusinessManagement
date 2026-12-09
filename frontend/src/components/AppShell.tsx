"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { BarChart3, Home, IndianRupee, Plus, Settings, Users } from "lucide-react";
import { getToken, getUser, type User } from "@/lib/api";
import { cn, Spinner } from "@/components/ui";

const NAV = [
  { href: "/", label: "Home", hi: "होम", icon: Home },
  { href: "/customers", label: "Customers", hi: "ग्राहक", icon: Users },
  { href: "/bill/new", label: "New Bill", hi: "नया बिल", icon: Plus, primary: true },
  { href: "/payments", label: "Jama", hi: "जमा", icon: IndianRupee },
  { href: "/reports", label: "Reports", hi: "रिपोर्ट", icon: BarChart3 },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!getToken()) { router.replace("/login"); return; }
    setUser(getUser());
    setReady(true);
  }, [router]);

  if (!ready) return <Spinner />;

  const active = (href: string) => (href === "/" ? path === "/" : path.startsWith(href));

  return (
    <div className="min-h-dvh md:pl-60">
      {/* Desktop / tablet sidebar */}
      <aside className="fixed inset-y-0 left-0 hidden w-60 flex-col border-r border-stone-200 bg-white p-4 md:flex">
        <Link href="/" className="mb-6 flex items-center gap-2 px-2 text-xl font-bold text-brand-800">🥛 Dairy Bill</Link>
        <nav className="flex flex-col gap-1">
          {[...NAV, { href: "/settings", label: "Settings", hi: "सेटिंग", icon: Settings }].map((n) => (
            <Link key={n.href} href={n.href}
              className={cn("flex items-center gap-3 rounded-xl px-3 py-3 font-medium",
                active(n.href) ? "bg-brand-50 text-brand-800" : "text-stone-600 hover:bg-stone-50")}>
              <n.icon className="h-5 w-5" /> {n.label} <span className="text-sm text-stone-400">{n.hi}</span>
            </Link>
          ))}
        </nav>
        <div className="mt-auto px-2 text-sm text-stone-500">Logged in as {user?.full_name || user?.username}</div>
      </aside>

      {/* Mobile header */}
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-stone-200 bg-white/95 px-4 backdrop-blur md:hidden">
        <Link href="/" className="text-lg font-bold text-brand-800">🥛 Dairy Bill</Link>
        <Link href="/settings" aria-label="Settings" className={cn("rounded-full p-2", active("/settings") ? "bg-brand-50 text-brand-800" : "text-stone-600")}>
          <Settings className="h-6 w-6" />
        </Link>
      </header>

      <main className="mx-auto max-w-3xl px-4 pb-28 pt-4 md:pb-10 md:pt-8">{children}</main>

      {/* Mobile bottom nav */}
      <nav className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-stone-200 bg-white pb-safe md:hidden">
        {NAV.map((n) =>
          n.primary ? (
            <Link key={n.href} href={n.href} className="-mt-6 flex flex-col items-center">
              <span className="flex h-16 w-16 items-center justify-center rounded-full bg-brand-700 text-white shadow-lg ring-4 ring-cream">
                <n.icon className="h-8 w-8" />
              </span>
              <span className="mt-0.5 text-[12px] font-semibold text-brand-800">{n.label}</span>
            </Link>
          ) : (
            <Link key={n.href} href={n.href}
              className={cn("flex flex-col items-center justify-center gap-0.5 py-2 text-[12px] font-medium",
                active(n.href) ? "text-brand-700" : "text-stone-500")}>
              <n.icon className="h-6 w-6" />
              {n.label}
            </Link>
          ),
        )}
      </nav>
    </div>
  );
}

export function PageTitle({ title, hi, action }: { title: string; hi?: string; action?: React.ReactNode }) {
  return (
    <div className="mb-4 flex items-center justify-between gap-3">
      <h1 className="text-2xl font-bold">
        {title} {hi && <span className="text-lg font-medium text-stone-400">/ {hi}</span>}
      </h1>
      {action}
    </div>
  );
}
