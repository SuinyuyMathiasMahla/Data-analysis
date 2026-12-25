"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { AuthContext, User } from "@/lib/auth";
import { PageLoader } from "@/components/ui";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: "▦" },
  { href: "/projects", label: "Projects", icon: "▤" },
  { href: "/settings", label: "Account Settings", icon: "⚙" },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [open, setOpen] = useState(false);
  const router = useRouter();
  const path = usePathname();
  useEffect(() => {
    api<User>("/auth/me").then(setUser).catch(() => router.replace("/login"));
  }, [router]);
  useEffect(() => setOpen(false), [path]);
  if (!user) return <PageLoader />;
  async function logout() {
    await api("/auth/logout", { method: "POST" });
    router.replace("/login");
  }
  const side = (
    <nav className="flex h-full flex-col">
      <div className="flex items-center gap-2 px-5 py-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 font-bold text-white">S</div>
        <span className="text-lg font-semibold text-slate-900">StatLab</span>
      </div>
      <ul className="space-y-1 px-3">
        {NAV.map((n) => {
          const active = path === n.href || (n.href === "/projects" && path.startsWith("/projects"));
          return (
            <li key={n.href}>
              <Link href={n.href} className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium ${active ? "bg-brand-50 text-brand-700" : "text-slate-600 hover:bg-slate-100"}`}>
                <span className="w-5 text-center">{n.icon}</span>{n.label}
              </Link>
            </li>
          );
        })}
        <li>
          <button onClick={logout} className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100">
            <span className="w-5 text-center">⏻</span>Logout
          </button>
        </li>
      </ul>
      <div className="mt-auto border-t border-slate-200 px-5 py-4 text-xs text-slate-500">
        <div className="truncate font-medium text-slate-700">{user.name || "Researcher"}</div>
        <div className="truncate">{user.email}</div>
      </div>
    </nav>
  );
  return (
    <AuthContext.Provider value={{ user, setUser, logout }}>
      <div className="flex min-h-screen">
        <aside className="sticky top-0 hidden h-screen w-60 shrink-0 border-r border-slate-200 bg-white lg:block">{side}</aside>
        {open && (
          <div className="fixed inset-0 z-40 lg:hidden" onClick={() => setOpen(false)}>
            <div className="absolute inset-0 bg-slate-900/40" />
            <aside className="absolute left-0 top-0 h-full w-64 bg-white shadow-xl" onClick={(e) => e.stopPropagation()}>{side}</aside>
          </div>
        )}
        <div className="min-w-0 flex-1">
          <header className="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-3 lg:hidden">
            <button className="btn-secondary btn-sm" onClick={() => setOpen(true)} aria-label="Open menu">☰</button>
            <span className="font-semibold">StatLab</span>
          </header>
          <main className="mx-auto max-w-6xl px-4 py-6 md:px-8">{children}</main>
        </div>
      </div>
    </AuthContext.Provider>
  );
}
